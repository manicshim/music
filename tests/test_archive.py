import json
import tempfile
import unittest
from pathlib import Path

from app.archive import SnapshotError, export_snapshot, format_kst, normalize_snapshot, parse_result

SONG = {"song_id": 1, "song_name": "Song", "album": {"album_id": 2, "album_name": "Album"}, "artists": [{"artist_id": 3, "artist_name": "Artist"}], "genres": [{"code": "G", "name": "Pop"}, {"code": "G", "name": "Pop"}]}

class ArchiveTests(unittest.TestCase):
    def raw(self):
        return {"collected_at": "2026-11-15T10:48:00+09:00", "source": "melon-mcp", "liked_songs": repr({"songs": [SONG]}), "created_playlists": repr({"general_playlists": repr({"playlists": [{"playlist_seq": 1, "title": "Mine", "song_count": 1}]})}), "recently_played": repr({"songs": [SONG], "has_more": False}), "most_listened_1m": repr({"songs": [SONG]})}

    def test_parses_connector_literal(self):
        self.assertFalse(parse_result("{'songs': [], 'has_more': False}")["has_more"])

    def test_parses_unescaped_apostrophe_from_connector(self):
        value = "{'album':{'album_name':''키스 먼저 할까요?' OST Part.3'},'has_more':false}"
        parsed = parse_result(value)
        self.assertEqual(parsed["album"]["album_name"], "'키스 먼저 할까요?' OST Part.3")

    def test_formats_default_and_offset_datetimes_as_kst(self):
        self.assertEqual(format_kst("2026-11-15T01:00:00Z"), "2026-11-15 10:00:00")
        self.assertEqual(format_kst("2023-10-27T07:30:57"), "2023-10-27 07:30:57")

    def test_normalizes_without_inventing_events_or_counts(self):
        data = normalize_snapshot(self.raw())
        self.assertEqual(data["mode"], "live")
        self.assertIsNone(data["summary"]["listening_events"])
        self.assertNotIn("play_count", data["tracks"]["most_listened_1m"][0])
        self.assertEqual(data["tracks"]["liked"][0]["genres"], ["Pop"])

    def test_requires_all_verified_sections(self):
        with self.assertRaises(SnapshotError):
            normalize_snapshot({})

    def test_exports_valid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "raw.json", Path(directory) / "live.json"
            source.write_text(json.dumps(self.raw()), encoding="utf-8")
            exported = export_snapshot(source, output)
            self.assertEqual(json.loads(output.read_text())["mode"], exported["mode"])

    def test_merges_authenticated_fan_temperatures(self):
        raw = self.raw()
        raw["fan_artists"] = {
            "artists": [{"artist_id": "3", "artist_name": "Artist", "temperature": 42, "temperature_as_of": "2026.11.15", "fan_since": "2026.11.08"}]
        }
        data = normalize_snapshot(raw)
        self.assertEqual(data["summary"]["fan_artists"], 1)
        self.assertEqual(data["artists"][0]["fan_temperature"], 42)
        self.assertTrue(data["artists"][0]["is_fan"])

if __name__ == "__main__":
    unittest.main()
