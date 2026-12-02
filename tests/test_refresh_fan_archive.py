import unittest

from scripts.refresh_fan_archive import parse_artist_ids, parse_intimacy


class FanRefreshTests(unittest.TestCase):
    def test_extracts_artist_ids_from_fan_page(self):
        source = """<a href=\"javascript:melon.link.goArtistDetail('3900204','1');\">문샤넬</a>"""
        self.assertEqual(parse_artist_ids(source), {"3900204"})

    def test_parses_authenticated_intimacy(self):
        source = """
        <span class=\"date\">2026.11.15</span>
        <button id=\"afrFacebook\" data-artistId=\"3900204\" data-userTemper=\"42\"
          data-userRank=\"130\" data-totalUserRank=\"736\" data-artistName=\"문샤넬\"></button>
        <li><span>팬</span>이 된 날<span class=\"year\">2026</span><span class=\"month_day\">11/08</span></li>
        """
        value = parse_intimacy(source, "3900204")
        self.assertEqual((value["artist_name"], value["temperature"], value["fan_rank"]), ("문샤넬", 42, 130))
        self.assertEqual(value["fan_since"], "2026.11.08")


if __name__ == "__main__":
    unittest.main()
