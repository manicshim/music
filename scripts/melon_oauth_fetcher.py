#!/usr/bin/env python3
"""Authorize once and fetch Melon MCP archive inputs for the hourly timer."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
import time
import urllib.parse
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.archive import KST, parse_result
from scripts.audit_melon_mcp import parse_mcp_body

ENDPOINT = "https://mcp.melon.com/mcp/"
DEFAULT_TOKEN_FILE = Path("/home/manic/.config/manic-music/melon-oauth.json")
CALLBACK = "http://127.0.0.1:8765/callback"
CLIENT_METADATA_URL = "https://music.manic.kr/oauth/client-metadata.json"
MONTH_NAMES = 12


class FetchError(RuntimeError):
    pass


def _json(response: requests.Response) -> dict[str, Any]:
    response.raise_for_status()
    value = response.json()
    if not isinstance(value, dict):
        raise FetchError("expected a JSON object")
    return value


def _metadata_url(issuer: str) -> str:
    parsed = urllib.parse.urlsplit(issuer.rstrip("/"))
    path = parsed.path.rstrip("/")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, f"/.well-known/oauth-authorization-server{path}", "", ""))


def discover_oauth(endpoint: str = ENDPOINT) -> tuple[dict[str, Any], dict[str, Any]]:
    configured_authorize = os.environ.get("MELON_OAUTH_AUTHORIZATION_ENDPOINT")
    configured_token = os.environ.get("MELON_OAUTH_TOKEN_ENDPOINT")
    if configured_authorize and configured_token:
        issuer = os.environ.get("MELON_OAUTH_ISSUER") or f"{urllib.parse.urlsplit(configured_authorize).scheme}://{urllib.parse.urlsplit(configured_authorize).netloc}"
        return (
            {"resource": endpoint, "authorization_servers": [issuer], "configured_endpoints": True},
            {"issuer": issuer, "authorization_endpoint": configured_authorize, "token_endpoint": configured_token, "code_challenge_methods_supported": ["S256"], "configured_endpoints": True},
        )
    probe = requests.post(endpoint, headers={"Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "manicshim-music-archive", "version": "1.0"}}}, timeout=20)
    challenge = probe.headers.get("WWW-Authenticate", "")
    resource_url = None
    for key in ("resource_metadata", "resource_metadata_url"):
        marker = f'{key}="'
        if marker in challenge:
            resource_url = challenge.split(marker, 1)[1].split('"', 1)[0]
            break
    origin = urllib.parse.urlsplit(endpoint)
    candidates = [resource_url] if resource_url else []
    candidates += [
        f"{origin.scheme}://{origin.netloc}/.well-known/oauth-protected-resource{origin.path.rstrip('/')}",
        f"{origin.scheme}://{origin.netloc}/.well-known/oauth-protected-resource",
    ]
    resource = None; diagnostics=[]
    for url in candidates:
        if not url:
            continue
        response = requests.get(url, timeout=20)
        diagnostics.append(f"{url} -> {response.status_code}")
        if response.ok:
            resource = _json(response)
            break
    base = f"{origin.scheme}://{origin.netloc}"
    if resource:
        servers = resource.get("authorization_servers") or []
        if not servers:
            raise FetchError("Melon resource metadata has no authorization server")
        issuer = str(servers[0])
    else:
        # Melon currently behaves like an MCP 2025-03-26 server. That version
        # used the MCP origin as the authorization-server issuer.
        issuer = base
        resource = {"resource": endpoint, "authorization_servers": [issuer], "legacy_discovery": True}
    auth_response = requests.get(_metadata_url(issuer), timeout=20)
    diagnostics.append(f"{_metadata_url(issuer)} -> {auth_response.status_code}")
    if auth_response.ok:
        auth = _json(auth_response)
    elif resource.get("legacy_discovery"):
        raise FetchError(
            "Melon did not publish OAuth authorization metadata; set "
            "MELON_OAUTH_ISSUER, MELON_OAUTH_AUTHORIZATION_ENDPOINT, and "
            "MELON_OAUTH_TOKEN_ENDPOINT (do not use the nonexistent "
            "https://mcp.melon.com/authorize fallback): " + "; ".join(diagnostics)
        )
    else:
        raise FetchError("authorization metadata was not found: " + "; ".join(diagnostics))
    if auth.get("issuer", "").rstrip("/") != issuer.rstrip("/"):
        raise FetchError("authorization issuer mismatch")
    if "S256" not in auth.get("code_challenge_methods_supported", []):
        raise FetchError("authorization server does not advertise PKCE S256")
    return resource, auth


def _save_secret(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _register(auth: dict[str, Any]) -> dict[str, Any]:
    endpoint = auth.get("registration_endpoint")
    if not endpoint:
        raise FetchError("Melon authorization server does not support dynamic registration")
    response = requests.post(endpoint, json={
        "client_name": "MANICSHIM MUSIC ARCHIVE",
        "redirect_uris": [CALLBACK],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "none",
        "application_type": "native",
    }, timeout=20)
    if not response.ok:
        detail = response.text[:500].replace("\n", " ")
        raise FetchError(f"dynamic registration failed at {endpoint}: HTTP {response.status_code} {detail}")
    return _json(response)


def authorize(token_file: Path, endpoint: str = ENDPOINT) -> None:
    resource, auth = discover_oauth(endpoint)
    configured_id = os.environ.get("MELON_OAUTH_CLIENT_ID")
    if configured_id:
        client = {"client_id": configured_id, "token_endpoint_auth_method": "client_secret_post" if os.environ.get("MELON_OAUTH_CLIENT_SECRET") else "none"}
        if os.environ.get("MELON_OAUTH_CLIENT_SECRET"):
            client["client_secret"] = os.environ["MELON_OAUTH_CLIENT_SECRET"]
    else:
        # Current MCP prefers an HTTPS Client ID Metadata Document. Melon
        # rejects legacy dynamic registration with HTTP 403.
        client = {"client_id": CLIENT_METADATA_URL, "token_endpoint_auth_method": "none"}
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(32)
    scope = " ".join(resource.get("scopes_supported") or auth.get("scopes_supported") or [])
    params = {
        "response_type": "code", "client_id": client["client_id"], "redirect_uri": CALLBACK,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
    }
    if "kauth.kakao.com" not in auth.get("issuer", ""):
        params["resource"] = endpoint
    if scope:
        params["scope"] = scope
    url = f"{auth['authorization_endpoint']}?{urllib.parse.urlencode(params)}"
    result: dict[str, str] = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            for key in ("code", "state", "error", "error_description"):
                if query.get(key):
                    result[key] = query[key][0]
            body = "Melon authorization received. You may close this window.".encode()
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *_: Any) -> None:
            return

    server = HTTPServer(("127.0.0.1", 8765), CallbackHandler)
    print("Open this URL in a browser and approve Melon access:\n")
    print(url, "\n")
    webbrowser.open(url)
    server.timeout = 300
    server.handle_request()
    server.server_close()
    if result.get("state") != state or not result.get("code"):
        raise FetchError(result.get("error_description") or result.get("error") or "OAuth callback failed")
    token_data = {
        "grant_type": "authorization_code", "code": result["code"], "redirect_uri": CALLBACK,
        "client_id": client["client_id"], "code_verifier": verifier,
    }
    if "kauth.kakao.com" not in auth.get("issuer", ""):
        token_data["resource"] = endpoint
    if client.get("client_secret"):
        token_data["client_secret"] = client["client_secret"]
    token = _json(requests.post(auth["token_endpoint"], data=token_data, timeout=20))
    token["expires_at"] = int(time.time()) + int(token.get("expires_in", 3600))
    _save_secret(token_file, {"endpoint": endpoint, "resource": resource, "auth": auth, "client": client, "token": token})
    print(f"OAuth credentials saved with mode 0600: {token_file}")


def _access_token(path: Path) -> tuple[str, dict[str, Any]]:
    saved = json.loads(path.read_text(encoding="utf-8"))
    token = saved["token"]
    if int(token.get("expires_at", 0)) > int(time.time()) + 120:
        return token["access_token"], saved
    refresh = token.get("refresh_token")
    if not refresh:
        raise FetchError("access token expired and no refresh token was issued; run --authorize again")
    data = {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": saved["client"]["client_id"]}
    if "kauth.kakao.com" not in saved["auth"].get("issuer", ""):
        data["resource"] = saved["endpoint"]
    if saved["client"].get("client_secret"):
        data["client_secret"] = saved["client"]["client_secret"]
    response = _json(requests.post(saved["auth"]["token_endpoint"], data=data, timeout=20))
    if "refresh_token" not in response:
        response["refresh_token"] = refresh
    response["expires_at"] = int(time.time()) + int(response.get("expires_in", 3600))
    saved["token"] = response
    _save_secret(path, saved)
    return response["access_token"], saved


class McpClient:
    def __init__(self, endpoint: str, token: str):
        self.endpoint, self.request_id, self.session_id = endpoint, 1, None
        self.http = requests.Session(); self.http.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream", "Content-Type": "application/json"})
        self.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "manicshim-music-archive", "version": "1.0"}})
        self.notify("notifications/initialized")

    def _headers(self) -> dict[str, str]:
        return {"Mcp-Session-Id": self.session_id} if self.session_id else {}

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": self.request_id, "method": method, "params": params}; self.request_id += 1
        response = self.http.post(self.endpoint, json=payload, headers=self._headers(), timeout=60); response.raise_for_status()
        self.session_id = response.headers.get("Mcp-Session-Id") or self.session_id
        value = parse_mcp_body(response.content, response.headers.get("Content-Type", ""))
        if value.get("error"):
            raise FetchError(f"MCP {method} failed: {value['error']}")
        return value.get("result", {})

    def notify(self, method: str) -> None:
        response = self.http.post(self.endpoint, json={"jsonrpc": "2.0", "method": method}, headers=self._headers(), timeout=30)
        response.raise_for_status()

    def call(self, name: str, arguments: dict[str, Any]) -> str:
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise FetchError(f"Melon tool failed: {name}")
        structured = result.get("structuredContent", {})
        if isinstance(structured, dict) and isinstance(structured.get("result"), str):
            return structured["result"]
        for item in result.get("content", []):
            if item.get("type") == "text":
                return item.get("text", "")
        raise FetchError(f"Melon tool returned no result: {name}")

    def tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            params = {"cursor": cursor} if cursor else {}
            result = self.request("tools/list", params)
            tools.extend(item for item in result.get("tools", []) if isinstance(item, dict))
            cursor = result.get("nextCursor")
            if not cursor:
                return tools


def _tool_arguments(tool: dict[str, Any], artist_id: str | None = None) -> dict[str, Any]:
    """Use advertised defaults and only conservative paging/artist values."""
    schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = schema.get("required") if isinstance(schema.get("required"), list) else []
    arguments: dict[str, Any] = {}
    for name, value in properties.items():
        spec = value if isinstance(value, dict) else {}
        if "default" in spec:
            arguments[name] = spec["default"]
        elif name in {"page", "start", "offset"}:
            arguments[name] = 1 if name != "offset" else 0
        elif name in {"limit", "size", "page_size", "pageSize"}:
            arguments[name] = min(int(spec.get("maximum", 100)), 100)
        elif artist_id and "artist" in name.lower() and (name in required or spec.get("type") in {"string", "integer"}):
            arguments[name] = int(artist_id) if spec.get("type") == "integer" and artist_id.isdigit() else artist_id
    unresolved = [name for name in required if name not in arguments]
    if unresolved:
        raise FetchError(f"cannot safely infer required arguments for {tool.get('name')}: {', '.join(unresolved)}")
    return arguments


def _artist_ids(value: Any) -> list[str]:
    found: set[str] = set()
    def visit(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if key.lower().replace("_", "") in {"artistid", "artistseq"} and isinstance(child, (str, int)):
                    found.add(str(child))
                visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)
    visit(value)
    return sorted(found)


def _months(now: datetime) -> list[str]:
    values=[]
    for offset in range(MONTH_NAMES - 1, -1, -1):
        index=now.year*12+now.month-1-offset; year,month0=divmod(index,12); values.append(f"{year:04d}{month0+1:02d}")
    return values


def fetch(output: Path, token_file: Path) -> None:
    token, saved = _access_token(token_file); client = McpClient(saved["endpoint"], token); now = datetime.now(KST); collected = now.strftime("%Y-%m-%d %H:%M:%S")
    tools = client.tools(); tools_by_name = {str(tool.get("name")): tool for tool in tools}
    fan_tool_name = "mymusic_get_fan_artists_with_temperature"
    history_tool_name = "mymusic_get_my_fan_artist_temperature_history"
    missing_fan_tools = [name for name in (fan_tool_name, history_tool_name) if name not in tools_by_name]
    if missing_fan_tools:
        raise FetchError("authenticated Melon MCP omitted required fan tools: " + ", ".join(missing_fan_tools))
    fan_result = client.call(fan_tool_name, _tool_arguments(tools_by_name[fan_tool_name]))
    fan_parsed = parse_result(fan_result)
    fan_histories: dict[str, str] = {}
    for artist_id in _artist_ids(fan_parsed):
        fan_histories[artist_id] = client.call(history_tool_name, _tool_arguments(tools_by_name[history_tool_name], artist_id))
    liked_pages = [{"start": start, "result": client.call("get_my_liked_music_contents", {"content_type": "songs", "size": 100, "start": start})} for start in (1,101,201,301,401)]
    playlists_raw = client.call("get_my_created_playlists", {"playlist_type": "all", "limit": 100, "page": 1})
    recent = client.call("get_recently_played_music_contents", {"content_type": "songs", "limit": 100, "page": 1})
    one_month = client.call("get_my_most_listened_songs", {"date_type": "1M", "limit": 100, "page": 1})
    three_month = client.call("get_my_most_listened_songs", {"date_type": "3M", "limit": 100, "page": 1})
    terms = _months(now)
    monthly = client.call("get_my_most_listened_songs", {"date_type": "TERM", "term_list": terms, "limit": 100, "page": 1})
    base = {"collected_at": collected, "timezone": "Asia/Seoul", "source": "melon-mcp", "liked_songs": liked_pages[0]["result"], "created_playlists": playlists_raw, "recently_played": recent, "most_listened_1m": one_month}
    extended = {"collected_at": collected, "timezone": "Asia/Seoul", "liked_pages": liked_pages, "most_listened_3m": three_month, "most_listened_monthly": monthly, "month_terms": terms}
    from app.archive import _playlists
    items = _playlists(playlists_raw)
    track_pages: dict[str,list[dict[str,Any]]] = {}
    for playlist in items:
        pid=str(playlist["playlist_seq"]); pages=max(1,(int(playlist.get("song_count",0))+99)//100); track_pages[pid]=[]
        for page in range(1,pages+1):
            track_pages[pid].append({"page":page,"result":client.call("get_playlist_tracks", {"playlist_seq":pid,"limit":100,"page":page,"service_available":False})})
    all_songs=[]
    for page in liked_pages: all_songs.extend(parse_result(page["result"]).get("songs",[]))
    artist_ids=sorted({str(a["artist_id"]) for song in all_songs for a in song.get("artists",[])})
    details={}
    for index in range(0,len(artist_ids),20):
        raw=client.call("get_music_content_details", {"content_type":"artist","content_ids":artist_ids[index:index+20]}); parsed=parse_result(raw)
        for aid,value in parsed.items():
            artist=value.get("artist",{}) if isinstance(value,dict) else {}; details[str(aid)]={"name":artist.get("artist_name"),"fan_count":artist.get("fan",{}).get("count")}
    output.mkdir(parents=True,exist_ok=True)
    documents={"melon-tools.json":{"collected_at":collected,"timezone":"Asia/Seoul","tools":tools},"fan-artists-raw.json":{"collected_at":collected,"timezone":"Asia/Seoul","source":fan_tool_name,"result":fan_result,"temperature_histories":fan_histories},"melon-raw.json":base,"extended-melon-raw.json":extended,"playlist-tracks-raw.json":{"collected_at":collected,"timezone":"Asia/Seoul","playlists":track_pages},"artist-details.json":{"collected_at":collected,"timezone":"Asia/Seoul","source":"Melon MCP get_music_content_details","artists":details}}
    for name,value in documents.items(): (output/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--authorize",action="store_true"); parser.add_argument("--output-dir",type=Path); parser.add_argument("--token-file",type=Path,default=DEFAULT_TOKEN_FILE); args=parser.parse_args()
    try:
        if args.authorize: authorize(args.token_file)
        elif args.output_dir: fetch(args.output_dir,args.token_file)
        else: parser.error("use --authorize or --output-dir")
    except (OSError,requests.RequestException,FetchError,ValueError) as exc:
        print(f"Melon OAuth fetcher failed: {exc}",file=sys.stderr); return 1
    return 0


if __name__ == "__main__": raise SystemExit(main())
