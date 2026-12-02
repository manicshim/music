#!/usr/bin/env python3
"""Validate and privacy-minimize a saved Melon MCP response envelope."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.archive import SnapshotError, export_snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/dashboard.live.json"))
    parser.add_argument("--playlist-tracks", type=Path)
    parser.add_argument("--ranking-archive", type=Path, default=Path("artifacts/rankings"))
    parser.add_argument("--extended", type=Path)
    parser.add_argument("--artist-details", type=Path)
    args = parser.parse_args()
    try:
        data = export_snapshot(args.input, args.output, args.playlist_tracks, args.extended, args.artist_details)
    except (OSError, ValueError, SnapshotError) as exc:
        parser.error(str(exc))
    print(f"wrote {args.output} ({len(data['tracks']['liked'])} liked snapshot items)")
    if data.get("ranking") and data.get("tracks", {}).get("most_listened_1m"):
        stamp = (data["ranking"].get("ranking_as_of") or "unknown").replace("-", "").replace(":", "").replace(" ", "-")
        ranking_path = args.ranking_archive / f"most-listened-1m-{stamp}.json"
        ranking_path.parent.mkdir(parents=True, exist_ok=True)
        ranking_path.write_text(json.dumps({"ranking": data["ranking"], "songs": data["tracks"]["most_listened_1m"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"archived ranking snapshot: {ranking_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
