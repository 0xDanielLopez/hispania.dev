import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.sources import gisco_lau


class Edition(unittest.TestCase):
    today = date(2025, 6, 1)

    def served(self, years):
        return lambda url, timeout=30: any(f"_{y}_" in url for y in years)

    def test_newest_found(self):
        with mock.patch.object(gisco_lau, "edition_served", self.served({2024, 2025})):
            self.assertEqual(gisco_lau.newest_year(False, [2024], self.today), 2025)

    def test_nothing_newer_is_floor(self):
        with mock.patch.object(gisco_lau, "edition_served", self.served(set())):
            self.assertEqual(gisco_lau.newest_year(False, [2024], self.today), 2024)

    def test_probe_failure_is_floor(self):
        with mock.patch.object(gisco_lau, "edition_served", side_effect=OSError("boom")):
            self.assertEqual(gisco_lau.newest_year(False, [], self.today), 2024)

    def test_probe_failure_keeps_the_newest_cached(self):
        with mock.patch.object(gisco_lau, "edition_served", side_effect=OSError("boom")):
            self.assertEqual(gisco_lau.newest_year(False, [2024, 2025], self.today), 2025)

    def test_offline_newest_cached(self):
        self.assertEqual(gisco_lau.newest_year(True, [2024, 2026], self.today), 2026)
        self.assertEqual(gisco_lau.newest_year(True, [], self.today), 2024)

    def test_html_is_missing(self):
        with mock.patch.object(gisco_lau.fetch, "url_exists", return_value=True), mock.patch.object(gisco_lau.urllib.request, "urlopen") as u:
            r = u.return_value.__enter__.return_value
            r.status, r.headers = 206, {"Content-Type": "text/html"}
            self.assertFalse(gisco_lau.edition_served("https://x/f"))


if __name__ == "__main__":
    unittest.main()
