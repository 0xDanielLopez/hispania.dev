"""alquiler.json (pipeline/build/alquiler.py) and its line in the municipality page (web/home/facts.js alqHTML, wired in simple.js)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import alquiler as A

ROOT = Path(__file__).resolve().parent.parent


def interim(towns, provinces=None):
    """The serpavi interim as the builder reads it: JSON, so the year keys are text."""
    doc = {"years": list(range(2011, 2025)), "file_date": "2026-03-09",
           "attribution": "Fuente: Ministerio de Vivienda y Agenda Urbana, Sistema Estatal de Referencia del Precio del Alquiler de "
                          "Vivienda (SERPAVI), base de datos 2011-2024 (fichero actualizado el 09-03-2026).",
           "municipalities": {c: {"name": "x", "province": "y", "years": y} for c, y in towns.items()},
           "provinces": provinces if provinces is not None else {"41": {"name": "Sevilla", "years": {"2024": {"m2_flat": 8.36}}}}}
    return json.loads(json.dumps(doc))


SEVILLA = {"2023": {"m2_flat": 8.8}, "2024": {"n_flat": 34668, "n_house": 1175, "m2_flat": 9.17, "m2_flat_p25": 7.32, "rent_flat": 668.33,
                                              "m2_house": 6.04, "area_flat": 75.0}}


class Build(unittest.TestCase):
    def test_doc(self):
        towns = {"41091": SEVILLA,
                 "41001": {"2024": {"n_flat": 3, "n_house": 20, "m2_house": 2.57}},       # houses only (Aguadulce)
                 "41002": {"2024": {"n_flat": 4, "n_house": 6}},                          # counts and no price: left out
                 "41003": {"2023": {"n_flat": 12, "m2_flat": 5.1}, "2024": {"n_flat": 9}},  # a price only before the last year: left out
                 "99999": SEVILLA}                                                         # not a municipality of the map
        doc = A.build_doc(interim(towns), {"41091", "41001", "41002", "41003"})
        m = doc["municipios"]
        self.assertEqual(doc["year"], 2024)
        self.assertEqual(m["41091"], {"m": 9.17, "r": 668, "n": 34668, "u": 6.04})
        self.assertEqual(m["41001"], {"u": 2.57})
        self.assertEqual(set(m), {"41091", "41001"})
        self.assertEqual(doc["provincias"], {"41": {"m": 8.36}})
        self.assertIn("no precios de anuncios", doc["meta"]["note"])
        self.assertIn("SERPAVI", doc["meta"]["attribution"])
        self.assertEqual(check.privacy_violations(doc), [])

    def test_check(self):
        towns = {f"{i:05d}": SEVILLA for i in range(1001, 1001 + A.MIN_TOWNS)}
        provinces = {f"{i:02d}": {"name": "x", "years": {"2024": {"m2_flat": 7.0}}} for i in range(1, 53)}
        doc = A.build_doc(interim(towns, provinces), set(towns))
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "alquiler.json"
            f.write_text(json.dumps(doc), encoding="utf-8")
            self.assertFalse([m for lvl, m in A.check(tmp) if lvl == "FAIL"], A.check(tmp))
            for broken, what in ((lambda d: d["municipios"]["01001"].update(m=41.0), "rents per m2"),
                                 (lambda d: d["municipios"]["01002"].update(r=9000), "whole-flat"),
                                 (lambda d: d["municipios"]["01003"].pop("m"), "whole-flat"),  # r and n without m
                                 (lambda d: d["provincias"].pop("52"), "provinces"),
                                 (lambda d: d["meta"].update(attribution="x"), "attribution")):
                d = json.loads(json.dumps(doc))
                broken(d)
                f.write_text(json.dumps(d), encoding="utf-8")
                self.assertTrue([1 for lvl, m in A.check(tmp) if lvl == "FAIL" and what in m], (what, A.check(tmp)))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Html(unittest.TestCase):
    def test_alq_html_in_node(self):
        facts = (ROOT / "web" / "home" / "facts.js").as_uri()
        d = {"year": 2024, "provincias": {"41": {"m": 8.36}},
             "municipios": {"41091": {"m": 9.17, "r": 668, "n": 34668, "u": 6.04}, "41001": {"u": 2.57}, "28079": {"m": 13.97, "n": 300447}}}
        prog = (f"const {{ alqHTML, FACT_FILES }} = await import({json.dumps(facts)});\n"
                f"const d = {json.dumps(d)};\n"
                "console.log(JSON.stringify({ sev: alqHTML(d, '41091'), house: alqHTML(d, '41001'), noprov: alqHTML(d, '28079'), "
                "missing: alqHTML(d, '41002'), files: FACT_FILES.alq }));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["sev"], '<p class="cap m-extra m-alq">🏘️ Alquiler mediano de vivienda habitual 2024: pisos <b>9,17 €/m² al mes</b> '
                                     '(34.668 pisos alquilados; provincia: 8,36 €/m²), <b>668 €</b> al mes el piso entero; casas <b>6,04 €/m²</b>. '
                                     'Según la declaración de la renta: no son precios de anuncios</p>')
        self.assertEqual(out["house"], '<p class="cap m-extra m-alq">🏘️ Alquiler mediano de vivienda habitual 2024: casas <b>2,57 €/m² al mes</b>. '
                                       'Según la declaración de la renta: no son precios de anuncios</p>')
        self.assertIn("pisos <b>13,97 €/m² al mes</b> (300.447 pisos alquilados). Según", out["noprov"])  # no province figure: nothing invented
        self.assertEqual(out["missing"], "")
        self.assertEqual(out["files"], "alquiler")

    def test_wiring(self):
        js = (ROOT / "web" / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("h(F.veh, vehHTML) + h(F.alq, alqHTML)", js)
        self.assertIn("att('alq', 'Alquiler. ')", js)
        self.assertIn("alqHTML, edarHTML, prtrHTML, muniElecHTML } from '../home/facts.js?v=13'", js)
        self.assertIn("facts.js?v=13", (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8"))
        self.assertIn("simple/simple.js?v=55&d=68", (ROOT / "web" / "municipio.html").read_text(encoding="utf-8"))
        doc = json.loads((ROOT / "web" / "data" / "alquiler.json").read_text(encoding="utf-8"))
        self.assertFalse([m for lvl, m in A.check(ROOT / "web" / "data") if lvl == "FAIL"])
        self.assertEqual(doc["municipios"]["28079"]["m"], 13.97)  # Madrid 2024, the file's median (13.968...)


if __name__ == "__main__":
    unittest.main()
