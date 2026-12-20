"""interior_crime finds the newest annual closing by itself and refuses a closing without full-year rows."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.sources import interior_crime as ic


class Tables(unittest.TestCase):
    def test_the_ids_follow_the_year(self):
        self.assertEqual(ic.table_ids(2025), ("1509012", "1509011", "1509010"))
        self.assertEqual(ic.table_ids(2024), ("1409012", "1409011", "1409010"))
        self.assertEqual(ic.table_ids(2026), ("1609012", "1609011", "1609010"))


class LatestYear(unittest.TestCase):
    def served(self, years):
        ids = {t for y in years for t in ic.table_ids(y)}
        return lambda table: table in ids

    def test_a_new_closing_needs_its_three_tables(self):
        self.assertEqual(ic.latest_year(False, [2024, 2025], date(2027, 3, 10), self.served({2026})), 2026)
        partial = lambda t: t in ic.table_ids(2026)[:2]  # the community table is not out yet
        self.assertEqual(ic.latest_year(False, [2024, 2025], date(2027, 3, 10), partial), 2025)

    def test_nothing_newer_or_a_failed_probe_keeps_the_newest_cached(self):
        self.assertEqual(ic.latest_year(False, [2024, 2025], date(2026, 12, 20), self.served(set())), 2025)
        self.assertEqual(ic.latest_year(False, [2025, 2026], date(2028, 3, 1), self.served(set())), 2026)
        self.assertEqual(ic.latest_year(False, [], date(2026, 12, 20), self.served(set())), ic.FLOOR_YEAR)

    def test_offline_takes_the_newest_cached(self):
        self.assertEqual(ic.latest_year(True, [2024, 2025, 2026], date(2028, 1, 1), self.served({2027})), 2026)

    def test_an_html_page_or_an_error_is_not_served(self):
        class R:
            def __init__(self, ctype, body):
                self.headers, self.body = {"Content-Type": ctype}, body

            def read(self, n):
                return self.body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with mock.patch.object(ic.urllib.request, "urlopen", return_value=R("text/html", b"<html>")):
            self.assertFalse(ic.table_served("1609012"))
        with mock.patch.object(ic.urllib.request, "urlopen", return_value=R("text/csv", b"Geograf\xc3\xada;Tipolog")):
            self.assertTrue(ic.table_served("1609012"))
        import http.client
        with mock.patch.object(ic.urllib.request, "urlopen", side_effect=http.client.IncompleteRead(b"")):
            self.assertFalse(ic.table_served("1609012"))


class CachedYears(unittest.TestCase):
    def test_only_years_with_all_three_tables(self):
        with tempfile.TemporaryDirectory() as d:
            for t in ic.table_ids(2025) + ic.table_ids(2024) + ic.table_ids(2026)[:2]:
                (Path(d) / f"{t}.csv").write_text("x")
            src = ic.InteriorCrime()
            with mock.patch.object(ic.InteriorCrime, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                self.assertEqual(src._cached_years(), [2024, 2025])


class FullYearRows(unittest.TestCase):
    def test_a_closing_without_full_year_rows_fails(self):
        src = ic.InteriorCrime()
        quarter = ({"28079": {"name": "Madrid", "2026": {}}}, {}, set())  # rows of another period: no 2026 total
        with mock.patch.object(ic.InteriorCrime, "_cached_years", return_value=[2025, 2026]), \
                mock.patch.object(ic, "read_rows", return_value=[]), \
                mock.patch.object(ic, "parse_table", return_value=quarter):
            with self.assertRaisesRegex(ValueError, "enero-diciembre 2026"):
                src.process()


if __name__ == "__main__":
    unittest.main()
