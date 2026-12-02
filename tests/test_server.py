import json
import tempfile
import unittest
from pathlib import Path

from app import server
from app.server import ArchiveHandler


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.original_live = server.LIVE
        self.tempdir = tempfile.TemporaryDirectory()
        server.LIVE = Path(self.tempdir.name) / "missing.json"

    def tearDown(self):
        server.LIVE = self.original_live
        self.tempdir.cleanup()

    def request(self, path):
        handler = ArchiveHandler.__new__(ArchiveHandler)
        handler.path = path
        captured = {}

        def send(status, body, content_type):
            captured.update(status=status, body=body, content_type=content_type)

        handler._send = send
        handler.do_GET()
        return captured

    def test_health(self):
        response = self.request("/api/health")
        self.assertEqual(response["status"], 200)
        self.assertEqual(json.loads(response["body"]), {"status": "ok", "mode": "demo"})

    def test_dashboard_is_explicit_demo(self):
        data = json.loads(self.request("/api/dashboard")["body"])
        self.assertEqual(data["mode"], "demo")
        self.assertIsNone(data["summary"]["listening_events"])

    def test_music_route(self):
        response = self.request("/music/")
        self.assertEqual(response["status"], 200)
        self.assertIn(b'id="mode-badge"', response["body"])

    def test_music_prefixed_static_route(self):
        response = self.request("/music/app.js")
        self.assertEqual(response["status"], 200)
        self.assertIn(b"fetch('/api/dashboard')", response["body"])

    def test_live_snapshot_changes_health_mode(self):
        server.LIVE.write_text(json.dumps({"mode": "live"}), encoding="utf-8")
        response = self.request("/api/health")
        self.assertEqual(json.loads(response["body"])["mode"], "live")

    def test_oauth_client_metadata(self):
        data = json.loads(self.request("/oauth/client-metadata.json")["body"])
        self.assertEqual(data["client_id"], "https://music.manic.kr/oauth/client-metadata.json")
        self.assertIn("http://127.0.0.1:8765/callback", data["redirect_uris"])

