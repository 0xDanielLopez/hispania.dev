"""Area allocation (world.muni_fractions) on a synthetic 2-hex / 3-municipality case, the lens metadata tables and
merge_records on invented municipalities."""

import unittest
from collections import Counter

from pipeline.build import lenses
from pipeline.build.world import muni_fractions


# Hex 0: 30 lattice points of municipality 0 and 20 of municipality 1; hex 1: 10 of municipality 0 and 10 of 2
# (points that fell in water hexes are never counted).
COUNTS = {0: Counter({0: 30, 1: 20}), 1: Counter({0: 10, 2: 10})}
FRAC = muni_fractions(COUNTS)


class Allocation(unittest.TestCase):
    def test_fractions_sum_to_one(self):
        sums = Counter()
        for parts in FRAC.values():
            for k, f in parts:
                sums[k] += f
        for k in range(3):
            self.assertAlmostEqual(sums[k], 1.0, places=12)
        self.assertEqual(dict(FRAC[0])[0], 0.75)
        self.assertEqual(dict(FRAC[1])[0], 0.25)


class Metadata(unittest.TestCase):
    """The lens tables are metadata only; city.py picks from them (lens_specs)."""

    def test_tables_hold_metadata(self):
        for table in (lenses.INE_LENSES, lenses.NEW_LENSES):
            for lid, meta in table.items():
                self.assertIsInstance(meta, dict, lid)
                for key in ("group", "name", "unit", "format", "ramp", "description"):
                    self.assertIn(key, meta, lid)
                self.assertEqual(len(meta["ramp"]), 6, lid)
        for lid, (key, meta) in lenses.LAND_LENSES.items():
            self.assertIn(key, ("forest", "crop", "developed"), lid)
            self.assertIn("name", meta)

    def test_city_picks_its_lens_metadata(self):
        from pipeline.build import city
        specs = city.lens_specs({})
        ids = [s[0] for s in specs]
        for lid in ("income", "poverty", "age", "elderly", "household", "foreign", "tourist_share", "born_abroad"):
            self.assertIn(lid, ids)
        for _, _, meta in specs:
            self.assertIsInstance(meta.get("digits"), int)  # city sets its own digits; the table's are dropped by pick
            self.assertTrue(meta["name"] and meta["unit"] and meta["description"])


class NewLenses(unittest.TestCase):
    """merge_records with the housing, migration and crime interims on invented municipalities (no real rows)."""

    HOUSING = {"municipalities": {"99001": {"dwellings_total": 100, "dwellings_primary": 60, "dwellings_non_primary": 40,
                                             "tourist_homes": 10, "tourist_beds": 50},
                                   "99002": {"dwellings_total": 200, "dwellings_primary": 190, "dwellings_non_primary": 10,
                                             "tourist_homes": None, "tourist_beds": None}}}
    MIGRATION = {"municipalities": {"99001": {
        "total": {"2021": 280, "2022": 290, "2023": 300, "2024": 310, "2026": 330},
        "foreign": {"2021": 20, "2026": 60}, "born_abroad": {"2026": 90},
        "immigrations_abroad": {"2022": 3, "2023": 6, "2024": 9}}}}
    CRIME = {"municipalities": {"99001": {"2025": {"total": 33, "burglary_dwellings": 3}, "2024": {"total": 30}}}}
    INE = {"99001": {"pop": 330}, "99002": {"pop": 500}}

    def recs(self):
        return lenses.merge_records(["99001", "99002", "99003"], self.INE, self.HOUSING, self.MIGRATION, self.CRIME)

    def test_merge_keeps_missing_as_none(self):
        a, b, c = self.recs()
        self.assertEqual((a["dw_total"], a["foreign_2026"], a["imm_sum"], a["imm_pop_sum"]), (100, 60, 18, 900))
        self.assertIsNone(b["tourist_homes"])
        self.assertIsNone(b["foreign_2026"])
        self.assertIsNone(b["crime_total"])
        self.assertIsNone(c["dw_total"])  # not in any table

    def test_immigration_needs_all_three_years(self):
        mig = {"municipalities": {"99001": {"total": {"2022": 1, "2023": 1, "2024": 1}, "immigrations_abroad": {"2022": 3, "2023": None, "2024": 9}}}}
        r = lenses.merge_records(["99001"], self.INE, self.HOUSING, mig, self.CRIME)[0]
        self.assertIsNone(r["imm_sum"])



if __name__ == "__main__":
    unittest.main()
