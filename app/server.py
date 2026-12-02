"""Dependency-free archive server with strictly separated live/demo data."""

from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from app.archive import SnapshotError, load_dashboard

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "web"
DEMO = ROOT / "fixtures" / "dashboard.demo.json"
LIVE = ROOT / "artifacts" / "dashboard.live.json"
OAUTH_CLIENT_METADATA = {
    "client_id": "https://music.manic.kr/oauth/client-metadata.json",
    "client_name": "MANICSHIM MUSIC ARCHIVE",
    "client_uri": "https://music.manic.kr/",
    "redirect_uris": ["http://127.0.0.1:8765/callback"],
    "grant_types": ["authorization_code", "refresh_token"],
    "response_types": ["code"],
    "token_endpoint_auth_method": "none",
    "application_type": "native",
}


class ArchiveHandler(BaseHTTPRequestHandler):
    server_version = "ManicMusicArchive/0.2"

    def _dashboard(self) -> dict:
        return load_dashboard(LIVE, DEMO)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/health":
            try:
                mode = self._dashboard()["mode"]
            except (OSError, ValueError, SnapshotError):
                mode = "error"
            body = json.dumps({"status": "ok" if mode != "error" else "degraded", "mode": mode}).encode()
            return self._send(HTTPStatus.OK, body, "application/json; charset=utf-8")
        if path == "/api/dashboard":
            try:
                body = json.dumps(self._dashboard(), ensure_ascii=False).encode()
            except (OSError, ValueError, SnapshotError) as exc:
                body = json.dumps({"error": "invalid live snapshot", "detail": str(exc)}).encode()
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR, body, "application/json; charset=utf-8")
            return self._send(HTTPStatus.OK, body, "application/json; charset=utf-8")
        if path == "/oauth/client-metadata.json":
            body = json.dumps(OAUTH_CLIENT_METADATA, ensure_ascii=False).encode()
            return self._send(HTTPStatus.OK, body, "application/json; charset=utf-8")
        if path in ("/", "/music", "/music/"):
            relative = "index.html"
        elif path.startswith("/music/"):
            relative = path.removeprefix("/music/")
        else:
            relative = path.lstrip("/")
        target = (PUBLIC / relative).resolve()
        if PUBLIC not in target.parents or not target.is_file():
            return self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self._send(HTTPStatus.OK, target.read_bytes(), f"{content_type}; charset=utf-8")


def run(host: str = "127.0.0.1", port: int = 3400) -> None:
    print(f"MANICSHIM MUSIC ARCHIVE http://{host}:{port}/music/")
    ThreadingHTTPServer((host, port), ArchiveHandler).serve_forever()


if __name__ == "__main__":
    run(os.environ.get("MUSIC_ARCHIVE_HOST", "127.0.0.1"), int(os.environ.get("MUSIC_ARCHIVE_PORT", "3400")))

