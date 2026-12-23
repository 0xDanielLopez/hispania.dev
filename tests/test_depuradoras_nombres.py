"""How the names of the treatment plants are written in the map (pipeline/build/depuradoras_nombres.py): the questionnaire has them in capitals and without accents."""
import json
import unittest
from pathlib import Path

from pipeline.build import depuradoras_municipios as M
from pipeline.build import depuradoras_nombres as N

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
NAMES = {"45078": "Huerta de Valdecarábanos", "31201": "Pamplona / Iruña", "08279": "Terrassa", "41060": "Marinaleda", "07042": "Pollença", "28115": "Pozuelo de Alarcón", "15012": "Camariñas", "41081": "El Pedroso", "38023": "San Cristóbal de La Laguna",
         "19001": "Marías"}


class Rule(unittest.TestCase):
    def test_accents_of_the_municipalities_and_separators(self):
        words = N.words_of({**NAMES, "50001": "María de Huerva", "08001": "Santa Maria de Palautordera", "08002": "Maria"})
        by = lambda name, pv="50": N.by_rule(name, pv, words)
        self.assertEqual([by("SANTA MARIA - ALARCON"), by("SANTA MARIA", "08"), by("BOQUIÑENI.LUCENI"), by("ALBA,ALPARTIR"), by("AGUDO_LAS CAÑADILLAS"), by("PROVENCIO (EL)"), by("ESCALA (L')")],
                         ["Santa María-Alarcón", "Santa Maria", "Boquiñeni-Luceni", "Alba-Alpartir", "Agudo-Las Cañadillas", "El Provencio", "L'Escala"])
        self.assertEqual([by("EDAR DE PANES"), by("EDAR  LUARCA"), by("ETAR de Sueño Azul"), by("EDARi del Polígono Industrial"), by("BARRANCO SECO II"), by("ARDAÑA (CARBALLO)"), by("CASAR DE LA VEGA")],
                         ["Panes", "Luarca", "Sueño Azul", "Polígono Industrial", "Barranco Seco II", "Ardaña (Carballo)", "Casar de la Vega"])

    def test_the_order(self):
        words = N.words_of(NAMES)
        name = lambda code, text, systems={}: N.plant_name(code, text, NAMES, words, systems)
        self.assertEqual(name("ES15312010001010E", "IRUÑA"), "Iruña")  # one of the two names of its municipality
        self.assertEqual(name("ES1410810001010E", "PEDROSO (EL)"), "El Pedroso")
        self.assertEqual(name("ES9082790001010E", "TERRASSA - X", {"ES9082790001010E": "Terrassa - Les Fonts"}), "Terrassa-Les Fonts")
        self.assertEqual(name("ES1410810001010E", "VILLAPEREZ"), "Villapérez")  # REST_NAMES, by hand for the town page


class Committed(unittest.TestCase):
    def test_no_capitals_nor_marks_of_the_source(self):
        doc = json.loads((DATA / "depuradoras.json").read_text(encoding="utf-8"))
        names = {i[0]: i[1] for i in doc["items"]}
        self.assertEqual([n for n in names.values() if "_" in n or "," in n or "EDAR" in n or " - " in n or n[:1].islower() or n != " ".join(n.split())], [])
        self.assertEqual([names[c] for c in ("ES10030020001010E", "ES13281500001010E", "ES5350260048010E", "ES1230120001010E")], ["Agost", "Guatén", "Telde (Hoya del Pozo)", "Arroyo del Ojanco"])
        self.assertEqual({i[0]: i[1] for i in doc["meta"]["sin_posicion"]}["ES1290040001011E"], "Bajo Guadalhorce")
        own = {n for t in (N.WRITTEN, M.NAMES, M.SHARED_NAMES, M.REST_NAMES) for n in t.values()}
        self.assertEqual({n for n in N.WRITTEN.values()} - set(names.values()) - {i[1] for i in doc["meta"]["sin_posicion"]}, set())  # no name left over
        self.assertEqual(set(N.WRITTEN) & (set(M.NAMES) | set(M.SHARED_NAMES) | set(M.REST_NAMES)), set())
        self.assertNotIn("—", "".join(own))


if __name__ == "__main__":
    unittest.main()
