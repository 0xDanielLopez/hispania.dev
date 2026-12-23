"""The regional sources of the plants that serve several municipalities: the order of Andalucía (pipeline/sources/boja_aglomeraciones.py), the map of the Basque Country (ura_aglomeraciones.py) and
the data bank of the Comunitat Valenciana (argos_depuradoras.py). And the inventories of the river basin authorities for the rest of Spain (pigss_aglomeraciones.py) and the
register of Galicia (augas_galicia.py)."""
import unittest
from urllib.parse import parse_qs, urlsplit

from pipeline.sources import argos_depuradoras as V
from pipeline.sources import boja_aglomeraciones as J
from pipeline.sources import augas_galicia as G
from pipeline.sources import pigss_aglomeraciones as P
from pipeline.sources import ura_aglomeraciones as U


def tsv(words):
    """What `pdftotext -tsv` prints: one line per word, (page, left, top, text)."""
    head = "level\tpage_num\tpar_num\tblock_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    return "\n".join([head, "1\t1\t0\t0\t0\t0\t0\t0\t595\t842\t-1\t###PAGE###", *(f"5\t{p}\t0\t0\t0\t0\t{x}\t{y}\t10\t8\t100\t{w}" for p, x, y, w in words)])


class Boja(unittest.TestCase):
    ROW = [(8, 84, 100, "ES1410910002012"), (8, 170, 100, "SEVILLA"), (8, 200, 100, "I"), (8, 246, 100, "41038000101"), (8, 320, 100, "DOS"), (8, 340, 100, "HERMANAS"), (8, 400, 100, "DOS"), (8, 490, 100, "SEVILLA")]

    def test_rows_of_several_lines_and_a_code_without_its_zero(self):
        rows = J.parse(tsv(self.ROW + [(8, 84, 120, "ES1040110001010"), (8, 170, 120, "MEDIO"), (8, 170, 129, "ANDARAX"), (8, 246, 120, "4005000101"), (8, 320, 120, "ALBOLODUY"), (8, 320, 129, '"NUEVO"'), (8, 400, 120, "ALBOLODUY")]))
        self.assertEqual(rows, [["ES1410910002012", "SEVILLA I", "41038000101", "DOS HERMANAS"], ["ES1040110001010", "MEDIO ANDARAX", "04005000101", 'ALBOLODUY "NUEVO"']])

    def test_a_row_that_cannot_be_read_stops(self):
        with self.assertRaises(ValueError):
            J.parse(tsv([w for w in self.ROW if w[3] != "41038000101"]))

    def test_group(self):
        self.assertEqual(J.group([["B", "b", "41091000201", "SEVILLA"], ["A", "a", "04005000101", "X"], ["B", "b", "41091000201", "SEVILLA"], ["B", "b", "41038000101", "Y"]]),
                         [["A", "a", {"04005": ["X"]}], ["B", "b", {"41091": ["SEVILLA"], "41038": ["Y"]}]])


class Ura(unittest.TestCase):
    HEAD = "".join(f"<th>{h}</th>" for h in ["OBJECTID", "CODIGO", "NOMBRE", "ESTADO", "CODIGO_FUT", "AÑO_PROYE", "GESTOR", "HABITANTES", "DESCRIPCIO", "OBSERVACIO"])

    def test_only_the_ones_in_force(self):
        row = lambda state, name: "<tr>" + "".join(f"<td>{v}</td>" for v in ["1", "ES16480200001010", name, state, "", "", "g", "1", "Municipios  de Bilbao &amp; m&aacute;s", "-"]) + "</tr>"
        self.assertEqual(U.parse(f"<table><tr>{self.HEAD}</tr>{row('Teorica', 'A')}\n{row('Vigente', 'GRAN BILBAO')}</table>"), [["ES16480200001010", "GRAN BILBAO", "Municipios de Bilbao & más"]])
        self.assertEqual(U.parse("<html></html>"), [])
        with self.assertRaises(ValueError):
            U.parse("<table><tr><th>OTRA</th></tr></table>")

    def test_the_point_is_the_middle_of_the_picture(self):
        q = {k: v[0] for k, v in parse_qs(urlsplit(U.point_url(-2.935, 43.263)).query).items()}
        west, south, east, north = map(float, q["bbox"].split(","))
        self.assertAlmostEqual((west + east) / 2, -2.935)
        self.assertAlmostEqual((south + north) / 2, 43.263)
        self.assertEqual((q["x"], q["width"], q["layers"]), ("50", "101", "snv_aglomeraciones_vigentes"))

    def test_centres(self):
        b = lambda c, p: {"ine": {"value": c}, "c": {"value": p}}
        self.assertEqual(U.centres({"results": {"bindings": [b("48020", "Point(-2.9 43.2)"), b("48020", "Point(-3 43)")]}}), {"48020": (-2.9, 43.2)})


class Pigss(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(P.rows("28061 Galapagar (parcial), 31088 Noáin (Valle de Elorz)"), [["28061", "Galapagar", 1], ["31088", "Noáin (Valle de Elorz)", 0]])
        with self.assertRaises(ValueError):
            P.rows("Galapagar")

    def test_what_a_new_resolution_no_longer_says(self):
        items = [["ES13280610008010", [["28061", "Galapagar", 0], ["28152", "Torrelodones", 0], ["31088", "Noáin (Valle de Elorz)", 0]]]]
        self.assertEqual(P.missing(items, "(ES1328061 0008010)\nGALA PAGAR Torrelodones\nNoáin"), [])  # the PDF of Baleares breaks the words
        self.assertEqual(P.missing(items, "ES13280610008011 Galapagar"), ["ES13280610008010", "28152 Torrelodones", "31088 Noáin (Valle de Elorz)"])

    def test_the_table(self):
        self.assertEqual(set(P.TABLE), set(P.PDFS))
        codes = [c for t in P.TABLE.values() for c in t]
        self.assertEqual((len(codes), len(set(codes))), (102, 102))
        for t in P.TABLE.values():
            for code, towns in t.items():
                got = [r[0] for r in P.rows(towns)]
                self.assertTrue(len(got) > 1 and len(got) == len(set(got)), code)


class Argos(unittest.TestCase):
    ROW = ("<tr class='blavet'><td><p id='#A1' class='popup_enlace'> Camp de Turia II </p></td><td>Riba-roja de T&uacute;ria</td><td>Riba-roja de Túria, Pobla de Vallbona, la, Eliana, l'</td></tr>"
           "<tr><td colspan='3'><div><a>Imprimir</a><table><tr><td>Ubicación:</td><td>Riba-roja (Valencia)</td></tr></table></td></tr>")
    PAGE = "<p class='tit02'>Estaciones depuradoras de aguas residuales 2025</p><table><tr><th>Nombre</th><th>Se ubica</th><th>Da servicio</th></tr>" + ROW + "</table>"

    def test_articles_after_the_comma(self):
        self.assertEqual(V.towns("Albuixech, Puig de Santa Maria, el, Pobla de Farnals, la, Puçol"), ["Albuixech", "Puig de Santa Maria, el", "Pobla de Farnals, la", "Puçol"])

    def test_a_page(self):
        self.assertEqual(V.parse(self.PAGE), (2025, [["Camp de Turia II", "Riba-roja de Túria", ["Riba-roja de Túria", "Pobla de Vallbona, la", "Eliana, l'"]]]))
        for bad in ("<html>404</html>", self.PAGE.replace("Da servicio", "Otra")):
            with self.assertRaises(ValueError):
                V.parse(bad)

    def test_both_encodings(self):
        self.assertEqual({V.decode("Túria".encode(e)) for e in ("utf-8", "cp1252")}, {"Túria"})


class AugasGalicia(unittest.TestCase):
    PAGE = """<table><tr><th>INE</th><th>Concello</th><th>Código</th></tr>
<tr><td rowspan="2">32008</td><td rowspan="2">Barbadás</td><td>32.054.13.02.01.0</td><td>Ourense</td></tr>
<tr><td>32.008.05.01.01.0</td><td>Barbad&aacute;s Norte</td></tr><tr><td>32026</td><td>Coles</td><td> 32.054.13.02.01.0 </td><td>Ourense</td></tr></table>"""

    def test_the_municipality_spans_its_rows(self):
        self.assertEqual(G.register(self.PAGE), {("32008", "320541302010"), ("32008", "320080501010"), ("32026", "320541302010")})
        with self.assertRaises(ValueError):
            G.register("<tr><td>32.054.13.02.01.0</td></tr>")

    def test_what_the_register_no_longer_says(self):
        items = [["ES12320541302011", [["32008", "Barbadás", 0], ["32054", "Ourense", 0]]]]  # plant number 1 in the questionnaire, 0 in the register
        self.assertEqual(G.missing(items, G.register(self.PAGE)), ["32054 Ourense in ES12320541302011"])

    def test_the_table(self):
        for code, towns in G.TABLE.items():
            got = P.rows(towns)
            self.assertRegex(code, r"^ES12\d{12}$")
            self.assertEqual((got[0][0], got[0][2]), (code[4:9], 0), code)  # the municipality of the code, first
            self.assertGreater(len(got), 1)
            self.assertEqual(len({t[0] for t in got}), len(got))


if __name__ == "__main__":
    unittest.main()
