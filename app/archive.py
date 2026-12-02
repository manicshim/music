"""Normalize verified Melon MCP snapshots without inventing unavailable fields."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class SnapshotError(ValueError):
    """Raised when an MCP snapshot cannot be safely normalized."""


def format_kst(value: Any) -> str | None:
    """Format an ISO/Melon datetime in KST without discarding known offsets."""
    if not value:
        return None
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=KST)
    return parsed.astimezone(KST).strftime(DATETIME_FORMAT)


def months_prior(value: datetime, months: int) -> datetime:
    month_index = value.year * 12 + value.month - 1 - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    for day in range(value.day, 27, -1):
        try:
            return value.replace(year=year, month=month, day=day)
        except ValueError:
            continue
    return value.replace(year=year, month=month, day=28)


def parse_result(value: Any) -> dict[str, Any]:
    """Parse the MCP connector's JSON or Python-literal result envelope."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        raise SnapshotError("result must be an object or string")
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(value)
        except (ValueError, SyntaxError, json.JSONDecodeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    try:
        quoted = re.sub(
            r"'(.*?)'(?=\s*[:,}\]])",
            lambda match: json.dumps(match.group(1), ensure_ascii=False),
            value,
            flags=re.DOTALL,
        )
        quoted = re.sub(r"\b(False|True|None)\b", lambda m: {"False": "false", "True": "true", "None": "null"}[m.group(1)], quoted)
        parsed = json.loads(quoted)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    raise SnapshotError("result is not a supported object encoding")


def _songs(value: Any) -> list[dict[str, Any]]:
    parsed = parse_result(value)
    songs = parsed.get("songs", [])
    if not isinstance(songs, list):
        raise SnapshotError("songs must be an array")
    return [song for song in songs if isinstance(song, dict)]


def _playlists(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, str) and "'general_playlists':'" in value:
        match = re.search(r"'general_playlists':'(.*)','dj_playlists':'", value, re.DOTALL)
        if not match:
            raise SnapshotError("general playlist payload is malformed")
        replacements = {"false": "False", "true": "True", "null": "None"}
        nested_text = re.sub(r"\b(false|true|null)\b", lambda m: replacements[m.group(1)], match.group(1))
        try:
            nested = ast.literal_eval(nested_text)
        except (ValueError, SyntaxError) as exc:
            raise SnapshotError("general playlist payload cannot be parsed") from exc
        playlists = nested.get("playlists", []) if isinstance(nested, dict) else []
        return [item for item in playlists if isinstance(item, dict)]
    parsed = parse_result(value)
    nested = parsed.get("general_playlists", parsed)
    if isinstance(nested, str):
        nested = parse_result(nested)
    playlists = nested.get("playlists", []) if isinstance(nested, dict) else []
    if not isinstance(playlists, list):
        raise SnapshotError("playlists must be an array")
    return [item for item in playlists if isinstance(item, dict)]


def _clean_song(song: dict[str, Any], *, position: int) -> dict[str, Any]:
    artists = song.get("artists") if isinstance(song.get("artists"), list) else []
    album = song.get("album") if isinstance(song.get("album"), dict) else {}
    genres = song.get("genres") if isinstance(song.get("genres"), list) else []
    return {
        "position": position,
        "song_id": str(song.get("song_id", "")),
        "title": str(song.get("song_name", "")),
        "artists": [str(a.get("artist_name", "")) for a in artists if isinstance(a, dict)],
        "artist_ids": [str(a.get("artist_id", "")) for a in artists if isinstance(a, dict)],
        "album": str(album.get("album_name", "")),
        "album_id": str(album.get("album_id", "")),
        "issue_date": song.get("issue_date"),
        "genres": sorted({str(g.get("name")) for g in genres if isinstance(g, dict) and g.get("name")}),
    }


def normalize_snapshot(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a privacy-minimized dashboard document from verified MCP responses."""
    required = ("liked_songs", "created_playlists", "recently_played", "most_listened_1m")
    missing = [key for key in required if key not in raw]
    if missing:
        raise SnapshotError(f"missing snapshot sections: {', '.join(missing)}")

    liked_raw = _songs(raw["liked_songs"])
    extended = raw.get("extended") if isinstance(raw.get("extended"), dict) else {}
    liked_pages = extended.get("liked_pages", []) if isinstance(extended, dict) else []
    if liked_pages:
        liked_raw = []
        seen_liked: set[str] = set()
        for page in liked_pages:
            if not isinstance(page, dict):
                continue
            for song in _songs(page.get("result", {})):
                song_id = str(song.get("song_id", ""))
                if song_id and song_id not in seen_liked:
                    seen_liked.add(song_id)
                    liked_raw.append(song)
    liked = [_clean_song(s, position=i) for i, s in enumerate(liked_raw, 1)]
    recent = [_clean_song(s, position=i) for i, s in enumerate(_songs(raw["recently_played"]), 1)]
    most = [_clean_song(s, position=i) for i, s in enumerate(_songs(raw["most_listened_1m"]), 1)]
    most_3m = [_clean_song(s, position=i) for i, s in enumerate(_songs(extended["most_listened_3m"]), 1)] if extended.get("most_listened_3m") else []
    monthly_source = parse_result(extended["most_listened_monthly"]) if extended.get("most_listened_monthly") else {}
    monthly_rankings: list[dict[str, Any]] = []
    annual_scores: dict[str, dict[str, Any]] = {}
    for term in sorted(monthly_source):
        value = monthly_source[term]
        songs = value.get("songs", []) if isinstance(value, dict) else []
        cleaned = [_clean_song(song, position=i) for i, song in enumerate(songs, 1) if isinstance(song, dict)]
        monthly_rankings.append({"term": term, "label": f"{term[:4]}-{term[4:]}", "ranked_item_count": len(cleaned), "songs": cleaned})
        for song in cleaned:
            entry = annual_scores.setdefault(song["song_id"], {"song": song, "months_appeared": 0, "rank_points": 0, "best_rank": song["position"]})
            entry["months_appeared"] += 1
            entry["rank_points"] += 101 - song["position"]
            entry["best_rank"] = min(entry["best_rank"], song["position"])
    annual = sorted(annual_scores.values(), key=lambda item: (-item["rank_points"], -item["months_appeared"], item["best_rank"]))
    annual_ranking = [{**item["song"], "position": index, "months_appeared": item["months_appeared"], "rank_points": item["rank_points"], "best_rank": item["best_rank"]} for index, item in enumerate(annual[:100], 1)]
    playlists = _playlists(raw["created_playlists"])
    playlist_pages = raw.get("playlist_tracks", {}).get("playlists", {}) if isinstance(raw.get("playlist_tracks"), dict) else {}
    playlist_tracks: dict[str, list[dict[str, Any]]] = {}
    for playlist_id, pages in playlist_pages.items():
        songs: list[dict[str, Any]] = []
        for page in pages if isinstance(pages, list) else []:
            if isinstance(page, dict) and "result" in page:
                songs.extend(_songs(page["result"]))
        playlist_tracks[str(playlist_id)] = [_clean_song(song, position=i) for i, song in enumerate(songs, 1)]
    artist_counts = Counter(a for song in liked for a in song["artists"])
    artist_ids = {name: artist_id for song in liked for name, artist_id in zip(song["artists"], song["artist_ids"])}
    artist_details = raw.get("artist_details", {}).get("artists", {}) if isinstance(raw.get("artist_details"), dict) else {}
    fan_payload = raw.get("fan_artists") if isinstance(raw.get("fan_artists"), dict) else {}
    fan_items = fan_payload.get("artists", []) if isinstance(fan_payload, dict) else []
    if not isinstance(fan_items, list):
        raise SnapshotError("fan artists must be an array")
    fan_items = [item for item in fan_items if isinstance(item, dict)]
    fan_by_id = {str(item.get("artist_id", "")): item for item in fan_items if item.get("artist_id")}
    fan_by_name = {str(item.get("artist_name", "")): item for item in fan_items if item.get("artist_name")}
    collected_at = format_kst(raw.get("collected_at"))
    collected_dt = datetime.strptime(collected_at, DATETIME_FORMAT).replace(tzinfo=KST) if collected_at else None
    period_start = months_prior(collected_dt, 1).strftime(DATETIME_FORMAT) if collected_dt else None
    period_3m_start = months_prior(collected_dt, 3).strftime(DATETIME_FORMAT) if collected_dt else None
    annual_terms = sorted(monthly_source)
    period_1y_start = f"{annual_terms[0][:4]}-{annual_terms[0][4:]}-01 00:00:00" if annual_terms else None
    return {
        "mode": "live",
        "source": "Melon MCP",
        "collected_at": collected_at,
        "timezone": "Asia/Seoul",
        "notice": "Melon MCP에서 읽은 스냅샷입니다. 최근 곡에는 재생 시각이 없어 청취 이벤트로 계산하지 않습니다.",
        "summary": {
            "liked_songs": len(liked),
            "fan_artists": len(fan_items) if fan_items else None,
            "playlists": len(playlists),
            "playlist_tracks": sum(len(items) for items in playlist_tracks.values()),
            "recent_items": len(recent),
            "listening_events": None,
        },
        "summary_meta": {
            "fan_artists": (
                f"Melon 로그인 웹 · {fan_items[0].get('temperature_as_of')} 기준"
                if fan_items else "현재 인증된 Melon MCP 팬 아티스트 응답 필요"
            ),
            "liked_songs": "MCP 페이지 조회 · 좋아요 일자 미제공",
            "recent_items": "MCP 조회 반환 범위",
            "playlist_tracks": "MCP에서 실제 반환된 곡",
        },
        "coverage": {
            "liked_songs": "snapshot items; server total is not treated as account total",
            "recently_played": "up to 100 unique recent items; no played_at field",
            "most_listened_1m": "rank only; no play_count field",
            "fan_affinity": "authenticated Melon web snapshot" if fan_items else "not exposed by the connected MCP tool set",
        },
        "artists": sorted([{
            "name": name,
            "liked_tracks": count,
            "artist_id": artist_ids.get(name) or str(fan_by_name.get(name, {}).get("artist_id", "")) or None,
            "is_fan": bool(fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name)),
            "fan_count": artist_details.get(artist_ids.get(name, ""), {}).get("fan_count"),
            "fan_count_source": "Melon 공개 아티스트 상세" if artist_details.get(artist_ids.get(name, ""), {}).get("fan_count") is not None else None,
            "fan_temperature": (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name) or {}).get("temperature"),
            "temperature_as_of": (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name) or {}).get("temperature_as_of"),
            "temperature_source": "Melon 로그인 웹" if (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name)) else None,
            "fan_since": (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name) or {}).get("fan_since"),
            "fan_rank": (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name) or {}).get("fan_rank"),
            "ranked_fan_count": (fan_by_id.get(artist_ids.get(name, "")) or fan_by_name.get(name) or {}).get("ranked_fan_count"),
        } for name, count in artist_counts.items()] + [{
            "name": str(item.get("artist_name", "")),
            "liked_tracks": 0,
            "artist_id": str(item.get("artist_id", "")),
            "is_fan": True,
            "fan_count": artist_details.get(str(item.get("artist_id", "")), {}).get("fan_count"),
            "fan_count_source": "Melon 공개 아티스트 상세" if artist_details.get(str(item.get("artist_id", "")), {}).get("fan_count") is not None else None,
            "fan_temperature": item.get("temperature"),
            "temperature_as_of": item.get("temperature_as_of"),
            "temperature_source": "Melon 로그인 웹",
            "fan_since": item.get("fan_since"),
            "fan_rank": item.get("fan_rank"),
            "ranked_fan_count": item.get("ranked_fan_count"),
        } for item in fan_items if str(item.get("artist_id", "")) not in set(artist_ids.values()) and str(item.get("artist_name", "")) not in artist_counts], key=lambda item: (-int(item["is_fan"]), -(item["fan_temperature"] if isinstance(item["fan_temperature"], (int, float)) else -1), -item["liked_tracks"], item["name"])),
        "affinity_reference": ({
            "artist": max(fan_items, key=lambda item: item.get("temperature") if isinstance(item.get("temperature"), (int, float)) else -1).get("artist_name"),
            "display": f"{max(item.get('temperature') for item in fan_items if isinstance(item.get('temperature'), (int, float)))}°",
            "source": "Melon 로그인 웹",
            "as_of": max(fan_items, key=lambda item: item.get("temperature") if isinstance(item.get("temperature"), (int, float)) else -1).get("temperature_as_of"),
        } if any(isinstance(item.get("temperature"), (int, float)) for item in fan_items) else None),
        "ranking": {
            "source_period": "Melon date_type=1M",
            "period_start": period_start,
            "period_end": collected_at,
            "ranking_as_of": collected_at,
            "timezone": "Asia/Seoul",
            "note": "Melon의 최근 1개월 순위를 수집 시각 기준으로 기록",
        },
        "ranking_periods": {
            "1m": {"period_start": period_start, "period_end": collected_at, "ranking_as_of": collected_at, "method": "Melon date_type=1M"},
            "3m": {"period_start": period_3m_start, "period_end": collected_at, "ranking_as_of": collected_at, "method": "Melon date_type=3M"},
            "1y": {"period_start": period_1y_start, "period_end": collected_at, "ranking_as_of": collected_at, "method": "12개 월별 순위의 등장·순위 점수 파생", "coverage_months": [month["label"] for month in monthly_rankings if month["ranked_item_count"]]},
        },
        "recent_scope": {
            "as_of": collected_at,
            "order": "Melon 최근곡 API 반환 순서(최신 항목 우선)",
            "played_period_start": None,
            "played_period_end": None,
            "note": "Melon MCP가 개별 재생일과 최근 목록의 시작일을 제공하지 않음",
        },
        "tracks": {"liked": liked, "recent": recent, "most_listened_1m": most, "most_listened_3m": most_3m, "most_listened_1y_derived": annual_ranking},
        "liked_scope": {"as_of": collected_at, "order": "Melon MCP 반환 순서", "liked_at_available": False, "note": "issue_date는 발매일이며 좋아요를 누른 날짜가 아님"},
        "monthly_rankings": monthly_rankings,
        "annual_ranking_method": "월별 TOP 100에서 순위 점수(101-월순위)를 합산한 파생 순위이며 재생 횟수 순위가 아님",
        "playlists": [{
            "playlist_id": str(p.get("playlist_seq", "")),
            "name": str(p.get("title", "")),
            "song_count": p.get("song_count"),
            "updated_at": format_kst(p.get("update_date")),
            "available_track_count": len(playlist_tracks.get(str(p.get("playlist_seq", "")), [])),
            "tracks": playlist_tracks.get(str(p.get("playlist_seq", "")), []),
        } for p in playlists],
        "monthly": [],
    }


def load_dashboard(live_path: Path, demo_path: Path) -> dict[str, Any]:
    """Prefer a validated live snapshot, otherwise return the isolated demo."""
    if live_path.is_file():
        data = json.loads(live_path.read_text(encoding="utf-8"))
        if data.get("mode") != "live":
            raise SnapshotError("live dashboard must declare mode=live")
        return data
    return json.loads(demo_path.read_text(encoding="utf-8"))


def export_snapshot(raw_path: Path, output_path: Path, playlist_tracks_path: Path | None = None, extended_path: Path | None = None, artist_details_path: Path | None = None, fan_artists_path: Path | None = None) -> dict[str, Any]:
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    if playlist_tracks_path:
        raw["playlist_tracks"] = json.loads(playlist_tracks_path.read_text(encoding="utf-8"))
    if extended_path:
        raw["extended"] = json.loads(extended_path.read_text(encoding="utf-8"))
    if artist_details_path:
        raw["artist_details"] = json.loads(artist_details_path.read_text(encoding="utf-8"))
    if fan_artists_path:
        raw["fan_artists"] = json.loads(fan_artists_path.read_text(encoding="utf-8"))
    normalized = normalize_snapshot(raw)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return normalized
