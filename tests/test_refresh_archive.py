import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.refresh_archive import RefreshError, validate_freshness


class RefreshFreshnessTests(unittest.TestCase):
    def test_accepts_recent_kst_snapshot(self):
        now = datetime(2026, 11, 15, 12, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.json"
            path.write_text(json.dumps({"collected_at": "2026-11-15 11:50:00"}))
            validate_freshness(path, now)

    def test_rejects_stale_snapshot(self):
        now = datetime(2026, 11, 15, 12, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.json"
            path.write_text(json.dumps({"collected_at": "2026-11-15 10:00:00"}))
            with self.assertRaises(RefreshError):
                validate_freshness(path, now)

    def test_rejects_snapshot_from_too_far_in_future(self):
        now = datetime(2026, 11, 15, 12, 0, tzinfo=ZoneInfo("Asia/Seoul"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.json"
            path.write_text(json.dumps({"collected_at": "2026-11-15 12:06:00"}))
            with self.assertRaises(RefreshError):
                validate_freshness(path, now)

    def test_rejects_snapshot_without_collection_time(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.json"
            path.write_text("{}")
            with self.assertRaises(RefreshError):
                validate_freshness(path)


if __name__ == "__main__":
    unittest.main()
