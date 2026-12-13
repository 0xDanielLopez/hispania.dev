"""Embalses layer: source miteco_embalses (MITECO Boletín Hidrológico, service Embalses_Mapa), builder embalses and the front-page wiring.

The fixture is 5 features of the real service answer of 13-12-2026 (bulletin of 8-12-2026), verbatim, without the other 370.
"""
import copy
import json
import re
import subprocess
import unittest
from pathlib import Path

from pipeline.build import capas, embalses
from pipeline.sources.miteco_embalses import USE_LIST, display_name, parse

ROOT = Path(__file__).resolve().parents[1]
FIX = json.loads((ROOT / "tests" / "fixtures" / "embalses_mapa_2026-12-08.json").read_text(encoding="utf-8"))
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
SPRITE = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")


class SourceTest(unittest.TestCase):
    def test_parse_real_rows(self):
        out = parse(copy.deepcopy(FIX))
        self.assertEqual(out["week"], "2026-12-08")
        self.assertEqual(out["dropped"], {"source_rows": 5, "outside_box": 0, "no_capacity": 0})
        by = {i[1]: i for i in out["items"]}
        self.assertEqual(sorted(by), ["Albarellos", "Celemín", "El Grado", "El Vellón (Pedrezuela)", "Nª Sª de Agavanzal"])
        g = by["El Grado"]
        self.assertEqual((g[4], USE_LIST[g[5]], g[6], g[7], g[8]), ("Ebro", "consuntivo", 400, 253, 44))
        a = by["Albarellos"]
        self.assertEqual((a[4], USE_LIST[a[5]], a[6], a[7], a[8]), ("Miño - Sil", "hidroelectrico", 91, 32, -6))
        c = by["Celemín"]
        self.assertAlmostEqual(c[2], -5.777, places=3)
        self.assertAlmostEqual(c[3], 36.2999, places=3)
        self.assertEqual([i[0] for i in out["items"]], sorted(i[0] for i in out["items"]))

    def test_display_name(self):
        self.assertEqual(display_name("Grado, El"), "El Grado")
        self.assertEqual(display_name("Peares, Os"), "Os Peares")
        self.assertEqual(display_name("Agavanzal, Nª Sª de"), "Nª Sª de Agavanzal")
        self.assertEqual(display_name("Vellón,El-(Pedrezuela)"), "El Vellón (Pedrezuela)")
        self.assertEqual(display_name("Tinto, Odiel y Piedras"), "Tinto, Odiel y Piedras")  # not an article: untouched
        self.assertEqual(display_name("Loteta (La)"), "La Loteta")
        self.assertEqual(display_name("Alcañiz (Estanca)"), "Alcañiz (Estanca)")  # a second name in brackets stays
        self.assertEqual(display_name("  Zahara-El  Gastor "), "Zahara-El Gastor")

    def test_refuses_what_is_not_one_complete_week(self):
        with self.assertRaises(ValueError):
            parse({"error": {"code": 400, "message": "Invalid query"}})
        cut = copy.deepcopy(FIX)
        cut["exceededTransferLimit"] = True
        with self.assertRaises(ValueError):
            parse(cut)
        mixed = copy.deepcopy(FIX)
        mixed["features"][0]["attributes"]["fecha"] -= 7 * 864e5
        with self.assertRaises(ValueError):
            parse(mixed)
        use = copy.deepcopy(FIX)
        use["features"][0]["attributes"]["Uso"] = "Otro"
        with self.assertRaises(ValueError):
            parse(use)

    def test_drops_rows_without_position_or_capacity(self):
        doc = copy.deepcopy(FIX)
        doc["features"][0]["geometry"] = {"x": -15.5, "y": 28.1}  # Gran Canaria: the bulletin is peninsular
        doc["features"][1]["attributes"]["agua_total"] = 0
        out = parse(doc)
        self.assertEqual(out["dropped"], {"source_rows": 5, "outside_box": 1, "no_capacity": 1})
        self.assertEqual(len(out["items"]), 3)


class BuilderTest(unittest.TestCase):
    def setUp(self):
        self.doc = embalses.build_doc(parse(copy.deepcopy(FIX)))

    def test_totals_are_the_sums_of_every_reservoir(self):
        t = self.doc["meta"]["totals"]
        self.assertEqual((t["count"], t["capacity"], t["stored"]), (5, 613, 385))
        self.assertEqual(t["pct"], round(100 * 385 / 613, 1))
        ebro = next(a for a in self.doc["areas"] if a["name"] == "Ebro")
        self.assertEqual((ebro["count"], ebro["capacity"], ebro["stored"], ebro["pct"]), (1, 400, 253, 63.2))

    def test_check_passes_on_the_fixture_shape_but_not_on_bad_rows(self):
        res = embalses.check_doc(self.doc, 5000, 5)
        fails = [m for s, m in res if s == "FAIL"]
        self.assertEqual(fails, [m for m in fails if m.startswith("5 reservoirs (expected")])  # only the count range fails on 5 rows
        bad = copy.deepcopy(self.doc)
        bad["items"][0][7] = bad["items"][0][6] * 2  # more water than 120 % of the capacity
        bad["items"][1][2] = -15.5
        bad["items"][1][3] = 28.1  # Gran Canaria
        self.assertIn("bad:", " ".join(m for s, m in embalses.check_doc(bad, 5000, 5) if s == "FAIL"))
        area = copy.deepcopy(self.doc)
        area["areas"][0]["capacity"] += 10
        self.assertIn("`areas` match the items", [m for s, m in embalses.check_doc(area, 5000, 5) if s == "FAIL"])
        wrong = copy.deepcopy(self.doc)
        wrong["meta"]["totals"]["stored"] += 10
        self.assertIn("`totals` are the sums of all the reservoirs", [m for s, m in embalses.check_doc(wrong, 5000, 5) if s == "FAIL"])

    def test_built_file_passes_its_check(self):
        path = ROOT / "web" / "data" / "embalses.json"
        if not path.exists():
            self.skipTest("web/data/embalses.json not built")
        res = embalses.check(ROOT / "web" / "data")
        self.assertEqual([m for s, m in res if s == "FAIL"], [])
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn("MITECO", doc["meta"]["attribution"])
        self.assertIn("Ley 37/2007", doc["meta"]["license"])

    def test_capas_counts_the_layer(self):
        self.assertIn("reservoirs", capas.KEYS)
        self.assertIn("reservoirs", capas.COUNTED)
        out = capas.count_layers({"points": {}}, {"items": []}, {"items": []}, {"items": []}, {"items": []}, embalses={"items": [[1], [2]]})
        self.assertEqual(out["reservoirs"], {"count": 2})


class WiringTest(unittest.TestCase):
    def test_state_keys_defs_and_dispatch(self):
        for needle in ("gauges: false, reservoirs: false", "'edar', 'gauges', 'reservoirs', 'quakes'", "reservoirs: ['💧', 'Embalses (agua embalsada)', '']",
                       "function setReservoirs", "function drawReservoirs", "  drawReservoirs();", "gaugesAttr(), reservoirsAttr(), quakesAttr()",
                       "k === 'reservoirs' ? hasTrains()", "else if (k === 'reservoirs') setReservoirs(on);",
                       "else if (k === 'reservoirs') { if (on !== st.layers.reservoirs) setReservoirs(on); }",
                       "aireLegend(); mixLegend(); reservoirsLegend();"):
            self.assertIn(needle, JS)
        self.assertEqual(JS.count("reservoirsLegend();"), 2)  # renderLegend and renderAttr
        # review 13-12: the credit (MITECO asks to cite the source) must be in the normal view, not only in the Terrorismo one
        self.assertIn("st.layers.gauges ? gaugesAttr() : '', st.layers.reservoirs ? reservoirsAttr() : ''", JS)
        self.assertEqual(JS.count("reservoirsAttr()"), 3)  # the function, the normal view, the Terrorismo view

    def test_election_views_hide_legend_and_tips_like_aire(self):
        self.assertIn("!SC.on && !HS.on && !aiElHidden() && !RV.err", JS)
        self.assertIn("const reservoirAt = (px, py) => (aiElHidden() ? null : areaPtAt(RV, 'reservoirs', px, py));", JS)

    def test_group_icon_and_unique_colour(self):
        self.assertIn("['Agua', ['bano', 'edar', 'gauges', 'reservoirs']]", JS)
        self.assertIn("reservoirs: ['droplets', '#2f6fb5']", JS)
        self.assertIn('<symbol id="i-droplets"', SPRITE)
        icons = re.search(r"const LAYER_ICON = \{(.*?)\};", JS).group(1)
        self.assertEqual(len(re.findall(r"#2f6fb5", icons)), 1)

    def test_tooltip_wins_over_the_gauging_station_under_it(self):
        # the ROEA 'embalse' gauging stations sit at the same dams: with both layers on, the reservoir tip comes first
        tip = next(l for l in JS.splitlines() if l.startswith("function pointTipAt("))
        self.assertLess(tip.index("reservoirAt(px, py)"), tip.index("gaugeAt(px, py)"))

    def test_tooltip_and_legend_escape_and_say_the_week(self):
        for field in ("esc(it.n)", "esc(it.a)", "esc(rvWeek())"):
            self.assertIn(field, JS)
        self.assertIn("Boletín del ${esc(rvWeek())} (datos provisionales)", JS)
        self.assertIn("España peninsular: ", JS)

    def test_row_mapper_never_overwrites_the_point_position(self):
        line = next(l for l in JS.splitlines() if l.startswith("const reservoirsLoad = "))
        self.assertIsNone(re.search(r"[{,]\s*[xy]\s*:", line), line)

    def test_bands_cover_0_to_over_100(self):
        src = re.search(r"const RV_BANDS = (\[.*?\]);\n", JS).group(1).replace("Infinity", "1e9").replace("'", '"')
        tops = [b[0] for b in json.loads(src)]
        self.assertEqual(tops, [25, 50, 75, 1e9])
        self.assertEqual(len(re.search(r"const RV_COL = \[(.*?)\];", JS).group(1).split("', '")), 4)

    def test_home_js_parses_as_a_module(self):
        r = subprocess.run(["node", "--input-type=module", "--check"], input=JS, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[:500])


if __name__ == "__main__":
    unittest.main()
