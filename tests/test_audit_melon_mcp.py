import json
import unittest

from scripts.audit_melon_mcp import AuditError, parse_mcp_body


class ParseMcpBodyTests(unittest.TestCase):
    def test_parses_json(self):
        payload = {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}
        self.assertEqual(parse_mcp_body(json.dumps(payload).encode(), "application/json"), payload)

    def test_parses_sse(self):
        body = b'event: message\ndata: {"jsonrpc":"2.0","id":2,"result":{"tools":[]}}\n\n'
        self.assertEqual(parse_mcp_body(body, "text/event-stream")["id"], 2)

    def test_rejects_empty_sse(self):
        with self.assertRaises(AuditError):
            parse_mcp_body(b": keepalive\n\n", "text/event-stream")


if __name__ == "__main__":
    unittest.main()

