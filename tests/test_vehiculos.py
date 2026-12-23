"""vehiculos.json (pipeline/build/vehiculos.py) and its line in the municipality page (web/home/facts.js vehHTML, wired in simple.js)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import vehiculos as V

ROOT = Path(__file__).resolve().parent.parent


def town(pop, cars, age=12.79, el=29):
    return {"name": "x", "pop": pop, "cars": cars, "vehicles": cars + 500, "cars_age": age, "electrified": el,
            "label_b": 1, "label_c": 1, "label_eco": 1, "label_0": 1, "no_label": 1}


def interim(towns):
    cars = sum(t["cars"] for t in towns.values() if t["cars"] is not None)
    pop = sum(t["pop"] for t in towns.values())
    return {"year": 2025, "attribution": "Origen de los datos: Dirección General de Tráfico (DGT), Datos municipales - información general 2025.",
            "municipalities": towns, "nation": {"cars": cars, "pop": pop, "cars_per_1000": round(cars / pop * 1000, 1), "electrified": 7}}


class Build(unittest.TestCase):
    def test_doc(self):
        towns = {"01001": town(2961, 1737), "28069": town(88, 12761, age=3.0), "41091": town(686741, 320425, age=12.3, el=3786),
                 "48916": dict(town(4563, 0), cars=None, cars_age=None, electrified=None), "99999": town(10, 5)}
        doc = V.build_doc(interim(towns), {"01001", "28069", "41091", "48916"})
        m = doc["municipios"]
        self.assertEqual(m["01001"], {"c": 1737, "k": 587, "a": 12.8, "e": 29})
        self.assertEqual(m["28069"]["k"], 145011)  # a rental fleet: kept, not clamped
        self.assertNotIn("48916", m)  # no figures in the file: left out, never 0
        self.assertNotIn("99999", m)  # not a municipality of the map
        self.assertEqual(doc["nation"]["k"], round(doc["nation"]["c"] / sum(t["pop"] for t in towns.values()) * 1000))
        self.assertIn("domiciliado", doc["meta"]["note"])
        self.assertEqual(check.privacy_violations(doc), [])

    def test_check(self):
        towns = {f"{i:05d}": town(2000, 1050) for i in range(1001, 9101)}
        doc = V.build_doc(interim(towns), set(towns))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "vehiculos.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertFalse([m for lvl, m in V.check(tmp) if lvl == "FAIL"], V.check(tmp))
            doc["municipios"]["01001"]["a"] = 45
            (Path(tmp) / "vehiculos.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in V.check(tmp) if lvl == "FAIL" and "car ages" in m])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Html(unittest.TestCase):
    def test_veh_html_in_node(self):
        facts = (ROOT / "web" / "home" / "facts.js").as_uri()
        d = {"year": 2025, "meta": {"fleet_note_per_1000": 1500}, "nation": {"k": 525},
             "municipios": {"41091": {"c": 320425, "k": 465, "a": 12.3, "e": 3786}, "28069": {"c": 12761, "k": 145011, "a": 3.0, "e": 1127},
                            "01001": {"c": 1737, "k": 587}}}
        prog = (f"const {{ vehHTML, FACT_FILES }} = await import({json.dumps(facts)});\n"
                f"const d = {json.dumps(d)};\n"
                "console.log(JSON.stringify({ sev: vehHTML(d, '41091'), fleet: vehHTML(d, '28069'), bare: vehHTML(d, '01001'), "
                "missing: vehHTML(d, '48916'), files: FACT_FILES.veh }));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["sev"], '<p class="cap m-extra m-veh">🚗 Vehículos domiciliados 2025: <b>320.425 turismos</b>, 465 por 1.000 habitantes '
                                     '(España: 525), antigüedad media <b>12,3 años</b>; 3.786 vehículos electrificados</p>')
        self.assertIn("145.011 por 1.000 habitantes", out["fleet"])
        self.assertIn("Cuenta dónde está domiciliado cada vehículo, también los de empresas, no dónde circula</p>", out["fleet"])
        self.assertNotIn("Cuenta dónde", out["sev"])
        self.assertEqual(out["bare"], '<p class="cap m-extra m-veh">🚗 Vehículos domiciliados 2025: <b>1.737 turismos</b>, 587 por 1.000 habitantes (España: 525)</p>')
        self.assertEqual(out["missing"], "")
        self.assertEqual(out["files"], "vehiculos")

    def test_wiring(self):
        js = (ROOT / "web" / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("h(F.ibi, ibiHTML) + h(F.veh, vehHTML)", js)
        self.assertIn("att('veh', 'Vehículos. ')", js)
        self.assertIn("vehHTML, alqHTML, edarHTML, prtrHTML, muniElecHTML } from '../home/facts.js?v=11'", js)
        self.assertIn("simple/simple.js?v=51&d=65", (ROOT / "web" / "municipio.html").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "web" / "data" / "vehiculos.json").is_file())


if __name__ == "__main__":
    unittest.main()
