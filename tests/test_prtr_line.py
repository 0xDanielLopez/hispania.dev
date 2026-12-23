"""The PRTR line of the municipality page (web/home/facts.js prtrHTML, wired in simple.js): variant A chosen on 21-12-2026, the
count of complexes and the CO2 to air, with the province; a municipality with 1 or 2 complexes gets no figures of its own."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# variant B chosen on 22-12-2026: on its own line, no underline (a colour alone inside the sentence would fail link-in-text-block)
LINK = '<a class="m-lk" href="emisiones.html#m=%s">Ver la provincia en los mapas de emisiones ›</a>'


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Line(unittest.TestCase):
    def run_line(self, d, codes):
        facts = (ROOT / "web" / "home" / "facts.js").as_uri()
        prog = (f"const {{ prtrHTML, FACT_FILES }} = await import({json.dumps(facts)});\n"
                f"const d = {json.dumps(d)};\n"
                f"console.log(JSON.stringify({{ out: {json.dumps(codes)}.map((c) => prtrHTML(d, c)), files: FACT_FILES.prtr }}));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)

    def test_variant_a(self):
        d = {"year": 2024, "pocos": ["41011", "51001"],
             "provincias": {"41": {"c": 217, "r": 140, "air": {"co2": 1350397}}, "28": {"c": 90, "r": 50, "air": {}}},
             "municipios": {"41004": {"c": 19, "r": 13, "air": {"co2": 896168}}, "28079": {"c": 30, "r": 20, "air": {}}}}
        r = self.run_line(d, ["41004", "41011", "28079", "41002", "51001"])
        many, few, no_co2, none, alone = r["out"]
        self.assertEqual(many, '<p class="cap m-extra m-prtr">🏭 Industria y granjas del registro de emisiones (PRTR) 2024: '
                               '<b>19 complejos</b> (13 notificaron), <b>896.168 t de CO2</b> al aire al año. '
                               'Provincia: 217 complejos, 1.350.397 t de CO2' + LINK % "41004" + '</p>')
        self.assertEqual(few, '<p class="cap m-extra m-prtr">🏭 Industria y granjas del registro de emisiones (PRTR) 2024: 1 o 2 complejos. '
                              'Con menos de 3 no damos sus cifras: van en el total de la provincia (217 complejos, 1.350.397 t de CO2)' + LINK % "41011" + '</p>')
        self.assertNotIn("t de CO2", no_co2)  # no CO2 figure from 3 complexes: nothing invented
        self.assertIn("<b>30 complejos</b> (20 notificaron). Provincia: 90 complejos" + LINK % "28079" + "</p>", no_co2)
        self.assertEqual(none, "")  # no complex at all: no line
        self.assertEqual(alone, '<p class="cap m-extra m-prtr">🏭 Industria y granjas del registro de emisiones (PRTR) 2024: 1 o 2 complejos. '
                                'Con menos de 3 no damos sus cifras</p>')  # Ceuta: no province block, no province named, no link
        self.assertEqual(r["files"], "emisiones")

    def test_link_is_a_line_of_its_own(self):
        self.assertIn(".m-lk{display:block;width:fit-content;", (ROOT / "web" / "simple" / "simple.css").read_text(encoding="utf-8"))

    def test_wiring_in_the_panel_of_the_map(self):
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        for t in ("cpLine(code) + emLine(code) + fuelLine(prov)", "cpAttr(), emAttr(),", "(!EM.data && !EM.err)", "prtrHTML = (...a) => noEmo(prtrH(...a))", "'../data/emisiones.json'"):
            self.assertIn(t, js)
        self.assertIn("#pbody .m-lk{display:block;width:fit-content;", (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8"))

    def test_wiring(self):
        js = (ROOT / "web" / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("h(F.alq, alqHTML) + h(F.edar, edarHTML) + h(F.prtr, prtrHTML)", js)
        self.assertIn("att('prtr', 'Emisiones. ')", js)
        self.assertIn("prtrHTML, muniElecHTML } from '../home/facts.js?v=11'", js)


if __name__ == "__main__":
    unittest.main()
