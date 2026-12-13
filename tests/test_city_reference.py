"""cities.json and states.json left web/data (13-12): the full records are the _cities / _states interims and only
data/reference/cities.json (id, name, core, x, y) stays in git for the offline readers. These tests keep it that way."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.__main__ import output_path
from pipeline.build import economy
from pipeline.core.paths import DATA, REFERENCE, WEB_DATA

ROOT = Path(__file__).resolve().parent.parent


class NotPublished(unittest.TestCase):
    def test_the_two_files_are_not_back_in_web_data(self):
        for name in ("cities.json", "states.json", "nation.json"):
            self.assertFalse((WEB_DATA / name).exists(), f"web/data/{name} is published again")

    def test_economy_writes_the_interim_and_the_reference(self):
        self.assertEqual(set(economy.PRODUCES), {"_cities", "reference/cities.json"})
        self.assertEqual(output_path("reference/cities.json"), DATA / "reference" / "cities.json")
        self.assertEqual(output_path("_cities").parent.name, "interim")

    def test_reference_is_in_git_and_valid(self):
        ref = json.loads((REFERENCE / "cities.json").read_text(encoding="utf-8"))
        r = check.Report(quiet=True)
        check.check_city_reference(r, ref)
        self.assertEqual([m for lv, m in r.lines if lv == "FAIL"], [])
        self.assertGreater(len(ref), 60)


class ReferenceCheck(unittest.TestCase):
    FULL = [{"id": "ES004F", "name": "Sevilla", "core": "41091", "x": 331.0, "y": 798.0, "yields": {"food": 1}, "population": 9},
            {"id": "ES001F", "name": "Madrid", "core": "28079", "x": 532.9, "y": 459.8, "yields": {}, "population": 10}]

    def fails(self, ref, cities=None):
        r = check.Report(quiet=True)
        check.check_city_reference(r, ref, cities)
        return [m for lv, m in r.lines if lv == "FAIL"]

    def test_projection_keeps_order_and_five_keys(self):
        ref = economy.city_reference(self.FULL)
        self.assertEqual([list(c) for c in ref], [list(check.REFERENCE_CITY_KEYS)] * 2)
        self.assertEqual([c["id"] for c in ref], ["ES004F", "ES001F"])
        self.assertEqual(self.fails(ref, self.FULL), [])

    def test_stale_reference_fails(self):
        ref = economy.city_reference(self.FULL)
        moved = [dict(c) for c in self.FULL]
        moved[0]["x"] = 400.0
        self.assertTrue(any("differs from the _cities interim" in m for m in self.fails(ref, moved)))

    def test_bad_entries_fail(self):
        ref = economy.city_reference(self.FULL)
        self.assertTrue(self.fails(ref + [dict(ref[0])]))  # duplicate id
        self.assertTrue(self.fails([{**ref[0], "core": 41091}]))  # core must be a 5-digit string
        self.assertTrue(self.fails([{**ref[0], "yields": {}}]))  # game fields never come back


class SevillaCentre(unittest.TestCase):
    """check_city_match_and_centre reads the national city position from the reference, not from web/data."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.scope = base / "web" / "city" / "sevilla"
        self.scope.mkdir(parents=True)
        for f in ("world.json", "projection.json"):
            shutil.copy(WEB_DATA / "city" / "sevilla" / f, self.scope / f)
        shutil.copy(WEB_DATA / "projection.json", base / "web" / "projection.json")
        self.ref_dir = base / "reference"
        self.ref_dir.mkdir()
        self.ref = json.loads((REFERENCE / "cities.json").read_text(encoding="utf-8"))

    def lines(self, ref):
        (self.ref_dir / "cities.json").write_text(json.dumps(ref), encoding="utf-8")
        r = check.Report(quiet=True)
        check.check_city_scope(r, self.scope, self.ref_dir)
        return r.lines

    def test_real_position_passes(self):
        lines = self.lines(self.ref)
        self.assertTrue(any(lv == "PASS" and "scope centre" in m for lv, m in lines))
        self.assertFalse([m for lv, m in lines if lv == "FAIL"])

    def test_a_city_moved_100_km_fails(self):
        moved = [{**c, "x": c["x"] + 100} if c["id"] == "ES004F" else c for c in self.ref]
        self.assertTrue(any(lv == "FAIL" and "km from the city's position" in m for lv, m in self.lines(moved)))



class CityList(unittest.TestCase):
    """_cities holds exactly id, name, core, x, y, population, counties since 13-12: anything of the strategy map's
    economy (yields, ranks, GDP, jobs, cells...) that comes back fails check."""

    def city(self, cid="ES001F", core="28079", population=10, counties=("28079",), **extra):
        c = {"id": cid, "name": cid, "core": core, "x": 1.0, "y": 1.0, "population": population, "counties": list(counties)}
        c.update(extra)
        return c

    def fails(self, cities):
        r = check.Report(quiet=True)
        check.check_cities(r, cities)
        return [m for lv, m in r.lines if lv == "FAIL"]

    def test_clean_list_passes(self):
        self.assertEqual(self.fails([self.city(), self.city("ES002F", "08019", 5, ["08019"])]), [])

    def test_any_extra_field_fails(self):
        for key in ("yields", "ranks", "peers", "footprint", "gdp", "jobs", "cell", "land", "growth"):
            got = self.fails([self.city(**{key: None})])
            self.assertTrue(any("do not have exactly" in m for m in got), (key, got))

    def test_order_members_and_core(self):
        self.assertTrue(self.fails([self.city(population=1), self.city("ES002F", "08019", 5, ["08019"])]))
        self.assertTrue(any("more than one city" in m for m in self.fails([self.city(), self.city("ES002F", "08019", 5, ["08019", "28079"])])))
        self.assertTrue(any("core is not" in m for m in self.fails([self.city(counties=["28005"])])))

    def test_economy_writes_none_of_the_removed_interims(self):
        self.assertFalse(set(economy.PRODUCES) & {"_states", "_nation", "_economy_stats"})
        src = Path(economy.__file__).read_text(encoding="utf-8")
        for name in ("ine_jobs", "ine_gdp", "_states", "_nation", "_economy_stats", "yields", "ranks", "peers", "footprint"):
            self.assertNotIn(f'"{name}"', src, name)


if __name__ == "__main__":
    unittest.main()
