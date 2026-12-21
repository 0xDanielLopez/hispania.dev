"""mapa_municipios.json (pipeline/build/mapa_municipios.py): the part of simple.json that the map pages read, so a phone downloads
0.4 MB and not 1 MB before the map paints. Nothing new: a projection, and every field the four pages read must be in it."""
import json
import re
import unittest
from pathlib import Path

from pipeline.build import BUILDERS
from pipeline.build import mapa_municipios as M

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PAGES = ("sueldos", "servicios", "gasto-espana", "personajes")


def simple():
    rows = [["01001", "Alegría-Dulantzi", "01", "16", 2981, 12.5, 0.3, 40000],
            ["41091", "Sevilla", "41", "01", 700002, 14.1, 0.2, 90000]]
    return {"meta": {"built": "x"}, "indicators": [{"key": "income"}],
            "munis": {"cols": ["code", "name", "province", "ccaa", "population", "income", "growth", "mayor_pay"], "rows": rows,
                      "mayor_ded": "ep"},
            "provinces": [{"code": "01", "name": "Araba/Álava", "ccaa": "16", "ccaa_name": "País Vasco", "population": 340000, "values": {"income": 1}},
                          {"code": "41", "name": "Sevilla", "ccaa": "01", "ccaa_name": "Andalucía", "population": 1950000, "values": {}}],
            "series": {"years": [2020]}, "shapes": {"w": 1000, "h": 919, "munis": {"01001": "M0 0L1 1Z", "41091": "M2 2L3 3Z"},
                                                   "from_world": {"s": 1, "dx": 0, "dy": 0}},
            "munis_centroid": {"01001": [0.5, 0.5], "41091": [2.5, 2.5]}}


class Projection(unittest.TestCase):
    def test_only_what_the_map_pages_read(self):
        d = M.project(simple())
        self.assertEqual(set(d), {"provinces", "munis", "shapes", "munis_centroid"})
        self.assertEqual(d["munis"]["cols"], ["code", "name", "province", "ccaa", "population", "mayor_pay"])
        self.assertEqual(d["munis"]["rows"][1], ["41091", "Sevilla", "41", "01", 700002, 90000])
        self.assertEqual(d["munis"]["mayor_ded"], "ep")
        self.assertNotIn("values", d["provinces"][0])
        self.assertEqual(d["provinces"][1]["ccaa_name"], "Andalucía")
        self.assertEqual(d["shapes"], simple()["shapes"])
        self.assertEqual(d["munis_centroid"], simple()["munis_centroid"])

    def test_a_missing_column_is_an_error(self):
        s = simple()
        s["munis"]["cols"][7] = "other"
        with self.assertRaises(ValueError):
            M.project(s)
        self.assertEqual(M.check_doc({}, s)[0][0], "FAIL")

    def test_check_flags_a_stale_file(self):
        s = simple()
        doc = M.project(s)
        s["munis"]["rows"][1][4] = 1
        self.assertTrue(any(lvl == "FAIL" and "projection" in m for lvl, m in M.check_doc(doc, s)))

    def test_registered_after_simple(self):
        self.assertIn("mapa_municipios", BUILDERS)
        self.assertEqual((M.REQUIRES, M.PRODUCES), (["simple.json"], ["mapa_municipios.json"]))


class Pages(unittest.TestCase):
    def test_the_four_pages_read_it_and_not_simple(self):
        for p in PAGES:
            js = (WEB / p / f"{p}.js").read_text(encoding="utf-8")
            self.assertIn("getJSON('../data/mapa_municipios.json')", js, p)
            self.assertNotIn("getJSON('../data/simple.json')", js, p)

    def test_every_field_the_pages_read_is_in_the_file(self):
        cols, fields = set(), set()
        for p in PAGES:
            js = (WEB / p / f"{p}.js").read_text(encoding="utf-8")
            cols |= set(re.findall(r"\.indexOf\('([a-z_]+)'\)", js))
            fields |= set(re.findall(r"\bSI\.([a-z_]+)", js))
        self.assertTrue(cols, "no column read found: the pattern of the pages changed")
        self.assertLessEqual(cols, set(M.COLS))
        self.assertLessEqual(fields, {"provinces", "munis", "shapes", "munis_centroid"})

    def test_built_file_matches_simple(self):
        path = WEB / "data" / "mapa_municipios.json"
        self.assertTrue(path.exists())
        self.assertFalse([m for lvl, m in M.check(WEB / "data") if lvl == "FAIL"])


if __name__ == "__main__":
    unittest.main()
