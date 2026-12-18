"""DGT vehicle fleet by municipality (pipeline/sources/dgt_parque.py): header check, cell parsing (empty -> None, never 0),
the province rows without a municipality kept apart, and the checks. The rows are verbatim from DatosMunicipalesGeneral_2025.xlsx
(read with _xlsx_rows on 18-12-2026), cut to the columns the source reads plus a few it must ignore."""

import unittest

from pipeline.sources import dgt_parque as D

HEAD = {"A": "Código INE", "B": "Municipio", "C": "Provincia", "D": "Comunidad Autónoma", "E": "Población Total", "F": "Población Hombres",
        "G": "Población Mujeres", "H": "Conductores Hombres", "M": "Parque Turismos", "P": "Parque Total",
        "AQ": "Antigüedad Media de Turismos", "AT": "Gasolina", "AV": "Electrificado", "AZ": "Distintivo B", "BA": "Distintivo C",
        "BB": "Distintivo ECO", "BC": "Distintivo 0", "BD": "Sin Distintivo", "BE": "Total Campañas"}
UNSPEC = {"A": "01000", "B": "Araba/Álava (Municipio Sin Especificar)", "C": "Araba/Álava", "D": "País Vasco", "M": "9", "P": "12",
          "AQ": "12.391666666666667", "AT": "2", "AV": "0", "AZ": "4", "BA": "3", "BB": "0", "BC": "0", "BD": "4"}
ALEGRIA = {"A": "01001", "B": "Alegría-Dulantzi", "C": "Araba/Álava", "D": "País Vasco", "E": "2961", "F": "1523", "G": "1438",
           "H": "1114", "M": "1737", "P": "2410", "AQ": "12.788972868217055", "AT": "954", "AV": "29", "AZ": "716", "BA": "816",
           "BB": "137", "BC": "52", "BD": "656"}
USANSOLO = {"A": "48916", "B": "Usansolo", "C": "Bizkaia", "D": "País Vasco", "E": "4563", "F": "2240", "G": "2323"}
MELILLA = {"A": "52001", "B": "Melilla", "C": "Melilla", "D": "Melilla", "E": "87067", "F": "43770", "G": "43297", "H": "26659",
           "M": "47643", "P": "73465", "AQ": "13.18592992992993", "AT": "40103", "AV": "340", "AZ": "16701", "BA": "24539",
           "BB": "2957", "BC": "520", "BD": "28145", "BE": "10"}


class Parse(unittest.TestCase):
    def test_empty_is_none_and_zero_stays_zero(self):
        self.assertIsNone(D.parse_value("", "int"))
        self.assertIsNone(D.parse_value(None, "float"))
        self.assertEqual(D.parse_value("0", "int"), 0)
        self.assertEqual(D.parse_value("12.788972868217055", "float"), 12.79)
        with self.assertRaises(ValueError):
            D.parse_value("1.737", "int")  # a thousands separator would be a format change
        with self.assertRaises(ValueError):
            D.parse_value("n.d.", "float")

    def test_rows(self):
        d = D.parse_rows([HEAD, UNSPEC, ALEGRIA, USANSOLO, MELILLA])
        m = d["municipalities"]
        self.assertEqual(sorted(m), ["01001", "48916", "52001"])
        self.assertEqual(m["01001"], {"name": "Alegría-Dulantzi", "pop": 2961, "cars": 1737, "vehicles": 2410, "cars_age": 12.79,
                                      "electrified": 29, "label_b": 716, "label_c": 816, "label_eco": 137, "label_0": 52, "no_label": 656})
        self.assertEqual(m["48916"]["pop"], 4563)
        self.assertTrue(all(v is None for k, v in m["48916"].items() if k not in ("name", "pop")), "a new municipality: no figure, not 0")
        self.assertEqual(d["unspecified"], {"vehicles": 12, "cars": 9})
        self.assertNotIn("Población Hombres", str(m))  # sex and driver columns are not kept
        self.assertEqual(set(m["52001"]), {"name", "pop", "cars", "vehicles", "cars_age", "electrified", "label_b", "label_c",
                                           "label_eco", "label_0", "no_label"})

    def test_nation_is_sum_over_sum(self):
        m = D.parse_rows([HEAD, ALEGRIA, USANSOLO, MELILLA])["municipalities"]
        n = D.nation(m)
        self.assertEqual(n["cars"], 1737 + 47643)
        self.assertEqual(n["pop"], 2961 + 4563 + 87067)
        self.assertEqual(n["cars_per_1000"], round((1737 + 47643) / (2961 + 4563 + 87067) * 1000, 1))

    def test_header_must_match(self):
        bad = dict(HEAD, M="Turismos")
        with self.assertRaises(ValueError):
            D.parse_rows([bad, ALEGRIA])
        with self.assertRaises(ValueError):
            D.parse_rows([HEAD, dict(ALEGRIA, A="1001")])
        with self.assertRaises(ValueError):
            D.parse_rows([HEAD, ALEGRIA, ALEGRIA])


class Credit(unittest.TestCase):
    def test_attribution_carries_the_file_date(self):
        self.assertEqual(D.attribution(2025, "2026-10-09"), "Origen de los datos: Dirección General de Tráfico (DGT), "
                         "Datos municipales - información general 2025 (fichero actualizado el 09-10-2026).")
        self.assertTrue(D.attribution(2025, None).endswith("información general 2025."))
        self.assertIn("datos.gob.es/es/aviso-legal", D.DgtParque.info.license)
        self.assertIn("no sugerir que la DGT participa", D.DgtParque.info.license)


class Verify(unittest.TestCase):
    def town(self, **kw):
        t = D.parse_rows([HEAD, ALEGRIA])["municipalities"]["01001"]
        t.update(kw)
        return t

    def many(self, t):
        return {"municipalities": {f"{i:05d}": dict(t) for i in range(1001, 1001 + D.MIN_MUNICIPALITIES)}}

    def test_a_full_file_passes(self):
        D.verify(self.many(self.town(cars=1050, pop=2000)))

    def test_rental_fleets_are_allowed(self):
        # 2025: La Hiruela, 88 people and 12,761 cars; Escorca, cars 1.6 years old on average: the file, not an error
        d = self.many(self.town(cars=1050, pop=2000))
        d["municipalities"]["28069"] = self.town(pop=88, cars=12761, vehicles=15565, cars_age=1.56)
        D.verify(d)

    def test_checks(self):
        with self.assertRaises(ValueError):
            D.verify({"municipalities": {"01001": self.town()}})  # too few municipalities
        with self.assertRaises(ValueError):
            D.verify(self.many(self.town(cars_age=0.2)))
        with self.assertRaises(ValueError):
            D.verify(self.many(self.town(cars=3000, vehicles=2410)))
        with self.assertRaises(ValueError):
            D.verify(self.many(self.town(no_label=2000)))  # labels far above the fleet
        with self.assertRaises(ValueError):
            D.verify(self.many(self.town(cars=50, pop=2000)))  # 25 cars per 1,000 people in Spain


if __name__ == "__main__":
    unittest.main()
