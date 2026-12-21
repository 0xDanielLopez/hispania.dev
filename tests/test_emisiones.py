"""emisiones.json (pipeline/build/emisiones.py): only municipalities with 3 or more complexes, only figures from 3 or more complexes,
provinces over every complex, whole tonnes, no name of anything."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import check
from pipeline.build import BUILDERS
from pipeline.build import emisiones as E

CO2, CH4, NH3 = "Dióxido de carbono (CO2)", "Metano (CH4)", "Amoniaco (NH3)"


def rel(**media):
    """{medium: {pollutant: (kg, n)}} -> the interim shape."""
    return {m: {p: {"kg": kg, "n": n} for p, (kg, n) in pols.items()} for m, pols in media.items()}


def area(c, r, **media):
    return {"complexes": c, "reporting": r, "sectors": {"1": c}, "releases": rel(**media)}


# Every pollutant of the fixed list must exist in the national total, as in the real register.
NATION = area(9000, 6000,
              air={v[0]: (5e9, 400) for v in E.AIR.values()}, water={v[0]: (4e6, 90) for v in E.WATER.values()})


def interim():
    return {
        "year": 2024, "complexes_date": "2026-12-21",
        "municipalities": {
            "41004": area(5, 4, air={CO2: (2_500_000.0, 4), CH4: (900_000.0, 2), NH3: (400.0, 3)}, soil={"Plomo": (1e6, 5)}),
            "41001": area(2, 2, air={CO2: (9e9, 2)}),   # 2 complexes: not shown on its own
            "41002": area(1, 1, air={CO2: (9e9, 1)}),
            "41003": area(0, 0),                          # no complex: in neither list
            "08077": area(3, 3, air={CO2: (1_000_000.0, 3), "Plomo": (5e6, 3)}, water={"Nitrógeno total": (499.0, 3)}),
        },
        "provinces": {
            # the complexes of 41001, 41002 and 41004, and one more with no municipality joined
            "41": area(9, 7, air={CO2: (9e9, 8), CH4: (905_000.0, 3)}),
            "08": area(4, 3, air={CO2: (1_000_000.0, 3)}),
        },
        "nation": copy.deepcopy(NATION),
    }


class Doc(unittest.TestCase):
    def setUp(self):
        self.d = E.build_doc(interim())

    def test_municipality_with_two_complexes_is_absent(self):
        self.assertEqual(set(self.d["municipios"]), {"41004", "08077"})
        self.assertEqual(self.d["pocos"], ["41001", "41002"])  # 1 or 2 complexes: listed by code only
        self.assertFalse(set(self.d["pocos"]) & set(self.d["municipios"]))
        self.assertNotIn("41003", json.dumps(self.d))  # 0 complexes (not in the interim): in neither

    def test_pollutant_from_two_complexes_is_absent(self):
        m = self.d["municipios"]["41004"]
        self.assertEqual(m["c"], 5)
        self.assertEqual(m["r"], 4)
        self.assertEqual(m["air"], {"co2": 2500})  # methane n=2, ammonia 0.4 t
        self.assertNotIn("water", m)  # a medium with nothing to show is absent, soil never published

    def test_rounding_and_small_figures(self):
        self.assertEqual(self.d["municipios"]["08077"]["air"], {"co2": 1000})  # lead is not on the list
        self.assertNotIn("water", self.d["municipios"]["08077"])  # 0.499 t rounds to 0: left out, never 0
        self.assertEqual(E._area(area(3, 3, air={CO2: (500.0, 3)}))["air"], {"co2": 1})  # 0.5 t rounds up
        self.assertNotIn("air", E._area(area(3, 3, air={CO2: (499.9, 3)})))

    def test_province_keeps_what_the_small_municipalities_add(self):
        p = self.d["provincias"]["41"]
        self.assertEqual((p["c"], p["r"]), (9, 7))
        self.assertEqual(p["air"], {"co2": 9_000_000, "ch4": 905})
        self.assertNotIn("41001", self.d["municipios"])

    def test_nation_has_every_listed_pollutant(self):
        n = self.d["nation"]
        self.assertEqual(set(n["air"]), set(E.AIR))
        self.assertEqual(set(n["water"]), set(E.WATER))
        self.assertEqual(set(self.d["meta"]["pollutants"]), set(E.AIR) | set(E.WATER))
        self.assertEqual(self.d["meta"]["min_complexes"], 3)

    def test_attribution(self):
        a = self.d["meta"]["attribution"]
        self.assertIn("PRTR-España", a)
        self.assertIn("emisiones de 2024", a)
        self.assertIn("21-12-2026", a)

    def test_renamed_pollutant_is_an_error(self):
        p = interim()
        del p["nation"]["releases"]["air"][CO2]
        with self.assertRaises(ValueError):
            E.build_doc(p)

    def test_nothing_carries_a_name(self):
        self.assertEqual(check.privacy_violations(self.d), [])
        text = json.dumps(self.d, ensure_ascii=False)
        for s in ("Plomo", "soil", "name\": \"x"):
            self.assertNotIn(s, text)

    def test_deterministic(self):
        self.assertEqual(json.dumps(E.build_doc(interim())), json.dumps(E.build_doc(interim())))


def subtraction_interim():
    """Province 28: 3 complexes with CO2 in 28001, 4 in 28002 and 2 more in municipalities with 1-2 complexes, so the province
    minus both municipalities would be the CO2 of 2 complexes. Spain: one complex more than the published provinces."""
    p = interim()
    p["municipalities"]["28001"] = area(3, 3, air={CO2: (1_000_000.0, 3)})
    p["municipalities"]["28002"] = area(4, 4, air={CO2: (5_000_000.0, 4)})
    p["municipalities"]["28003"] = area(2, 2, air={CO2: (7_000_000.0, 2)})
    p["provinces"]["28"] = area(9, 9, air={CO2: (13_000_000.0, 9)})
    p["nation"]["releases"]["air"][CH4] = {"kg": 5e6, "n": 4}  # province 41 has 3 of them: Spain minus provinces = 1 complex
    return p


class Subtraction(unittest.TestCase):
    def test_province_minus_municipalities_never_gives_one_or_two_complexes(self):
        d = E.build_doc(subtraction_interim())
        self.assertNotIn("air", d["municipios"]["28001"])  # the smallest municipal figure goes out: the rest is now 5 complexes
        self.assertEqual(d["municipios"]["28002"]["air"], {"co2": 5000})
        self.assertEqual(d["provincias"]["28"]["air"], {"co2": 13000})  # the province figure, the one on the page, stays
        self.assertEqual(E.remainders(subtraction_interim(), d["municipios"], d["provincias"], d["nation"]), [])

    def test_spain_minus_provinces_never_gives_one_or_two_complexes(self):
        d = E.build_doc(subtraction_interim())
        self.assertNotIn("ch4", d["nation"]["air"])  # the Spain figure goes out, not a province
        self.assertEqual(d["provincias"]["41"]["air"]["ch4"], 905)
        self.assertIn("co2", d["nation"]["air"])

    def test_check_flags_a_subtraction(self):
        p = subtraction_interim()
        d = E.build_doc(p)
        d["municipios"]["28001"]["air"] = {"co2": 1000}  # put back the figure that was taken out
        with tempfile.TemporaryDirectory() as t, mock.patch.object(E, "load_interim", return_value=p):
            (Path(t) / "emisiones.json").write_text(json.dumps(d), encoding="utf-8")
            res = E.check(t)
        self.assertTrue(any(s == "FAIL" and "subtraction" in m and "'28'" in m for s, m in res), res)


class Counts(unittest.TestCase):
    def test_province_with_two_complexes_is_not_in_the_file(self):
        p = interim()
        p["municipalities"]["51001"] = area(2, 1)
        p["provinces"]["51"] = area(2, 1)  # one municipality, two complexes: the province would be its own count
        d = E.build_doc(p)
        self.assertNotIn("51", d["provincias"])
        self.assertIn("51001", d["pocos"])

    def test_reporting_count_of_one_or_two_complexes_is_left_out(self):
        p = interim()
        p["provinces"]["08"] = area(5, 4, air={CO2: (1_000_000.0, 3)})  # 08077 has 3: 2 more outside it
        d = E.build_doc(p)
        self.assertEqual(d["provincias"]["08"]["c"], 5)
        self.assertNotIn("r", d["provincias"]["08"])  # 4 minus 3 would say whether those 2 reported
        self.assertEqual(d["provincias"]["41"]["r"], 7)  # 41: 4 outside 41004, the count stays
        self.assertEqual(E.count_rests(d["municipios"], d["provincias"], d["nation"]), [])


class Check(unittest.TestCase):
    def test_registered(self):
        self.assertIn("emisiones", BUILDERS)
        self.assertEqual((E.REQUIRES, E.PRODUCES), (["prtr"], ["emisiones.json"]))

    def test_check_flags_a_small_municipality(self):
        d = E.build_doc(interim())
        d["municipios"]["41001"] = {"c": 2, "r": 2, "air": {"co2": 9000}}
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "emisiones.json").write_text(json.dumps(d), encoding="utf-8")
            res = E.check(t)
        self.assertTrue(any(s == "FAIL" and "fewer than 3 complexes" in m for s, m in res))
        d["pocos"] = ["41001"]
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "emisiones.json").write_text(json.dumps(d), encoding="utf-8")
            res = E.check(t)
        self.assertTrue(any(s == "FAIL" and "overlapping" in m for s, m in res))
        self.assertTrue(any(s == "FAIL" and "municipalities with" in m for s, m in res))  # far below the 900 floor

    def test_missing_file_is_a_note(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(E.check(t)[0][0], "NOTE")


if __name__ == "__main__":
    unittest.main()
