#!/usr/bin/env python3
"""Refresh Melon fan artists from the authenticated web session and republish the dashboard."""

from __future__ import annotations

import argparse
import fcntl
import html
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.archive import DATETIME_FORMAT, KST, export_snapshot

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
DEFAULT_COOKIE_FILE = Path("/home/manic/.config/manic-music/melon-cookies.txt")
LIST_URL = "https://www.melon.com/mymusic/artistfan/mymusicartistfan_listPaging.htm"
INTIMACY_URL = "https://www.melon.com/artist/intimacy.htm"


class FanRefreshError(RuntimeError):
    pass


def _attribute(source: str, name: str) -> str | None:
    match = re.search(rf"\b{re.escape(name)}\s*=\s*(['\"])(.*?)\1", source, re.I | re.S)
    return html.unescape(match.group(2)).strip() if match else None


def parse_artist_ids(source: str) -> set[str]:
    patterns = (
        r"goArtistDetail\s*\(\s*['\"]?(\d+)",
        r"(?:artistId|data-artist-id|data-artistid)\D{0,12}(\d+)",
    )
    return {value for pattern in patterns for value in re.findall(pattern, source, re.I)}


def parse_intimacy(source: str, artist_id: str) -> dict[str, Any]:
    button = re.search(r"<button\b[^>]*\bid=['\"]afr(?:Facebook|Twitter)['\"][^>]*>", source, re.I | re.S)
    attributes = button.group(0) if button else ""
    name = _attribute(attributes, "data-artistName")
    temperature = _attribute(attributes, "data-userTemper")
    rank = _attribute(attributes, "data-userRank")
    total = _attribute(attributes, "data-totalUserRank")
    if temperature is None:
        match = re.search(r"class=['\"][^'\"]*himself_layer[^'\"]*['\"][^>]*>.*?<em>\s*(\d+)\s*</em>", source, re.I | re.S)
        temperature = match.group(1) if match else None
    if name is None:
        match = re.search(r"class=['\"][^'\"]*friendship_tit[^'\"]*['\"][^>]*>.*?class=['\"]tit['\"][^>]*>(.*?)</span>", source, re.I | re.S)
        name = re.sub(r"<[^>]+>", "", match.group(1)).strip() if match else None
    date_match = re.search(r"class=['\"]date['\"][^>]*>\s*(\d{4}\.\d{2}\.\d{2})\s*<", source, re.I)
    fan_match = re.search(r"팬\s*</span>이 된 날.*?class=['\"]year['\"][^>]*>\s*(\d{4}).*?class=['\"]month_day['\"][^>]*>\s*(\d{2}/\d{2})", source, re.I | re.S)
    if not name or temperature is None or not date_match:
        raise FanRefreshError(f"artist {artist_id} returned no authenticated intimacy data")
    return {
        "artist_id": artist_id,
        "artist_name": html.unescape(name),
        "temperature": int(temperature),
        "temperature_as_of": date_match.group(1),
        "fan_rank": int(rank) if rank and rank.isdigit() else None,
        "ranked_fan_count": int(total) if total and total.isdigit() else None,
        "fan_since": f"{fan_match.group(1)}.{fan_match.group(2).replace('/', '.')}" if fan_match else None,
        "source_url": f"{INTIMACY_URL}?artistId={artist_id}",
    }


def collect(cookie_file: Path, member_key: str) -> dict[str, Any]:
    if not cookie_file.is_file():
        raise FanRefreshError(f"cookie file not found: {cookie_file}")
    if cookie_file.stat().st_mode & 0o077:
        raise FanRefreshError("cookie file permissions must be 0600")
    jar = MozillaCookieJar(str(cookie_file))
    try:
        jar.load(ignore_discard=True, ignore_expires=False)
    except Exception as exc:
        raise FanRefreshError("cannot load Netscape cookie file") from exc
    session = requests.Session()
    session.cookies = jar
    session.headers.update({"User-Agent": "Mozilla/5.0", "Referer": "https://www.melon.com/"})
    artist_ids: set[str] = set()
    for start in range(1, 1001, 20):
        response = session.get(LIST_URL, params={"startIndex": start, "pageSize": 20, "memberKey": member_key, "orderBy": "UPDT_DATE"}, timeout=30)
        response.raise_for_status()
        page_ids = parse_artist_ids(response.text)
        new_ids = page_ids - artist_ids
        artist_ids.update(page_ids)
        if not new_ids:
            break
    if not artist_ids:
        raise FanRefreshError("fan list returned no artist IDs; login cookie may be expired")
    artists = []
    for artist_id in sorted(artist_ids, key=int):
        response = session.get(INTIMACY_URL, params={"artistId": artist_id}, timeout=30)
        response.raise_for_status()
        artists.append(parse_intimacy(response.text, artist_id))
    now = datetime.now(KST)
    return {"collected_at": now.isoformat(), "timezone": "Asia/Seoul", "source": "Melon authenticated web", "fan_artist_count": len(artists), "artists": artists}


def write_status(status: str, **details: Any) -> None:
    payload = {"status": status, "completed_at": datetime.now(KST).strftime(DATETIME_FORMAT), "timezone": "Asia/Seoul", **details}
    temporary = ARTIFACTS / ".fan-refresh-status.tmp"
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, ARTIFACTS / "fan-refresh-status.json")


def refresh(cookie_file: Path, member_key: str) -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with (ARTIFACTS / ".fan-refresh.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        payload = collect(cookie_file, member_key)
        with tempfile.TemporaryDirectory(prefix="fan-refresh-", dir=ARTIFACTS) as directory:
            stage = Path(directory)
            fan_path = stage / "fan-artists-web.json"
            fan_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            dashboard = stage / "dashboard.live.json"
            result = export_snapshot(ARTIFACTS / "melon-raw.json", dashboard, ARTIFACTS / "playlist-tracks-raw.json", ARTIFACTS / "extended-melon-raw.json", ARTIFACTS / "artist-details.json", fan_path)
            if result["summary"]["fan_artists"] != payload["fan_artist_count"]:
                raise FanRefreshError("normalized fan count mismatch")
            os.replace(fan_path, ARTIFACTS / "fan-artists-web.json")
            os.replace(dashboard, ARTIFACTS / "dashboard.live.json")
        write_status("succeeded", fan_artists=payload["fan_artist_count"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cookie-file", type=Path, default=DEFAULT_COOKIE_FILE)
    parser.add_argument("--member-key", default=os.environ.get("MELON_MEMBER_KEY"))
    args = parser.parse_args()
    if not args.member_key:
        parser.error("--member-key or MELON_MEMBER_KEY is required")
    try:
        refresh(args.cookie_file, args.member_key)
    except Exception as exc:
        try:
            write_status("failed", error=str(exc))
        except OSError:
            pass
        print(f"fan refresh failed: {exc}")
        return 1
    print("fan archive refreshed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
