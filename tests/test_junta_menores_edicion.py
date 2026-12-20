import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline.sources import junta_menores as jm

DS = "9fd6091c-535a-4762-b4f0-938c61ec0e95"
RS = "2a2dc763-53b0-4918-87ec-ec218a910de5"


def package(names):
    res = [{"format": "CSV", "url": f"https://h.example/datosabiertos/portal/dataset/{DS}/resource/{RS}/download/{n}"} for n in names]
    return json.dumps({"result": {"resources": res}}).encode()


class Resp:
    def __init__(self, body):
        self.body = body
    def read(self, *a):
        return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Discover(unittest.TestCase):
    def test_full_year_file_found(self):
        with mock.patch.object(jm.urllib.request, "urlopen", return_value=Resp(package(["menores_2026_v1_20270301.csv"]))):
            self.assertEqual(jm.discover_year(2026), (DS, RS, "menores_2026_v1_20270301.csv"))

    def test_partial_year_file_is_ignored(self):
        with mock.patch.object(jm.urllib.request, "urlopen", return_value=Resp(package(["menores_202603_v1_20261015.csv"]))):
            self.assertIsNone(jm.discover_year(2026))

    def test_probe_failure_is_none(self):
        with mock.patch.object(jm.urllib.request, "urlopen", side_effect=jm.urllib.error.URLError("down")):
            self.assertIsNone(jm.discover_year(2026))

    def test_garbage_is_none(self):
        with mock.patch.object(jm.urllib.request, "urlopen", return_value=Resp(b"<html>")):
            self.assertIsNone(jm.discover_year(2026))


class Editions(unittest.TestCase):
    def test_newest_found(self):
        ed = jm.known_editions(date(2027, 3, 1), lambda y: (DS, RS, f"menores_{y}_v1_1.csv") if y == 2026 else None)
        self.assertEqual(max(ed), 2026)
        self.assertIn(2025, ed)

    def test_nothing_newer_gives_floor(self):
        self.assertEqual(jm.known_editions(date(2027, 3, 1), lambda y: None), jm.FILES)

    def test_floor_when_clock_is_old(self):
        self.assertEqual(jm.known_editions(date(2024, 1, 1), lambda y: 1 / 0), jm.FILES)


class Cached(unittest.TestCase):
    def test_offline_newest_cached(self):
        d = Path(tempfile.mkdtemp())
        for n in ("menores_2024_v1_1.csv", "menores_2025_v1_2.csv", "menores_2026_v1_3.csv", "menores_202603_v1_4.csv"):
            (d / n).write_text("x")
        with mock.patch.object(jm.JuntaMenores, "raw_dir", d), mock.patch.object(jm.fetch, "read_manifest", return_value={}):
            c = jm.JuntaMenores()._cached()
        self.assertEqual(sorted(c), [2024, 2025, 2026])
        self.assertEqual(c[2026][1], "menores_2026_v1_3.csv")

    def test_empty_cache_gives_floor(self):
        d = Path(tempfile.mkdtemp())
        with mock.patch.object(jm.JuntaMenores, "raw_dir", d), mock.patch.object(jm.fetch, "read_manifest", return_value={}):
            c = jm.JuntaMenores()._cached()
        self.assertEqual({y: n for y, (_ds, n) in c.items()}, {y: v[2] for y, v in jm.FILES.items()})



class VersionOrder(unittest.TestCase):
    def test_v10_comes_after_v2(self):
        names = ["menores_2026_v2_20270110.csv", "menores_2026_v10_20270301.csv", "menores_2026_v9_20270201.csv"]
        self.assertEqual(max(names, key=jm.version_key), "menores_2026_v10_20270301.csv")

    def test_a_broken_answer_is_no_edition(self):
        import http.client
        with mock.patch.object(jm.urllib.request, "urlopen", side_effect=http.client.IncompleteRead(b"")):
            self.assertIsNone(jm.discover_year(2026))

if __name__ == "__main__":
    unittest.main()
