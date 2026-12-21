"""mapa_inicio.json (pipeline/build/mapa_inicio.py): what mapa.html reads to paint its panel at rest on a computer, a projection of simple.json."""
import json
import re
import unittest
from pathlib import Path

from pipeline.build import BUILDERS
from pipeline.build import mapa_inicio as M

WEB = Path(__file__).resolve().parent.parent / "web"


def simple():
    return {"meta": {"sources": "INE."}, "indicators": [{"key": "income", "label": "Renta", "format": "eur"}, {"key": "age_mean", "label": "Edad", "format": "years"}],
            "munis": {"cols": ["code", "name", "province", "ccaa", "population", "income", "age_mean"],
                      "rows": [["01001", "A", "01", "16", 100, 15000, 40.0], ["01002", "B", "01", "16", 300, None, 41.0], ["02001", "C", "02", "08", 0, 9000, None]]},
            "provinces": [{"code": "01", "name": "Araba", "ccaa": "16", "ccaa_name": "PV", "population": 400, "values": {"income": 15000, "age_mean": 40.7}},
                          {"code": "02", "name": "Albacete", "ccaa": "08", "ccaa_name": "CLM", "population": 0, "values": {"age_mean": 1.0}}],
            "nation": {"income": {"value": 15000, "q": [1, 2, 3, 4, 5]}, "age_mean": {"value": 40.0}},
            "series": {"years": [2015, 2024], "nation": {}, "provinces": {}, "munis": {}},
            "findings": {"income": ["Una frase."]}, "shapes": {"munis": {}}, "points": {}}


class Projection(unittest.TestCase):
    def test_only_what_the_panel_at_rest_reads(self):
        d = M.project(simple())
        self.assertEqual(set(d), {"meta", "indicators", "series", "nation", "findings", "provinces", "coverage"})
        self.assertEqual(d["series"], {"years": [2015, 2024]})
        self.assertEqual(d["nation"], {"income": {"value": 15000, "q": [1, 2, 3, 4, 5]}})
        self.assertEqual(d["findings"], {"income": ["Una frase."]})
        self.assertEqual(d["provinces"], [{"code": "01", "name": "Araba", "values": {"income": 15000}}, {"code": "02", "name": "Albacete", "values": {"income": None}}])
        self.assertEqual(d["indicators"], simple()["indicators"])

    def test_coverage_is_what_home_js_computes(self):
        # population with a value / all population; home.js isNum: anything but null (and NaN, which JSON has not)
        self.assertEqual(M.coverage(simple(), "income"), 100 / 400)
        self.assertEqual(M.project(simple())["coverage"], {"income": 0.25})

    def test_check_flags_a_stale_file(self):
        s = simple()
        doc = M.project(s)
        self.assertFalse([m for lvl, m in M.check_doc(doc, s) if lvl == "FAIL" and "projection" in m])
        s["findings"]["income"] = ["Otra."]
        self.assertTrue(any(lvl == "FAIL" and "projection" in m for lvl, m in M.check_doc(doc, s)))

    def test_registered_after_simple_json(self):
        self.assertIn("mapa_inicio", [getattr(b, "__name__", str(b)).rsplit(".", 1)[-1] for b in BUILDERS] + [str(b) for b in BUILDERS])
        self.assertEqual(M.REQUIRES, ["simple.json"])


class Page(unittest.TestCase):
    def test_the_file_in_the_repo_matches_simple_json(self):
        doc = json.loads((WEB / "data" / "mapa_inicio.json").read_text(encoding="utf-8"))
        full = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        self.assertFalse([m for lvl, m in M.check_doc(doc, full) if lvl == "FAIL"])

    def test_the_page_reads_the_light_file_first_on_a_computer_only(self):
        js = (WEB / "home" / "home.js").read_text(encoding="utf-8")
        boot = js[js.index("async function boot() {"):js.index("/* Capas panel: groups")]
        self.assertIn("fetch(dataURL('../data/mapa_inicio.json'))", js)
        self.assertIn("if ((!location.hash || location.hash === '#') && !phone()) {", boot)
        self.assertLess(boot.index("earlyPanel()"), boot.index("fetch(dataURL('../data/simple.json'))"))  # simple.json after the paint
        self.assertIn("await painted();", js)
        self.assertIn("setTimeout(ok, Math.max(0, 800 - performance.now()))", boot)  # a stalled light file holds simple.json 0.8 s at most
        self.assertIn("$('hint').hidden = !idle || phone() || booting;", js)  # no invitation to click before the map answers
        self.assertIn("booting = false; shellSync();", boot)
        self.assertIn("st.key = 'income';", js[js.index("async function earlyPanel()"):])  # = M.KEY
        self.assertEqual(M.KEY, "income")
        self.assertIn("for (const k in cache) if (k[0] === 'c') delete cache[k];", boot)  # the light coverage does not outlive it
        html = (WEB / "mapa.html").read_text(encoding="utf-8")
        d = re.search(r'home/home\.js\?v=\d+&d=(\d+)', html).group(1)
        pre = html[html.index("<script>/* the data of the first view"):]
        self.assertIn('"data/mapa_inicio.json?v=%s" : "data/simple.json?v=%s"' % (d, d), pre[:pre.index("</script>")])
        self.assertIn('matchMedia("(max-width:1099px)")', pre[:pre.index("</script>")])  # = phone() in home.js
        self.assertIn("const MQ = matchMedia('(max-width:1099px)')", js)
        self.assertLess(html.index("<script>/* the data of the first view"), html.index('<link rel="stylesheet" href="home/home.css'))  # not held by the stylesheet
