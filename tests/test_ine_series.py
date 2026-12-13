"""ine_series: INE series parsing (renta, edad, hogar, poblacion por año y municipio), on synthetic data only."""

import unittest

from pipeline.sources import ine_series

INCOME = [
    "Municipios;Distritos;Secciones;Indicadores de renta media;Periodo;Total",
    "01001 Alegría;;;Renta neta media por persona;2024;17.698",
    "01001 Alegría;;;Renta neta media por persona;2023;16.429",
    "01001 Alegría;01001 distrito 01;;Renta neta media por persona;2024;99.999",
    "01001 Alegría;01001 distrito 01;0100101001;Renta neta media por persona;2024;88.888",
    "01002 Otra;;;Renta neta media por persona;2024;.",
    "Total Nacional;;;Renta neta media por persona;2024;15.000",
]
DEMO = [
    "Municipios;Distritos;Secciones;Indicadores demográficos;Periodo;Total",
    "01001 Alegría;;;Edad media de la población;2024;41",
    "01001 Alegría;;;Edad media de la población;2023;40,8",
    "01001 Alegría;;;Población;2024;2.000",
    "01001 Alegría;;;Población;2023;1.900",
    "01001 Alegría;;;Tamaño medio del hogar;2024;2,5",
]
POP = [
    "Total Nacional;Municipios;Sexo;Periodo;Total",
    "Total Nacional;;Total;2026;49.618.622",
    "Total Nacional;01001 Alegría;Total;2026;3.000",
    "Total Nacional;01001 Alegría;Hombres;2026;1.500",
    "Total Nacional;01001 Alegría;Total;2025;2.900",
]


class SeriesSource(unittest.TestCase):
    def setUp(self):
        self.data = ine_series.build_series(INCOME, DEMO, POP)
        self.m = self.data["municipalities"]

    def test_only_municipal_rows_and_spanish_numbers(self):
        self.assertEqual(self.m["01001"]["income"], {"2024": 17698, "2023": 16429})
        self.assertEqual(self.m["01001"]["age"]["2023"], 40.8)
        self.assertEqual(self.m["01001"]["adrh_pop"], {"2024": 2000, "2023": 1900})
        self.assertEqual(self.m["01001"]["pop"], {"2026": 3000, "2025": 2900})
        self.assertEqual(set(self.m), {"01001"})

    def test_secrecy_mark_is_missing_not_zero(self):
        self.assertNotIn("01002", self.m)

    def test_years_ascending(self):
        self.assertEqual(self.data["years"]["income"], ["2023", "2024"])
        self.assertEqual(self.data["years"]["pop"], ["2025", "2026"])


if __name__ == "__main__":
    unittest.main()
