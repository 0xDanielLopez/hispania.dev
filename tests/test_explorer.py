"""pipeline.build.explorer (counties.json), economy.land_of and their pipeline.check functions on synthetic data."""

import unittest

from pipeline import check
from pipeline.build import economy, explorer

class Counties(unittest.TestCase):
    def test_row_nulls_and_values(self):
        muni = {"code": "01001", "name": "X", "province": "01", "ccaa": "16", "area_km2": 20.0}
        rec = {"pop": 1000, "pop_2021": 800, "age_mean": 44.1, "pct65": 0.2, "foreign_2026": 100, "total_2026": 1000,
               "hh_size": 2.5, "income_pp": 15000.0, "below60": None, "pop15": 800, "higher_ed": 200,
               "dw_total": 500, "dw_non_primary": 100, "tourist_homes": 25, "born_abroad_2026": 150,
               "imm_sum": 30, "imm_pop_sum": 3000, "crime_total": 50}
        row = explorer.county_row(muni, rec, "PV", None, 5)
        d = dict(zip(explorer.COLUMNS, row))
        self.assertEqual((d["density"], d["growth"], d["foreign"], d["higher_education"]), (50, 0.25, 0.1, 0.25))
        self.assertIsNone(d["poverty"])
        self.assertIsNone(d["auf"])
        self.assertEqual((d["dwellings_total"], d["non_primary"], d["tourist"], d["born_abroad"]), (500, 0.2, 0.05, 0.15))
        self.assertEqual((d["immigration"], d["crime_rate"]), (10.0, 50.0))
        # a municipality without crime data (under 20,000 inhabitants) has null, never 0
        rec2 = {k: v for k, v in rec.items() if k != "crime_total"}
        self.assertIsNone(dict(zip(explorer.COLUMNS, explorer.county_row(muni, rec2, "PV", None, 5)))["crime_rate"])
        empty = dict(zip(explorer.COLUMNS, explorer.county_row(muni, None, "PV", None, -1)))
        self.assertTrue(all(empty[k] is None for k in ("population", "density", "growth", "foreign", "income", "cell")))


class Land(unittest.TestCase):
    def test_sums_over_members_and_null(self):
        cover = [[10, 20, 0, 40], [0, 0, 30, 60], [0, 0, 0, 0]]
        index = {"m0": 0, "m1": 1, "m2": 2}
        self.assertEqual(economy.land_of(["m0", "m1"], index, cover), {"forest": 0.1, "crop": 0.2, "developed": 0.3})
        self.assertIsNone(economy.land_of(["m2"], index, cover))
        self.assertIsNone(economy.land_of(["m0"], index, None))


class Checks(unittest.TestCase):
    def report(self):
        return check.Report(quiet=True)

    def test_counties_rows_must_match_world(self):
        muni = {"code": "01001", "name": "X", "province": "01", "ccaa": "16", "area_km2": 20.0}
        doc = explorer.build_counties(["01001"], {"01001": muni}, {}, {"16": "PV"}, {}, [0], "v")
        world = {"counties": [{"geoid": "01001"}], "owner": [0]}
        r = self.report()
        check.check_counties_file(r, doc, world, [])
        self.assertFalse(r.failed)
        world["counties"].append({"geoid": "01002"})
        r = self.report()
        check.check_counties_file(r, doc, world, [])
        self.assertTrue(r.failed)

    def test_land_check(self):
        r = self.report()
        check.check_land(r, "t", [{"land": {"forest": 0.5, "crop": 0.6, "developed": 0.1}}])
        self.assertTrue(r.failed)


if __name__ == "__main__":
    unittest.main()
