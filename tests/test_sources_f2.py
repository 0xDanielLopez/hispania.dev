import unittest
import zipfile

from pipeline.sources import auf


def tiny_xlsx(path):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rns = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    strings = ["CODIGO AUF", "LITERAL AUF", "CODIGO MUNICIPIO", "LITERAL MUNICIPIO", "ES001F", "AUF de Madrid",
               "Madrid", "Getafe", "Otra hoja", "ES002F", "AUF de Barcelona", "Barcelona"]
    sst = "".join(f"<si><t>{s}</t></si>" for s in strings)

    def c(ref, v, s=False):
        return f'<c r="{ref}" t="s"><v>{v}</v></c>' if s else f'<c r="{ref}"><v>{v}</v></c>'

    rows = [
        [c("A1", 0, 1), c("B1", 1, 1), c("C1", 2, 1), c("D1", 3, 1)],
        [c("A2", 4, 1), c("B2", 5, 1), c("C2", 28079), c("D2", 6, 1)],
        [c("A3", 4, 1), c("B3", 5, 1), c("C3", 28065), c("D3", 7, 1)],
        [c("A4", 9, 1), c("B4", 10, 1), c("C4", "1")  , c("D4", 11, 1)],
        [c("A5", 9, 1), c("B5", 10, 1), c("C5", 28079), c("D5", 6, 1)],  # duplicate municipality
    ]
    sheet = f"<worksheet {ns}><sheetData>" + "".join(f'<row r="{i}">{"".join(r)}</row>' for i, r in enumerate(rows, 1)) + "</sheetData></worksheet>"
    wb = f'<workbook {ns} {rns}><sheets><sheet name="Portada" sheetId="1" r:id="rId1"/><sheet name="Areas_Urbanas_Funcionales" sheetId="2" r:id="rId2"/></sheets></workbook>'
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", rels)
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>{sst}</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData/></worksheet>")
        z.writestr("xl/worksheets/sheet2.xml", sheet)


class AufTest(unittest.TestCase):
    def test_xlsx_parse(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "a.xlsx"
            tiny_xlsx(p)
            rows = auf.read_sheet(p)
        self.assertEqual(rows[0], auf.COLUMNS)
        rows[0] = ["CÓDIGO AUF", "LITERAL AUF", "CÓDIGO MUNICIPIO", "LITERAL MUNICIPIO"]  # real header has accents
        cities, dups = auf.parse_auf(rows)
        self.assertEqual([c["id"] for c in cities], ["ES001F", "ES002F"])
        self.assertEqual(cities[0]["members"], ["28065", "28079"])
        self.assertEqual(cities[1]["members"], ["00001"])  # zero-filled to 5 digits
        self.assertEqual(dups, [{"code": "28079", "first": "ES001F", "other": "ES002F"}])

    def test_col_index(self):
        self.assertEqual([auf.col_index(x) for x in ("A1", "Z9", "AA3")], [0, 25, 26])


if __name__ == "__main__":
    unittest.main()
