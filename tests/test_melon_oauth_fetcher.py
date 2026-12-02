import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from scripts.melon_oauth_fetcher import FetchError, _artist_ids, _metadata_url, _months, _tool_arguments


class MelonOAuthFetcherTests(unittest.TestCase):
    def test_authorization_metadata_url_preserves_issuer_path(self):
        self.assertEqual(_metadata_url("https://auth.example/tenant"), "https://auth.example/.well-known/oauth-authorization-server/tenant")

    def test_generates_twelve_calendar_months(self):
        now = datetime(2026, 2, 1, tzinfo=ZoneInfo("Asia/Seoul"))
        values = _months(now)
        self.assertEqual((len(values), values[0], values[-1]), (12, "202503", "202602"))

    def test_builds_arguments_from_advertised_schema(self):
        tool = {"name": "fans", "inputSchema": {"type": "object", "properties": {"page": {"type": "integer"}, "limit": {"type": "integer", "maximum": 50}}, "required": ["page"]}}
        self.assertEqual(_tool_arguments(tool), {"page": 1, "limit": 50})

    def test_refuses_unknown_required_argument(self):
        tool = {"name": "fans", "inputSchema": {"type": "object", "properties": {"mystery": {"type": "string"}}, "required": ["mystery"]}}
        with self.assertRaises(FetchError):
            _tool_arguments(tool)

    def test_extracts_artist_ids_from_nested_fan_response(self):
        value = {"fans": [{"artist_id": 123}, {"artist": {"artistSeq": "456"}}]}
        self.assertEqual(_artist_ids(value), ["123", "456"])


if __name__ == "__main__":
    unittest.main()
