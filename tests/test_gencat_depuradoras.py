"""Municipalities served by each Catalan treatment plant: reading the sheets of the Agència Catalana de l'Aigua and matching them to the questionnaire (pipeline/sources/gencat_depuradoras.py,
pipeline/build/depuradoras_municipios.py)."""
import json
import unittest
from pathlib import Path

from pipeline.build import depuradoras_municipios as B
from pipeline.sources import gencat_depuradoras as src

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
# the real sheet of Besòs (6-11-2026), cut to the lines around the field: the label is centred against its cell of three lines
SHEET = """
                                                          Fitxa de sistema de sanejament en alta
                                                                    Data de generació: 06/11/26
Empresa explotadora                  UNA EMPRESA

Municipi EDAR                        BARCELONA

                                     BADALONA / BARCELONA (Barcelona; Tibidabo; Zona Ind. Besòs; Zona Ind. Poble Nou;
Municipis assistits                  Zona Ind. Santander) / MONTCADA I REIXAC (Can Sant Joan; Santelvira; Pol. ind. Can
                                     Cuiàs) / MONTGAT / SANT ADRIÀ DE BESÒS / SANTA COLOMA DE GRAMENET / TIANA

Any de posada en marxa               1979
"""


def plant(code, name="X", load=10, treatment="secundario", bad=False):
    return [code, name, 2.0, 41.5, load, 20, "< 2.000 h.e.", treatment, bad]


class Sheet(unittest.TestCase):
    def test_reads_the_field_around_its_label(self):
        date, served = src.parse_sheet(SHEET)
        self.assertEqual((date, len(served), served[0], served[2]), ("2026-11-06", 7, ["BADALONA", None], ["MONTCADA I REIXAC", "Can Sant Joan; Santelvira; Pol. ind. Can Cuiàs"]))
        with self.assertRaises(ValueError):
            src.parse_sheet(SHEET.replace("Municipis assistits", ""))

    def test_split(self):
        self.assertEqual(src.split_served("AVINYONET (Cabòries, les (Avinyó Nou); A/B) / PAPIOL, EL"), [["AVINYONET", "Cabòries, les (Avinyó Nou); A/B"], ["PAPIOL, EL", None]])
        with self.assertRaises(ValueError):
            src.split_served("AVINYONET (Cabòries / PAPIOL")

    def test_latest_year_and_codes_of_the_directive(self):
        rows = [{"any": a, "codi_aglomeracio": c, "codi_sistema": s} for a, c, s in (("2025", "ES1", "A"), ("2026", "ES2", "C"), ("2026", "RL3", "B"), ("2026", "ES4", "A"), ("2026", None, "D"))]
        self.assertEqual([r["codi_sistema"] for r in src.latest(rows)], ["A", "C"])


class Match(unittest.TestCase):
    NAMES = {"08019": "Barcelona", "08169": "El Prat de Llobregat", "08101": "L'Hospitalet de Llobregat", "08026": "El Brull", "08020": "Begues", "33069": "Somiedo"}

    def test_names(self):
        self.assertEqual([B.system_name(n) for n in ("PRAT DE LLOBREGAT, EL", "HOSPITALET DE L'INFANT, L'", "GAVÀ/VILADECANS", "SITGES-SANT PERE DE RIBES", "BAGÀ/GUARDIOLA B.")],
                         ["El Prat de Llobregat", "L'Hospitalet de l'Infant", "Gavà/Viladecans", "Sitges-Sant Pere de Ribes", "Bagà/Guardiola de Berguedà"])

    def test_the_sheets_win_over_the_code(self):
        aca = {"date": "2026-11-06", "items": [
            ["ES09081940001010", "BESÒS", [["BARCELONA", "Barcelona; Tibidabo"]]],
            ["ES09081690001010", "PRAT DE LLOBREGAT, EL", [["BARCELONA", "Barcelona; Zona Franca"], ["PRAT DE LLOBREGAT, EL", None], ["HOSPITALET DE LLOBREGAT, L'", None], ["FRANÇA", None]]],
            ["ES09080260001010", "CENTELLES", [["BRULL, EL", "Sant Jaume de Viladrover; Pol. ind. del Brull"]]]]}
        items = [plant("ES9081940001010E", load=5), plant("ES9081690001010E", "EL PRAT", 90, "mas_riguroso", True), plant("ES9080260001010E"), plant("ES9080200001010E"), plant("ES3330690411010E")]
        doc = B.build_doc({"year": 2023, "items": items, "no_plant": [["ES9081010001010E", "SIN EDAR", 0, 0, None]]}, self.NAMES, aca)
        self.assertEqual(doc["municipios"], {
            "08019": {"t": [0, 1, 1], "b": 1, "w": ["El Prat de Llobregat"], "n": ["El Prat de Llobregat", "Besòs"]},  # the bigger one first
            "08020": {"t": [0, 1, 0]},  # no sheet: by its code
            "08026": {"t": [0, 1, 0]},  # its own code: as before
            "08101": {"t": [0, 0, 1], "b": 1, "n": ["El Prat de Llobregat"]},  # a neighbour's plant wins over "no plant"
            "08169": {"t": [0, 0, 1], "b": 1}, "33069": {"t": [0, 1, 0]}})
        self.assertEqual((doc["meta"]["plants"], doc["meta"]["bad"]), (5, 1))
        self.assertIn("la última del 06-11-2026", doc["meta"]["aca"])

    def test_only_a_part(self):
        items = [plant("ES9080200001010E")]
        for settlements, p in (("Sant Jaume de Viladrover", 1), ("parcial", 1), ("Pol. ind. del Brull", 1), ("Brull, el", None), (None, None)):
            doc = B.build_doc({"year": 2023, "items": items, "no_plant": []}, self.NAMES, {"date": "2026-11-06", "items": [["ES09080200001010", "BEGUES", [["BRULL, EL", settlements]]]]})
            self.assertEqual(doc["municipios"], {"08026": {"t": [0, 1, 0], "n": ["Begues"], **({"p": 1} if p else {})}}, settlements)

    def test_the_main_settlement_may_have_another_name(self):
        for code, name, settlements, want in (("17137", "Porqueres", "Mata; Silet", True), ("17137", "Porqueres", "Matamala; Silet", False), ("08117", "Les Masies de Voltregà", "Can Bondia (Capital); Despujol", True),
                                              ("08086", "Les Franqueses del Vallès", "Polígon Industrial Ramassà", False), ("08013", "Avinyonet del Penedès", "Cabòries, les (Avinyó Nou); Gunyoles, les", True)):
            self.assertEqual(B._covers_town(code, name, settlements), want, (name, settlements))

    def test_codes_with_a_digit_short(self):
        self.assertEqual([B.join_key(c) for c in ("ES9117142000601E", "ES09171420006010", "ES9081940001010E", "ES09081940001010")], ["9171420006010"] * 2 + ["9081940001010"] * 2)

    def test_an_unknown_municipality_stops(self):
        with self.assertRaises(ValueError):
            B.served_by([["ES09080200001010", "BEGUES", [["NOWHERE", None]]]], self.NAMES)


class Committed(unittest.TestCase):
    def test_barcelona(self):
        d = json.loads((DATA / "depuradoras_municipios.json").read_text(encoding="utf-8"))
        m = d["municipios"]
        self.assertEqual(m["08019"]["n"], ["Besòs", "El Prat de Llobregat", "Vallvidrera"])
        self.assertEqual(m["08101"]["n"], ["El Prat de Llobregat"])  # L'Hospitalet
        self.assertEqual(len(m["08205"]["n"]), 4)  # Sant Cugat: not only Vallvidrera
        self.assertEqual(m["17090"], {"t": [0, 1, 0], "n": ["Quart"], "p": 1})  # Llambilles
        plants = {i[0] for i in json.loads((DATA / "depuradoras.json").read_text(encoding="utf-8"))["items"]}
        self.assertEqual(set(B.SHEET_CODE) - plants, set())
        self.assertNotIn("08139", m)  # Mura: the plant with its code is that of El Pont de Vilomara
        self.assertNotIn("—", json.dumps(d, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
