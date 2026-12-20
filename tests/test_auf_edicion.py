import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.sources import auf


class Edition(unittest.TestCase):
    today = date(2027, 6, 1)

    def served(self, years):
        return lambda url, timeout=30: any(f"IU{y}." in url for y in years)

    def test_newest_found(self):
        with mock.patch.object(auf, "edition_served", self.served({2026, 2027})):
            self.assertEqual(auf.newest_year(False, [2026], self.today), 2027)

    def test_nothing_newer_is_floor(self):
        with mock.patch.object(auf, "edition_served", self.served(set())):
            self.assertEqual(auf.newest_year(False, [2026], self.today), 2026)

    def test_probe_failure_is_floor(self):
        with mock.patch.object(auf, "edition_served", side_effect=OSError("boom")):
            self.assertEqual(auf.newest_year(False, [], self.today), 2026)

    def test_probe_failure_keeps_the_newest_cached(self):
        with mock.patch.object(auf, "edition_served", side_effect=OSError("boom")):
            self.assertEqual(auf.newest_year(False, [2026, 2027], self.today), 2027)

    def test_offline_newest_cached(self):
        self.assertEqual(auf.newest_year(True, [2026, 2028], self.today), 2028)
        self.assertEqual(auf.newest_year(True, [], self.today), 2026)

    def test_html_is_missing(self):
        with mock.patch.object(auf.fetch, "url_exists", return_value=True), mock.patch.object(auf.urllib.request, "urlopen") as u:
            r = u.return_value.__enter__.return_value
            r.status, r.headers = 206, {"Content-Type": "text/html"}
            self.assertFalse(auf.edition_served("https://x/f"))


if __name__ == "__main__":
    unittest.main()
