"""The line "Aguas residuales" of the municipality page (web/home/facts.js edarHTML, variant A chosen on 22-12-2026) and its data file
(pipeline/build/depuradoras_municipios.py): which municipality each treatment plant serves."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline.build import depuradoras_municipios as B

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
STRICT = "más riguroso (elimina nitrógeno o fósforo)"


def plant(code, name="X", treatment="secundario", bad=False):
    return [code, name, -3.0, 40.0, 10, 20, "< 2.000 h.e.", treatment, bad]


class Owner(unittest.TestCase):
    def test_the_code_carries_the_municipality_with_one_or_two_digits_of_basin(self):
        self.assertEqual([B.owner(c) for c in ("ES10030020001010E", "ES3330690411010E", "ES9430380002020E", "ES10120270001010E1")], ["03002", "33069", "43038", "12027"])

    def test_wrong_codes_go_to_the_municipality_of_their_name(self):
        self.assertEqual((B.owner("ES8191300004010E"), B.owner("ES12270130101010E")), ("19262", "27902"))  # Tamajón is not Guadalajara; Burela split from Cervo
        self.assertIsNone(B.owner("ES1290040001011E"))
        with self.assertRaises(ValueError):
            B.owner("ES12E")

    def test_build(self):
        items = [plant("ES10030020001010E"), plant("ES10030020002010E", "MAZAGON", "mas_riguroso", True), plant("ES3330690411010E", "Y", "primario", None), plant("ES1290040001011E")]
        none = [["ES1290380004010E", "SIN EDAR CARTAMA", 0, 0, None], ["ES7342250001010E", "SIN EDAR EN CALABAZANOS", 3527, 3527, None], ["ES10030020009010E", "SIN EDAR", 0, 0, None],
                ["ES1181320003010E", "SIN EDAR TIENA-OLIVARES", 0, 0, None], ["ES1410950002010E", "SIN EDAR PALMAR DE TROYA-GUADALEMA DE LOS QUINTERO", 0, 0, None],
                ["ES1210550002010E", "PALOS DE LA FRONTERA", 0, 10000, "primario"], ["ES12360410412010E", "POIO-SANXENXO", 0, 0, None]]  # an idle plant, and a town served by its neighbour's: no line
        doc = B.build_doc({"year": 2023, "items": items, "no_plant": [r for r in none if r[1] != "SIN EDAR"]}, {"03002", "33069", "29038", "34225", "18132", "41904", "41095"})
        self.assertEqual({c: r for c, r in doc["municipios"].items() if "s" in r}, {"29038": {"s": 1}, "34225": {"s": ["Calabazanos"]}, "18132": {"s": ["Tiena", "Olivares"]}, "41904": {"s": 1}, "41095": {"s": ["Guadalema de los Quintero"]}})
        self.assertEqual(list(doc["municipios"]), sorted(doc["municipios"]))
        doc = B.build_doc({"year": 2023, "items": items, "no_plant": []}, {"03002", "33069"})
        self.assertEqual(doc["municipios"], {"03002": {"t": [0, 1, 1], "b": 1, "w": ["Mazagón"]}, "33069": {"t": [1, 0, 0], "x": 1}})
        # a village without a plant in a town that has one, a row about two towns, and a blank row that does not declare it
        doc = B.build_doc({"year": 2023, "items": [plant("ES1110060002010E"), plant("ES1410950006020E")], "no_plant": [["ES1110060009010E", "SIN EDAR JEDULA", 0, 0, None], none[4],
                          ["ES1140570002010E", "SIN EDAR LA RAMBLA-MONTALBAN", 0, 0, None], ["ES4070500005010E", "PORTINATX", 3700, 7700, None]]}, {"11006", "41904", "41095", "14057", "14040"})
        self.assertEqual(doc["municipios"], {"11006": {"t": [0, 1, 0], "v": ["Jédula"]}, "14040": {"s": 1}, "14057": {"s": 1}, "41095": {"t": [0, 1, 0], "v": ["Guadalema de los Quintero"]}, "41904": {"s": 1}})
        with self.assertRaises(ValueError):  # without a name for the village the page would contradict itself
            B.build_doc({"year": 2023, "items": [plant("ES10030020001010E")], "no_plant": [none[2]]}, {"03002"})
        with self.assertRaises(ValueError):
            B.build_doc({"year": 2023, "items": items, "no_plant": []}, {"03002"})
        with self.assertRaises(ValueError):
            B.build_doc({"year": 2023, "items": [], "no_plant": none}, {"03002"})


class CommittedFile(unittest.TestCase):
    def test_the_other_towns_of_a_row_are_the_ones_it_names(self):
        import unicodedata
        plain = lambda s: "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))
        names = {r[0]: r[1] for r in json.loads((WEB / "data" / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]}
        want = {"14040": "montalban", "18076": "fonelas", "18143": "niguelas", "21017": "calanas", "23057": "lupion", "23064": "noalejo", "23071": "puente de genave", "29074": "montejaque", "41037": "los corrales",
                "41099": "villanueva del rio", "45026": "cabanas de yepes", "45078": "huerta de valdecarabanos", "14038": "lucena", "41095": "utrera"}  # as the questionnaire writes them
        codes = [x if isinstance(x, str) else x[0] for v in B.ALSO.values() for x in v]
        self.assertEqual(sorted(codes), sorted(want))
        for c in codes:
            self.assertIn(want[c], plain(names[c]))

    def test_check_and_known_towns(self):
        self.assertEqual([m for s, m in B.check(WEB / "data") if s != "PASS"], [])
        doc = json.loads((WEB / "data" / "depuradoras_municipios.json").read_text(encoding="utf-8"))
        m = doc["municipios"]
        self.assertEqual((m["41091"], m["02003"], m["02901"]), ({"t": [0, 0, 4]}, {"t": [0, 1, 0], "b": 1}, {"t": [0, 1, 0]}))  # Sevilla; Albacete without Pozo Cañada's
        self.assertNotIn("29004", m)  # Alfarnatejo: not Bajo Guadalhorce
        self.assertEqual({n for r in m.values() for n in r.get("w", [])}, set(B.NAMES.values()))  # no name left over
        self.assertEqual([m[c] for c in ("29038", "23060", "11902", "34225")], [{"s": 1}, {"s": 1}, {"s": 1}, {"s": ["Calabazanos"]}])  # Cártama, Martos, San José del Valle, Villamuriel de Cerrato
        self.assertEqual({c: r["v"] for c, r in m.items() if "v" in r}, {"02037": ["Isso"], "06153": ["Valdivia"], "11006": ["Jédula"], "14007": ["Albendín"], "14038": ["Navas del Selpillar"],
                                                                        "41049": ["el núcleo de Guillena"], "41095": ["Guadalema de los Quintero"]})
        self.assertEqual([c for c in ("21055", "36041", "41041", "25033", "43907") if c in m], [])  # they declare a treatment too, or the town is served by a neighbour
        self.assertEqual(set(B.OWNER) - {"ES11100760001010E", "ES1110210003020E", "ES1119000001010E", "ES1410950002010E"} - {i[0] for i in json.loads((WEB / "data" / "depuradoras.json").read_text(encoding="utf-8"))["items"]}, set())


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Line(unittest.TestCase):
    def test_sentences(self):
        d = {"year": 2023, "municipios": {
            "1": {"t": [0, 1, 0]}, "2": {"t": [0, 1, 0], "b": 1}, "3": {"t": [0, 0, 2]}, "4": {"t": [0, 0, 9]}, "5": {"t": [0, 2, 5], "b": 1, "w": ["Mazagón"]},
            "6": {"t": [1, 1, 1], "b": 1, "w": ["<b>"], "x": 1}, "7": {"t": [1, 0, 0], "x": 1}, "8": {"t": [0, 2, 0], "b": 2, "w": ["A", "B"]}, "9": {"t": [0, 3, 0], "x": 1}, "a": {"s": 1}, "b": {"s": ["Tiena", "<i>"]},
            "c": {"t": [0, 1, 2], "n": ["Besòs", "El Prat de Llobregat", "Vallvidrera"]}, "d": {"t": [0, 0, 1], "n": ["Centelles"], "p": 1}, "e": {"t": [0, 2, 0], "n": ["Abrera", "Igualada"], "p": 1}, "f": {"t": [0, 1, 0], "n": ["<b>"]}, "g": {"t": [0, 1, 0], "v": ["Jédula"]}, "h": {"t": [0, 1, 0], "v": ["A", "<i>"]}}}
        prog = (f"const {{ edarHTML, FACT_FILES }} = await import({json.dumps((WEB / 'home' / 'facts.js').as_uri())});\nconst d = {json.dumps(d)};\n"
                "console.log(JSON.stringify({ out: Object.keys(d.municipios).map((c) => edarHTML(d, c)), none: edarHTML(d, '08019'), files: FACT_FILES.edar }));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            got = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        head, end = '<p class="cap m-extra m-edar">🚰 Aguas residuales 2023: <b>', "</p>"
        self.assertEqual(got["out"][11:], [head + t + end for t in (
            f"3 depuradoras</b> (Besòs, El Prat de Llobregat y Vallvidrera), 2 con tratamiento {STRICT} y 1 con tratamiento secundario; rendimiento declarado <b>correcto</b> en todas",
            f"1 depuradora</b> (Centelles) para una parte del municipio, con tratamiento {STRICT}; rendimiento declarado <b>correcto</b>",
            "2 depuradoras</b> (Abrera e Igualada) para una parte del municipio, las dos con tratamiento secundario; rendimiento declarado <b>correcto</b> en las dos",
            "1 depuradora</b> (&lt;b&gt;) con tratamiento secundario; rendimiento declarado <b>correcto</b>",
            "1 depuradora</b> con tratamiento secundario; rendimiento declarado <b>correcto</b>. En Jédula declaró <b>no tener</b>; desde entonces puede haber entrado una en servicio",
            "1 depuradora</b> con tratamiento secundario; rendimiento declarado <b>correcto</b>. En A y &lt;i&gt; declaró <b>no tener</b>; desde entonces puede haber entrado una en servicio")])
        self.assertEqual(got["out"][9:11], [f'<p class="cap m-extra m-edar">🚰 Aguas residuales: declaró en 2023 <b>no tener depuradora</b>{w}; desde entonces puede haber entrado una en servicio</p>' for w in ("", " en Tiena y &lt;i&gt;")])
        self.assertEqual(got["out"][:9], [head + t + end for t in (
            "1 depuradora</b> con tratamiento secundario; rendimiento declarado <b>correcto</b>",
            "1 depuradora</b> con tratamiento secundario; rendimiento declarado <b>insuficiente</b>",
            f"2 depuradoras</b>, las dos con tratamiento {STRICT}; rendimiento declarado <b>correcto</b> en las dos",
            f"9 depuradoras</b>, todas con tratamiento {STRICT}; rendimiento declarado <b>correcto</b> en todas",
            f"7 depuradoras</b>, 5 con tratamiento {STRICT} y 2 con tratamiento secundario; rendimiento declarado <b>insuficiente en 1</b> (Mazagón)",
            f"3 depuradoras</b>, 1 con tratamiento {STRICT}, 1 con tratamiento secundario y 1 con tratamiento primario; rendimiento declarado <b>insuficiente en 1</b> (&lt;b&gt;); 1 sin dato",
            "1 depuradora</b> con tratamiento primario; rendimiento sin dato",
            "2 depuradoras</b>, las dos con tratamiento secundario; rendimiento declarado <b>insuficiente</b> en las dos",
            "3 depuradoras</b>, todas con tratamiento secundario; rendimiento declarado <b>correcto</b> en 2; 1 sin dato")])
        self.assertEqual((got["none"], got["files"]), ("", "depuradoras_municipios"))

    def test_wiring(self):
        js = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
        self.assertIn("h(F.alq, alqHTML) + h(F.edar, edarHTML) + h(F.prtr, prtrHTML)", js)
        self.assertIn("F.edar.municipios[code] ? att('edar') + (F.edar.municipios[code].n ? ' ' + F.edar.meta.aca : '') : ''", js)
        self.assertIn('<link rel="modulepreload" href="home/facts.js?v=13">', (WEB / "municipio.html").read_text(encoding="utf-8"))
        self.assertIn("../home/facts.js?v=13'", js)


if __name__ == "__main__":
    unittest.main()
