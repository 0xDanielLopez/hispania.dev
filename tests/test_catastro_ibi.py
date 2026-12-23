"""Catastro IBI: the header check, the parse of the latest year (verbatim rows of serie_eco_fin.csv), the builder, its check and ibiHTML (run in node)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline import check
from pipeline.build import ibi
from pipeline.sources import catastro_ibi as ci

ROOT = Path(__file__).resolve().parent.parent
HEADER = ("EJERCICIO;CODINE;MUNINENOMBRE;CPROV;PROVINCIA;CPROVNOM;C_CA;CCAA;CCAANOM;RECIBOS_URBANA;BINTEGRA_NO_EXENTA_URBANA;BLIQ_NO_EXENTA_URBANA;"
          "CINTEGRA_URBANA;CLIQUIDA_URBANA;RECIBOS_RUSTICA;BINTEGRA_NO_EXENTA_RUSTICA;BLIQ_NO_EXENTA_RUSTICA;CINTEGRA_RUSTICA;CLIQUIDA_RUSTICA;"
          "RECIBOS_BICES;BINTEGRA_BICES;BLIQUIDA_BICES;CINTEGRA_BICES;CLIQUIDA_BICES;TIPO_GENERAL_U;TIPOS_DIFERENCIADOS;TIPO_GENERAL_R;TIPO_A;"
          "UMBRAL_A;TIPO_I;UMBRAL_I;TIPO_O;UMBRAL_O;TIPO_C;UMBRAL_C;TIPO_K;UMBRAL_K;TIPO_T;UMBRAL_T;TIPO_G;UMBRAL_G;TIPO_Y;UMBRAL_Y;TIPO_E;"
          "UMBRAL_E;TIPO_R;UMBRAL_R;TIPO_P;UMBRAL_P;RECARGO_DESOCUPADOS;TIPO_BICES_A;TIPO_BICES_B;TIPO_BICES_C;TIPO_BICES_D;TIPO_ENT_GEST;"
          "TIPO_ENT_REC;TIPO_ENT_REC_EJE;EXEN_SAN;EXEN_URB;EXEN_RUS")
# verbatim rows of the real file (data/raw/catastro_ibi/serie_eco_fin.csv, decoded from ISO-8859-1)
MADRID_2024 = "'2024';'28079';'Madrid';'28';'Madrid';'28 Madrid';'11';'13';'Madrid (Comunidad de)';2261062;294176638864;294176638864;1644149733;1461998357;3198;213312429;213312429;1209481;834169;266;4506486826;4506486826;51419015;51368056;0,442;'S';0,567;;;1,135;890000;1,135;2040000;0,985;860000;0,931;20000000;;;1,135;1625000;1,135;8900000;;;;;1,294;35000000;;1,141;1,141;1,141;1,141;1;1;1;;6;6"
MADRID_2025 = "'2025';'28079';'Madrid';'28';'Madrid';'28 Madrid';'11';'13';'Madrid (Comunidad de)';2275055;290420000000;290420000000;1593826678;1442327950;3629;214459315;214459315;1215984;871004;270;4518598161;4518598161;51557205;51506246;0,428;'S';0,567;;;1,135;890000;1,135;2040000;0,985;860000;0,931;20000000;;;1,135;1625000;1,135;9505000;;;;;1,294;35000000;;1,141;1,141;1,141;1,141;1;1;1;;6;6"
SEVILLA_2025 = "'2025';'41091';'Sevilla';'41';'Sevilla';'41 Sevilla';'01';'01';'Andalucía';591846;24472822567;24472822567;186656865;166605689;1303;48432555;48432555;335153;329644;229;425659278;425659278;4847367;4787623;0,669;'S';0,692;1,1385;100000;1,1271;236950;1,1271;193000;1,1271;147000;1,1271;4550000;;;1,1271;986000;1,1271;2395000;;;;;1,1271;9300000;50;1,1385;1,1385;1,1385;1,1385;1;1;1;;6;12"
REQUEJO_2025 = "'2025';'49174';'Requejo';'49';'Zamora';'49 Zamora';'07';'07';'Castilla y León';0;5675176;31213;0;0;0;2069256;6207;18;0;0;2880124;28801;0;0;0,55;'N';0,3;;;;;;;;;;;;;;;;;;;;;;;;1;1;1;1;1;1;1;;;"
# the same row with every figure emptied: an empty cell is None, never 0
EMPTY_2025 = ";".join(["'2025'", "'49175'", "'Vacio'", "'49'", "'Zamora'", "'49 Zamora'", "'07'", "'07'", "'Castilla y León'"] + [""] * 51)


def csv_text(*rows):
    return "\r\n".join([HEADER, *rows]) + "\r\n"


def fake_towns(n):
    return [{"code": f"{2 + i // 1000:02d}{i % 1000:03d}", "receipts": 100, "quota": 34600, "rate": 0.6, "surcharge": None} for i in range(n)]


class Parse(unittest.TestCase):
    def test_header_has_the_expected_shape(self):
        self.assertEqual(len(HEADER.split(";")), ci.HEADER_COLUMNS)
        self.assertEqual(tuple(HEADER.split(";")[:4]), ci.HEADER_START)

    def test_header_check(self):
        with self.assertRaises(ValueError):
            ci.parse(csv_text(MADRID_2025).replace("RECIBOS_URBANA", "RECIBOS_URB", 1))
        with self.assertRaises(ValueError):
            ci.parse("A;B;C\r\n1;2;3\r\n")
        with self.assertRaises(ValueError):
            ci.parse(csv_text(MADRID_2025).replace("EJERCICIO", "YEAR", 1))

    def test_only_the_latest_year_and_verbatim_values(self):
        p = ci.parse(csv_text(MADRID_2024, MADRID_2025, SEVILLA_2025))
        self.assertEqual(p["year"], 2025)
        self.assertEqual(p["rows"]["28079"], {"receipts": 2275055, "quota": 1442327950, "rate": 0.428, "surcharge": None})  # the 2024 rate 0,442 is ignored
        self.assertEqual(p["rows"]["41091"], {"receipts": 591846, "quota": 166605689, "rate": 0.669, "surcharge": 50.0})
        self.assertEqual(sorted(p["rows"]), ["28079", "41091"])

    def test_empty_cells_are_none_never_zero(self):
        p = ci.parse(csv_text(EMPTY_2025, REQUEJO_2025))
        self.assertEqual(p["rows"]["49175"], {"receipts": None, "quota": None, "rate": None, "surcharge": None})
        self.assertEqual(p["rows"]["49174"], {"receipts": 0, "quota": 0, "rate": 0.55, "surcharge": None})  # a real 0 stays 0

    def test_bad_cells_and_duplicates_are_errors(self):
        with self.assertRaises(ValueError):
            ci.parse(csv_text(MADRID_2025, MADRID_2025))
        with self.assertRaises(ValueError):
            ci.parse(csv_text(MADRID_2025.replace(";0,428;", ";abc;")))
        with self.assertRaises(ValueError):
            ci.parse(csv_text(MADRID_2025.replace(";0,428;", ";-1;")))

    def test_check(self):
        rows = {t["code"]: t for t in fake_towns(7000)}
        ci.check({"year": 2025, "rows": rows})  # no error
        with self.assertRaises(ValueError):
            ci.check({"year": 2025, "rows": dict(list(rows.items())[:100])})
        with self.assertRaises(ValueError):
            ci.check({"year": 2025, "rows": {**rows, "48020": dict(rows["02000"])}})  # foral province
        with self.assertRaises(ValueError):
            ci.check({"year": 2025, "rows": {**rows, "02000": {**rows["02000"], "rate": 3.0}}})


class Build(unittest.TestCase):
    def payload(self):
        return {"year": 2025, "municipalities": [
            {"code": "28079", "receipts": 2275055, "quota": 1442327950, "rate": 0.428, "surcharge": None},
            {"code": "41091", "receipts": 591846, "quota": 166605689, "rate": 0.669, "surcharge": 50.0},
            {"code": "49174", "receipts": 0, "quota": 0, "rate": 0.55, "surcharge": None},
            {"code": "99999", "receipts": 10, "quota": 100, "rate": 0.5, "surcharge": None}]}

    def test_doc(self):
        doc = ibi.build_doc(self.payload(), {"28079", "41091", "49174"})
        self.assertEqual(doc["meta"]["attribution"], "Origen de los datos: Dirección General del Catastro (IBI, ejercicio 2025)")
        self.assertEqual(doc["ayuntamientos"]["28079"], {"t": 0.428, "m": 634})
        self.assertEqual(doc["ayuntamientos"]["41091"], {"t": 0.669, "m": 282, "s": 50.0})
        self.assertEqual(doc["ayuntamientos"]["49174"], {"t": 0.55})  # no receipts: no mean, never 0
        self.assertNotIn("99999", doc["ayuntamientos"])
        self.assertEqual(doc["nation"], {"receipts": 2866901, "quota": 1608933639, "mean": 561})
        self.assertEqual(check.privacy_violations(doc), [])

    def test_check(self):
        doc = ibi.build_doc({"year": 2025, "municipalities": fake_towns(7100)}, {t["code"] for t in fake_towns(7100)})
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ibi.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertFalse([m for lvl, m in ibi.check(tmp) if lvl == "FAIL"], ibi.check(tmp))
            doc["ayuntamientos"]["02000"]["t"] = 5
            (Path(tmp) / "ibi.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([1 for lvl, m in ibi.check(tmp) if lvl == "FAIL" and "rates" in m])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Html(unittest.TestCase):
    def test_ibi_html_in_node(self):
        facts = (ROOT / "web" / "home" / "facts.js").as_uri()
        d = {"year": 2025, "nation": {"mean": 346}, "ayuntamientos": {"28079": {"t": 0.428, "m": 634}, "02001": {"t": 0.63, "m": 180}, "49174": {"t": 0.55}}}
        prog = (f"const {{ ibiHTML, FACT_FILES }} = await import({json.dumps(facts)});\n"
                f"const d = {json.dumps(d)};\n"
                "console.log(JSON.stringify({ ok: ibiHTML(d, '28079'), dec: ibiHTML(d, '02001'), foral: ibiHTML(d, '48020'), navarra: ibiHTML(d, '31001'), "
                "missing: ibiHTML(d, '99999'), nomean: ibiHTML(d, '49174'), files: FACT_FILES.ibi }));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["ok"], '<p class="cap m-extra m-ibi">🏠 IBI urbano 2025: tipo <b>0,428 %</b>, recibo medio <b>634 €</b> (media sin País Vasco ni Navarra: 346 €)</p>')
        self.assertIn("tipo <b>0,63 %</b>, recibo medio <b>180 €</b>", out["dec"])
        self.assertEqual(out["foral"], '<p class="cap m-extra m-ibi">🏠 IBI urbano: lo gestiona la hacienda foral (sin dato del Catastro)</p>')
        self.assertEqual(out["navarra"], out["foral"])
        self.assertEqual(out["missing"], "")
        self.assertEqual(out["nomean"], '<p class="cap m-extra m-ibi">🏠 IBI urbano 2025: tipo <b>0,55 %</b> (sin recibos urbanos ese año)</p>')  # the rate still shows, so the source line is never alone
        self.assertEqual(out["files"], "ibi")

    def test_wiring(self):
        js = (ROOT / "web" / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"h\(F\.conprel, cpHTML\) \+ h\(F\.ibi, ibiHTML\)")
        self.assertIn("IBI: Dirección General del Catastro, ejercicio", js)
        self.assertIn("facts.js?v=14", js)
        self.assertIn("facts.js?v=14", (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
