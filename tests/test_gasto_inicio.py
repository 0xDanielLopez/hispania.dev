"""gasto_inicio.json (pipeline/build/gasto_inicio.py): what gasto-espana.html reads for its default view, a projection of gasto_municipios.json."""
import json
import unittest
from pathlib import Path

from pipeline.build import BUILDERS
from pipeline.build import gasto_inicio as G

WEB = Path(__file__).resolve().parent.parent / "web"


def gasto():
    return {"meta": {"year": 2024, "counts": {"municipios": 3}},
            "nombres": {"1": "Servicios", "16": "Limpieza", "23": "Servicios sociales", "92": "Administracion", "9": "x"},
            "municipios": {
                "01001": {"nofin": 100.0, "pol": {"16": 40.0, "23": 10.0, "92": 50.0}, "pop": 5, "pc": 20.0},
                "02002": {"nofin": 200.0, "pol": {"16": 200.0, "99": 1.0}, "pop": 6, "pc": 33.3},
                "41091": {"nofin": 900.0, "pol": {"16": 400.0, "23": 100.0, "92": 400.0}, "pop": 700000, "pc": 1.5}}}


class Projection(unittest.TestCase):
    def test_only_the_default_policy_outside_the_default_municipality(self):
        d = G.project(gasto())
        self.assertEqual(set(d), {"meta", "nombres", "polcodes", "municipios"})
        self.assertEqual(d["municipios"]["01001"], {"nofin": 100.0, "pol": {"23": 10.0}})
        self.assertEqual(d["municipios"]["02002"], {"nofin": 200.0, "pol": {}})  # no default policy: absent, the page reads 0
        self.assertEqual(d["municipios"]["41091"], gasto()["municipios"]["41091"])  # its card is part of the first view
        self.assertEqual(d["meta"], gasto()["meta"])
        self.assertEqual(d["nombres"], gasto()["nombres"])

    def test_polcodes_are_what_the_page_derives(self):
        # two-character codes with a name, in any municipality, sorted: "99" has no name, "9" is not two characters
        self.assertEqual(G.project(gasto())["polcodes"], ["16", "23", "92"])

    def test_check_flags_a_stale_file(self):
        g = gasto()
        doc = G.project(g)
        self.assertFalse([m for lvl, m in G.check_doc(doc, g) if lvl == "FAIL" and "projection" in m])
        g["municipios"]["01001"]["nofin"] = 1.0
        self.assertTrue(any(lvl == "FAIL" and "projection" in m for lvl, m in G.check_doc(doc, g)))

    def test_check_flags_extra_policies(self):
        g = gasto()
        doc = G.project(g)
        doc["municipios"]["01001"]["pol"]["16"] = 40.0
        self.assertTrue(any(lvl == "FAIL" and "only the default policy" in m for lvl, m in G.check_doc(doc, g)))

    def test_registered_after_gasto(self):
        names = list(BUILDERS)
        self.assertLess(names.index("gasto"), names.index("gasto_inicio"))
        self.assertEqual((G.REQUIRES, G.PRODUCES), (["gasto_municipios.json"], ["gasto_inicio.json"]))


class Built(unittest.TestCase):
    def test_built_file_matches_gasto_municipios(self):
        self.assertTrue((WEB / "data" / "gasto_inicio.json").exists())
        self.assertFalse([m for lvl, m in G.check(WEB / "data") if lvl == "FAIL"])

    def test_same_figures_for_the_default_view_as_the_full_file(self):
        full = json.loads((WEB / "data" / "gasto_municipios.json").read_text(encoding="utf-8"))
        ini = json.loads((WEB / "data" / "gasto_inicio.json").read_text(encoding="utf-8"))
        self.assertEqual(set(full["municipios"]), set(ini["municipios"]))
        for c, m in full["municipios"].items():
            self.assertEqual(ini["municipios"][c]["nofin"], m["nofin"])
            self.assertEqual(ini["municipios"][c]["pol"].get(G.DEF_POL), m["pol"].get(G.DEF_POL))
        self.assertIn(G.DEF_POL, ini["polcodes"])



class SameDefaultsAsThePage(unittest.TestCase):
    def test_the_builder_and_the_page_agree_on_the_default_view(self):
        js = (Path(__file__).resolve().parent.parent / "web" / "gasto-espana" / "gasto-espana.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"\bDEF_POL = '" + G.DEF_POL + "'")
        self.assertRegex(js, r"\bDEF_MUNI = '" + G.DEF_MUNI + "'")

if __name__ == "__main__":
    unittest.main()
