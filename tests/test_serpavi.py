"""SERPAVI rent reference prices (pipeline/sources/serpavi.py): header check, cell parsing (empty -> None, never 0), the one
count that is not a count, and the checks. Cell values are verbatim from the sheet Municipios of
2026-03_09_bd_SERPAVI_2011-2024 - DEFINITIVO WEB_v2.xlsx (read with _xlsx_rows on 19-12-2026), cut to the years used."""

import copy
import unittest

from pipeline.sources import serpavi as S


def letters(n):
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


# The real header: A-D ids, then the 20 fields of FIELDS for 2011 (columns E-X), 2012 (Y-AR) ... 2024 (JE-JX). Built here from
# that pattern; equal to the file's header cell by cell (checked 19-12-2026).
HEAD = {"A": "CPRO", "B": "NPRO", "C": "CUMUN", "D": "NMUN"}
COL = {}
for i, (y, f) in enumerate((y, f) for y in range(11, 25) for f in S.FIELDS):
    HEAD[letters(5 + i)] = f"{f}_{y}"
    COL[(2000 + y, S.FIELDS[f][0])] = letters(5 + i)


def row(ids, years):
    """ids = (CPRO, NPRO, CUMUN, NMUN); years = {year: {key: text}} -> {column letter: text}."""
    r = dict(zip("ABCD", ids))
    for y, cells in years.items():
        for k, v in cells.items():
            r[COL[(y, k)]] = v
    return r


MADRID_2024 = {"n_flat": "300447", "n_house": "3248", "m2_flat": "13.968253968253968", "m2_flat_p25": "11.029411764705882",
               "m2_flat_p75": "17.924528301886792", "m2_house": "11.7742277992278", "m2_house_p25": "8.8235294117647047",
               "m2_house_p75": "15.621639103581364", "rent_flat": "868.75", "rent_flat_p25": "700", "rent_flat_p75": "1166.1666666666667",
               "rent_house": "1272.8083333333334", "rent_house_p25": "750", "rent_house_p75": "2500", "area_flat": "66",
               "area_flat_p25": "52", "area_flat_p75": "84", "area_house": "156", "area_house_p25": "74.25", "area_house_p75": "261"}
MADRID = row(("28", "Madrid", "28079", "Madrid"), {2024: MADRID_2024})
ALEGRIA = row(("01", "Araba/Álava", "01001", "Alegría-Dulantzi"), {2024: {
    "n_flat": "95", "n_house": "21", "m2_flat": "6.75", "m2_flat_p25": "5.47", "m2_flat_p75": "8.370000000000001", "m2_house": "5.17",
    "m2_house_p25": "4.47", "m2_house_p75": "6.13", "rent_flat": "551.51", "rent_flat_p25": "464.27", "rent_flat_p75": "618",
    "rent_house": "707.39", "rent_house_p25": "626.71", "rent_house_p75": "814.14", "area_flat": "80.960000000000008",
    "area_flat_p25": "68.850000000000009", "area_flat_p75": "96.01", "area_house": "138.26", "area_house_p25": "114.19",
    "area_house_p75": "150.32"}})
# 2022 writes empty cells as empty text; its flat count is the file's one defect (0 in 2021 and 2023).
VALMADRID = row(("50", "Zaragoza", "50275", "Valmadrid"), {
    2021: {"n_flat": "0", "n_house": "0"},
    2022: {"n_flat": "103.38323643410851", "n_house": "1", **{k: "" for k, _ in S.FIELDS.values() if not k.startswith("n_")}},
    2023: {"n_flat": "0", "n_house": "1"}})

# Sheet Provincias: A-B ids, then the same 20 fields a year from column C (checked 20-12-2026). Sevilla 2024, verbatim.
PHEAD = {"A": "CPRO", "B": "LITPRO"}
PCOL = {}
for i, (y, f) in enumerate((y, f) for y in range(11, 25) for f in S.FIELDS):
    PHEAD[letters(3 + i)] = f"{f}_{y}"
    PCOL[(2000 + y, S.FIELDS[f][0])] = letters(3 + i)
SEVILLA_2024 = {"n_flat": "51837", "n_house": "10848", "m2_flat": "8.3620689655172402", "m2_flat_p25": "6.4102564102564097",
                "m2_flat_p75": "10.563380281690142", "m2_house": "4.6951630114566276", "rent_flat": "610.41089107960863",
                "rent_flat_p25": "489.72500000000002", "rent_flat_p75": "772.4755722070845"}


def prow(code, name, years):
    r = {"A": code, "B": name}
    for y, cells in years.items():
        for k, v in cells.items():
            r[PCOL[(y, k)]] = v
    return r


class Parse(unittest.TestCase):
    def test_values(self):
        self.assertIsNone(S.parse_value("", "eur"))
        self.assertIsNone(S.parse_value(None, "int"))
        self.assertIsNone(S.parse_value("  ", "m2"))
        self.assertEqual(S.parse_value("0", "int"), 0)
        self.assertEqual(S.parse_value("8.370000000000001", "eur"), 8.37)
        self.assertEqual(S.parse_value("80.960000000000008", "m2"), 81.0)
        for text, kind in (("1.737", "int"), ("n.d.", "eur"), ("-3", "eur"), ("12,5", "m2")):
            with self.assertRaises(ValueError, msg=text):
                S.parse_value(text, kind)

    def test_header(self):
        cols = S.columns(HEAD)
        self.assertEqual(len(cols), 14 * 20)
        self.assertEqual(cols["JG"], (2024, "m2_flat", "eur"))
        self.assertEqual(cols["E"], (2011, "n_flat", "int"))
        for bad in (dict(HEAD, C="CMUN"), dict(HEAD, JG="ALQM2mes_LV_M_VC_24"), dict(HEAD, JY="ALQM2_LV_M_VC_25"),
                    {k: v for k, v in HEAD.items() if k != "JX"}, dict(HEAD, JX="ALQM2_LV_M_VC_24")):
            with self.assertRaises(ValueError):
                S.columns(bad)

    def test_rows(self):
        bad = []
        m = S.parse_rows([HEAD, ALEGRIA, {}, MADRID, VALMADRID], bad)
        self.assertEqual(sorted(m), ["01001", "28079", "50275"])
        mad = m["28079"]
        self.assertEqual((mad["name"], mad["province"], list(mad["years"])), ("Madrid", "Madrid", [2024]))
        self.assertEqual(mad["years"][2024]["n_flat"], 300447)
        self.assertEqual(mad["years"][2024]["m2_flat"], 13.97)
        self.assertEqual(mad["years"][2024]["rent_flat_p75"], 1166.17)
        self.assertEqual(mad["years"][2024]["area_house_p25"], 74.2)
        self.assertEqual(len(mad["years"][2024]), 20)
        self.assertEqual(list(m["01001"]["years"]), [2024], "the Basque rows are empty before 2024: no year, not zeros")
        val = m["50275"]["years"]
        self.assertEqual(val[2021], {"n_flat": 0, "n_house": 0})
        self.assertEqual(val[2022], {"n_house": 1}, "empty text is None; the broken count is dropped")
        self.assertEqual(bad, [["50275", 2022, "n_flat", "103.38323643410851"]])

    def test_bad_ids_and_too_many_bad_counts(self):
        for r in (dict(MADRID, C="2879"), dict(MADRID, C="41091"), dict(MADRID, C="")):
            with self.assertRaises(ValueError):
                S.parse_rows([HEAD, r])
        with self.assertRaises(ValueError):
            S.parse_rows([HEAD, MADRID, MADRID])
        many = [row(("50", "Zaragoza", f"502{i:02d}", "x"), {2022: {"n_flat": "1.5"}}) for i in range(S.MAX_BAD_COUNTS + 1)]
        with self.assertRaises(ValueError):
            S.parse_rows([HEAD] + many)

    def test_provinces(self):
        p = S.parse_provinces([PHEAD, prow("41", "Sevilla", {2024: SEVILLA_2024}), {}, prow("01", "Araba/Álava", {})])
        self.assertEqual(p["41"]["name"], "Sevilla")
        self.assertEqual(p["41"]["years"][2024]["m2_flat"], 8.36)
        self.assertEqual(p["41"]["years"][2024]["rent_flat"], 610.41)
        self.assertNotIn("m2_house_p25", p["41"]["years"][2024])  # absent cell: left out, never 0
        self.assertEqual(p["01"]["years"], {})
        for rows in ([PHEAD, prow("53", "x", {})], [PHEAD, prow("4", "x", {})], [PHEAD, prow("41", "a", {}), prow("41", "b", {})],
                     [HEAD, prow("41", "Sevilla", {})]):
            with self.assertRaises(ValueError):
                S.parse_provinces(rows)


class Verify(unittest.TestCase):
    def towns(self):
        base = S.parse_rows([HEAD, MADRID])["28079"]
        return {f"{i:05d}": copy.deepcopy(base) for i in range(S.MIN_MUNICIPALITIES)}

    def test_good(self):
        S.verify(self.towns())

    def test_checks(self):
        cases = []
        t = self.towns(); t["00001"]["years"][2024]["n_flat"] = 9; cases.append(("price from 9 dwellings", t))
        t = self.towns(); del t["00002"]["years"][2024]["n_house"]; cases.append(("price without a count", t))
        t = self.towns(); t["00003"]["years"][2024]["m2_flat"] = 41.0; cases.append(("rent per m2 out of range", t))
        t = self.towns(); t["00004"]["years"][2024]["rent_flat"] = 1200.0; cases.append(("median above p75", t))
        t = self.towns(); t["00005"]["years"][2024]["area_house"] = 70.0; cases.append(("median below p25", t))
        t = self.towns(); t.pop("00006"); cases.append(("too few municipalities", t))
        t = self.towns()
        for i, x in enumerate(t.values()):
            if i >= S.MIN_PRICED_LAST_YEAR - 1:
                x["years"] = {}
        cases.append(("too few priced in the last year", t))
        for what, t in cases:
            with self.assertRaises(ValueError, msg=what):
                S.verify(t)

    def provinces(self):
        base = S.parse_provinces([PHEAD, prow("41", "Sevilla", {2024: SEVILLA_2024})])["41"]
        return {f"{i:02d}": copy.deepcopy(base) for i in range(1, S.PROVINCES + 1)}

    def test_provinces(self):
        S.verify(self.towns(), self.provinces())
        cases = []
        p = self.provinces(); p.pop("52"); cases.append(("51 provinces", p))
        p = self.provinces(); del p["07"]["years"][2024]["m2_flat"]; cases.append(("a province without a flat rent in 2024", p))
        p = self.provinces(); p["08"]["years"][2024]["rent_flat"] = 480.0; cases.append(("province median below p25", p))
        p = self.provinces(); p["09"]["years"][2024]["m2_flat"] = 0.2; cases.append(("province rent per m2 out of range", p))
        for what, p in cases:
            with self.assertRaises(ValueError, msg=what):
                S.verify(self.towns(), p)

    def test_known_defect_navarra_2022_rent_of_the_flat(self):
        # Pamplona as parsed from the file (rounded): 2022 median below its p25; 2023 coherent
        pam = S.parse_rows([HEAD, row(("31", "Navarra", "31201", "Pamplona/Iruña"), {
            2022: {"n_flat": "11126", "m2_flat": "7.1", "m2_flat_p25": "5.67", "m2_flat_p75": "8.52", "rent_flat": "491.03",
                   "rent_flat_p25": "600", "rent_flat_p75": "715"},
            2023: {"n_flat": "11691", "rent_flat": "650", "rent_flat_p25": "505.56", "rent_flat_p75": "752.76"}})])
        t = self.towns()
        t.update(copy.deepcopy(pam))
        with self.assertRaises(ValueError):
            S.verify(t)
        self.assertEqual(S.drop_known_defects(t), [["31201", 2022, "rent", "flat"]])
        S.verify(t)
        y = t["31201"]["years"]
        self.assertEqual(y[2022], {"n_flat": 11126, "m2_flat": 7.1, "m2_flat_p25": 5.67, "m2_flat_p75": 8.52}, "only the rent of the flat goes")
        self.assertEqual(y[2023]["rent_flat"], 650.0)
        # the same defect outside Navarra is not excused
        t = self.towns()
        t["28079"] = copy.deepcopy(pam["31201"])
        self.assertEqual(S.drop_known_defects(t), [])
        with self.assertRaises(ValueError):
            S.verify(t)

    def test_attribution_carries_the_file_date(self):
        self.assertTrue(S.attribution("2026-07-08").endswith("(fichero actualizado el 08-07-2026)."))
        self.assertTrue(S.attribution(None).endswith("2011-2024."))


if __name__ == "__main__":
    unittest.main()
