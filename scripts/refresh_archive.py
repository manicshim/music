#!/usr/bin/env python3
"""Run an OAuth-capable Melon fetcher and atomically publish a fresh snapshot."""

from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.archive import DATETIME_FORMAT, KST, export_snapshot

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
REQUIRED = ("melon-raw.json", "playlist-tracks-raw.json", "extended-melon-raw.json", "artist-details.json")
STATUS_FILE = ARTIFACTS / "refresh-status.json"


class RefreshError(RuntimeError):
    pass


def validate_freshness(raw_path: Path, now: datetime | None = None) -> None:
    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    value = payload.get("collected_at")
    if not value:
        raise RefreshError("fetcher output has no collected_at")
    try:
        collected = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise RefreshError("fetcher collected_at is invalid") from exc
    if collected.tzinfo is None:
        collected = collected.replace(tzinfo=KST)
    current = now or datetime.now(KST)
    age = current.astimezone(KST) - collected.astimezone(KST)
    if age < timedelta(minutes=-5) or age > timedelta(minutes=30):
        raise RefreshError(f"fetcher output is not fresh (age={age})")


def write_status(status: str, **details: object) -> None:
    """Publish refresh diagnostics without touching the last good dashboard."""
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    payload = {
        "status": status,
        "completed_at": datetime.now(KST).strftime(DATETIME_FORMAT),
        "timezone": "Asia/Seoul",
        **details,
    }
    temporary = STATUS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, STATUS_FILE)


def refresh(fetcher: Path) -> Path:
    if not fetcher.is_file() or not os.access(fetcher, os.X_OK):
        raise RefreshError(f"OAuth fetcher is not executable: {fetcher}")
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    lock_path = ARTIFACTS / ".refresh.lock"
    with lock_path.open("w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RefreshError("another refresh is already running") from exc
        with tempfile.TemporaryDirectory(prefix="music-refresh-", dir=ARTIFACTS) as directory:
            stage = Path(directory)
            completed = subprocess.run(
                [str(fetcher), "--output-dir", str(stage)],
                cwd=ROOT,
                check=False,
                timeout=20 * 60,
            )
            if completed.returncode:
                raise RefreshError(f"OAuth fetcher exited with {completed.returncode}")
            missing = [name for name in REQUIRED if not (stage / name).is_file()]
            if missing:
                raise RefreshError(f"OAuth fetcher omitted: {', '.join(missing)}")
            validation_time = datetime.now(KST)
            for name in REQUIRED:
                validate_freshness(stage / name, validation_time)
            dashboard = stage / "dashboard.live.json"
            data = export_snapshot(
                stage / "melon-raw.json",
                dashboard,
                stage / "playlist-tracks-raw.json",
                stage / "extended-melon-raw.json",
                stage / "artist-details.json",
                ARTIFACTS / "fan-artists-web.json" if (ARTIFACTS / "fan-artists-web.json").is_file() else None,
            )
            if data.get("mode") != "live" or not data.get("tracks", {}).get("liked"):
                raise RefreshError("normalized snapshot failed sanity checks")
            for name in (*REQUIRED, "dashboard.live.json"):
                os.replace(stage / name, ARTIFACTS / name)
            write_status(
                "succeeded",
                liked_items=len(data["tracks"]["liked"]),
                recent_items=len(data["tracks"]["recent"]),
                playlists=len(data["playlists"]),
                fan_artists=data["summary"]["fan_artists"],
            )
    return ARTIFACTS / "dashboard.live.json"


def main() -> int:
    value = os.environ.get("MUSIC_ARCHIVE_OAUTH_FETCHER")
    if not value:
        print("MUSIC_ARCHIVE_OAUTH_FETCHER is required", file=sys.stderr)
        return 2
    try:
        output = refresh(Path(value))
    except (OSError, ValueError, subprocess.SubprocessError, RefreshError) as exc:
        try:
            write_status("failed", error=str(exc))
        except OSError:
            pass
        print(f"refresh failed: {exc}", file=sys.stderr)
        return 1
    print(f"published {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
