#!/usr/bin/env python3
"""Read-only MCP discovery against Melon's official endpoint.

This script never calls a Melon data tool. It only initializes an MCP session and
requests tools/list so the available names and JSON input schemas can be reviewed
before a collector is implemented.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_ENDPOINT = "https://mcp.melon.com/mcp/"
PROTOCOL_VERSION = "2025-03-26"


class AuditError(RuntimeError):
    pass


@dataclass(frozen=True)
class Response:
    payload: dict[str, Any]
    session_id: str | None


def parse_mcp_body(body: bytes, content_type: str) -> dict[str, Any]:
    text = body.decode("utf-8")
    if "text/event-stream" not in content_type:
        value = json.loads(text)
        if not isinstance(value, dict):
            raise AuditError("MCP response is not a JSON object")
        return value

    events: list[dict[str, Any]] = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        data = "\n".join(
            line[5:].lstrip() for line in block.splitlines() if line.startswith("data:")
        )
        if data:
            value = json.loads(data)
            if isinstance(value, dict):
                events.append(value)
    if not events:
        raise AuditError("SSE response did not contain a JSON data event")
    return events[-1]


def post_jsonrpc(
    endpoint: str, method: str, params: dict[str, Any], request_id: int,
    session_id: str | None = None,
) -> Response:
    message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "manicshim-music-archive-audit/0.1",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request(
        endpoint, data=json.dumps(message).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = parse_mcp_body(response.read(), response.headers.get_content_type())
            next_session = response.headers.get("Mcp-Session-Id") or session_id
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise AuditError(f"MCP request failed: {exc}") from exc
    if "error" in payload:
        raise AuditError(f"MCP error: {payload['error']}")
    return Response(payload, next_session)


def post_notification(endpoint: str, method: str, session_id: str | None) -> None:
    message = {"jsonrpc": "2.0", "method": method}
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "manicshim-music-archive-audit/0.1",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request(
        endpoint, data=json.dumps(message).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=20):
            pass
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AuditError(f"MCP notification failed: {exc}") from exc


def discover(endpoint: str) -> dict[str, Any]:
    initialized = post_jsonrpc(
        endpoint,
        "initialize",
        {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "manicshim-music-archive-audit", "version": "0.1.0"},
        },
        1,
    )
    post_notification(endpoint, "notifications/initialized", initialized.session_id)
    tools: list[dict[str, Any]] = []
    cursor: str | None = None
    request_id = 2
    while True:
        params = {"cursor": cursor} if cursor else {}
        listed = post_jsonrpc(endpoint, "tools/list", params, request_id, initialized.session_id)
        result = listed.payload.get("result", {})
        page = result.get("tools", [])
        if not isinstance(page, list):
            raise AuditError("tools/list result has no tools array")
        tools.extend(page)
        cursor = result.get("nextCursor")
        if not cursor:
            break
        request_id += 1
    return {
        "endpoint": endpoint,
        "protocol": initialized.payload.get("result", {}).get("protocolVersion"),
        "server_info": initialized.payload.get("result", {}).get("serverInfo"),
        "tool_count": len(tools),
        "tools": tools,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = discover(args.endpoint)
    except AuditError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
