"""PRTR-España (pipeline/sources/prtr.py): province and sector codes, receiving media, the totals per municipality, and that
no name of a complex or of its owner ever reaches the output."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.core import store
from pipeline.sources import BY_ID
from pipeline.sources import prtr as P

# The structure of the register's XML (21-12-2026), trimmed. The names are made up; one stands for a natural person.
OWNER = "TITULAR PERSONA FISICA DE PRUEBA"
COMPLEXES = f"""<?xml version='1.0' encoding='UTF-8'?>
<!--Toda la información ambiental de carácter público ...--> <ArrayOfComplejo>
<Complejo><CodigoPRTR>2</CodigoPRTR><NombreDelComplejo>QUIMICA DE PRUEBA, S.L.</NombreDelComplejo><EmpresaMatriz>QUIMICA DE PRUEBA, S.L.</EmpresaMatriz><ActividadEconomica>FABRICACIÓ DE PRODUCTES QUÍMICS DIVERSOS</ActividadEconomica><CNAE-2009>20.14</CNAE-2009><CodPRTRDEI>4.a.ii</CodPRTRDEI><CodIPPC>4.1.b)</CodIPPC><Direccion>CALLE DE PRUEBA 1</Direccion><CodPostal>08242</CodPostal><Poblacion>ESPARREGUERA</Poblacion><Municipio>Esparreguera</Municipio><Provincia>Barcelona</Provincia><CCAA>Cataluña </CCAA><DemarcacionHidrografica>Cuencas internas de Cataluña</DemarcacionHidrografica></Complejo>
<Complejo><CodigoPRTR>10847</CodigoPRTR><NombreDelComplejo>{OWNER}</NombreDelComplejo><EmpresaMatriz>{OWNER}</EmpresaMatriz><ActividadEconomica>EXPLOTACIÓN DE GANADO PORCINO</ActividadEconomica><CNAE-2009>01.46</CNAE-2009><CodPRTRDEI>7.a.ii</CodPRTRDEI><CodIPPC>9.3.b)</CodIPPC><Direccion>PARAJE DE PRUEBA</Direccion><CodPostal>15100</CodPostal><Poblacion>
</Poblacion><Municipio>Coruña, A</Municipio><Provincia>Coruña (A)</Provincia><CCAA>Galicia </CCAA><DemarcacionHidrografica>Galicia-Costa</DemarcacionHidrografica></Complejo>
<Complejo><CodigoPRTR>8070</CodigoPRTR><NombreDelComplejo>EDAR DE PRUEBA</NombreDelComplejo><EmpresaMatriz>CONSORCIO DE PRUEBA</EmpresaMatriz><ActividadEconomica>37.00 - RECOGIDA Y TRATAMIENTO DE AGUAS RESIDUALES</ActividadEconomica><CNAE-2009>37.00</CNAE-2009><CodPRTRDEI>%%CodPRTRDEI%%</CodPRTRDEI><CodIPPC>
</CodIPPC><Direccion>CAÑADA DE PRUEBA</Direccion><CodPostal>08242</CodPostal><Poblacion>EJIDO (EL)</Poblacion><Municipio>Esparreguera</Municipio><Provincia>Barcelona</Provincia><CCAA>Cataluña </CCAA><DemarcacionHidrografica>Cuencas internas de Cataluña</DemarcacionHidrografica></Complejo>
<Complejo><CodigoPRTR>9</CodigoPRTR><NombreDelComplejo>SIN MUNICIPIO, S.A.</NombreDelComplejo><EmpresaMatriz></EmpresaMatriz><ActividadEconomica></ActividadEconomica><CNAE-2009></CNAE-2009><CodPRTRDEI>1.c</CodPRTRDEI><CodIPPC></CodIPPC><Direccion></Direccion><CodPostal></CodPostal><Poblacion></Poblacion><Municipio>
</Municipio><Provincia>Madrid</Provincia><CCAA>Madrid </CCAA><DemarcacionHidrografica></DemarcacionHidrografica></Complejo>
</ArrayOfComplejo>"""


def emission(code, pollutant, kg, medium="Aire", year="2024", name="QUIMICA DE PRUEBA, S.L."):
    return (f"<Emision><CodigoPRTR>{code}</CodigoPRTR><NombreDelComplejo>{name}</NombreDelComplejo><AnyoReferencia>{year}"
            f"</AnyoReferencia><Contaminante>{pollutant}</Contaminante><CantidadTotalkgporaño>{kg}</CantidadTotalkgporaño>"
            f"<MedioReceptor>{medium}</MedioReceptor><Metodo>C</Metodo><Metodo_MCE><TipologiaMetodo>OTH</TipologiaMetodo>"
            "<Calculado><MetodoCalculado>Factores de emisión</MetodoCalculado><Fuentes><Fuente><Nombre>Guía de prueba</Nombre>"
            "</Fuente></Fuentes></Calculado></Metodo_MCE></Emision>")


CO2 = "Dióxido de carbono (CO2)"
EMISSIONS = ("<?xml version='1.0' encoding='UTF-8'?><ArrayOfEmisiones>"
             + emission(2, CO2, "8240000.00000000000000") + emission(2, "Metano (CH4)", "218.00000000000000")
             + emission(8070, "Nitrógeno total", "1500.25000000000000", "EDAR de titularidad pública (municipal o autonómica)")
             + emission(8070, "Nitrógeno total", "0.75000000000000", "Litoral")
             + emission(10847, "Amoniaco (NH3)", "12000.00000000000000", name=OWNER)
             + emission(9, CO2, "100.00000000000000", name="SIN MUNICIPIO, S.A.")
             + "</ArrayOfEmisiones>")
MUNICIPALITIES = [{"code": "08077", "name": "Esparreguera", "province": "08"},
                  {"code": "15030", "name": "Coruña, A", "province": "15"},
                  {"code": "28079", "name": "Madrid", "province": "28"}]


def zipped(xml: str, name: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(name, xml.encode("utf-8"))
    return buf.getvalue()


def doc(emissions=EMISSIONS, year=2024):
    return P.aggregate(P.parse_complexes(P._xml(zipped(COMPLEXES, "PRTR_Espana_MITECO_Complejos.xml"))),
                       P.parse_emissions(P._xml(zipped(emissions, "PRTR_Espana_MITECO_Emisiones2024.xml")), year),
                       MUNICIPALITIES)


class Codes(unittest.TestCase):
    def test_province_texts_of_the_register(self):
        for text, code in [("Coruña (A)", "15"), ("Balears (Illes)", "07"), ("Rioja (La)", "26"), ("Palmas (Las)", "35"),
                           ("Vizcaya", "48"), ("Guipúzcoa", "20"), ("Madrid", "28"), ("Valencia/València", "46"),
                           ("Santa Cruz de Tenerife", "38")]:
            self.assertEqual(P.province(text), code, text)
        self.assertIsNone(P.province(""))

    def test_sector_is_the_first_number(self):
        self.assertEqual(P.sector("7.a.ii"), "7")
        self.assertEqual(P.sector("1.c.ii (b)"), "1")
        self.assertIsNone(P.sector("%%CodPRTRDEI%%"))
        self.assertIsNone(P.sector(""))

    def test_kinds_of_farm(self):
        self.assertEqual([P.farm(c) for c in ("7.a.i", "7.a.ii", "7.a.iii", "7.b", "7.c", "1.c", "", "%%CodPRTRDEI%%")], ["birds", "pigs", "pigs", "fish", "other", None, None, None])

    def test_media(self):
        self.assertEqual(P.medium("Aire"), "air")
        self.assertEqual(P.medium("Suelo"), "soil")
        for w in ("Litoral", "EDAR de titularidad pública (municipal o autonómica)", "Cuenca intercomunitaria de titularidad estatal",
                  "Red de alcantarillado sin depuración (municipales o autonómicos)"):
            self.assertEqual(P.medium(w), "water", w)


class Totals(unittest.TestCase):
    def test_municipal_and_national_totals(self):
        d = doc()
        esp = d["municipalities"]["08077"]
        self.assertEqual((esp["complexes"], esp["reporting"]), (2, 2))
        self.assertEqual(esp["sectors"], {"4": 1})  # the template code counts as a complex, not as a sector
        self.assertEqual(esp["releases"]["air"], {CO2: {"kg": 8240000.0, "n": 1}, "Metano (CH4)": {"kg": 218.0, "n": 1}})
        self.assertEqual(esp["releases"]["water"], {"Nitrógeno total": {"kg": 1501.0, "n": 1}})  # two kinds of water, one complex
        self.assertEqual(d["municipalities"]["15030"]["releases"], {"air": {"Amoniaco (NH3)": {"kg": 12000.0, "n": 1}}})
        self.assertNotIn("28079", d["municipalities"])  # the complex without a municipality: province and national totals only
        self.assertEqual((d["nation"]["complexes"], d["nation"]["reporting"]), (4, 4))
        self.assertEqual(d["nation"]["releases"]["air"][CO2], {"kg": 8240100.0, "n": 2})
        self.assertEqual(d["coverage"], {"complexes": 4, "with_municipality": 3, "matched": 3, "unmatched_complexes": 1})
        self.assertEqual(d["unmatched"], [])

    def test_province_counts_every_complex_of_the_province(self):
        d = doc()
        self.assertEqual(set(d["provinces"]), {"08", "15", "28"})
        mad = d["provinces"]["28"]  # its only complex has no municipality: in the province, not in a municipality
        self.assertEqual((mad["complexes"], mad["reporting"], mad["sectors"]), (1, 1, {"1": 1}))
        self.assertEqual(mad["releases"], {"air": {CO2: {"kg": 100.0, "n": 1}}})
        self.assertEqual(d["provinces"]["08"]["releases"]["air"][CO2], {"kg": 8240000.0, "n": 1})
        self.assertEqual(d["provinces"]["08"]["complexes"], 2)

    def test_n_counts_complexes_not_media(self):
        e = EMISSIONS.replace("</ArrayOfEmisiones>", emission(2, "Nitrógeno total", "10", "Litoral") + "</ArrayOfEmisiones>")
        self.assertEqual(doc(e)["municipalities"]["08077"]["releases"]["water"]["Nitrógeno total"], {"kg": 1511.0, "n": 2})

    def test_a_complex_with_0_kg_does_not_count(self):
        e = EMISSIONS.replace("</ArrayOfEmisiones>", emission(2, "Nitrógeno total", "0", "Litoral") + "</ArrayOfEmisiones>")
        self.assertEqual(doc(e)["municipalities"]["08077"]["releases"]["water"]["Nitrógeno total"]["n"], 1)

    def test_processing_is_deterministic(self):
        self.assertEqual(json.dumps(doc()), json.dumps(doc()))

    def test_no_name_of_a_complex_or_owner_in_the_output(self):
        out = json.dumps(doc(), ensure_ascii=False)
        for name in (OWNER, "QUIMICA DE PRUEBA", "EDAR DE PRUEBA", "CONSORCIO DE PRUEBA", "SIN MUNICIPIO", "CALLE DE PRUEBA",
                     "PARAJE DE PRUEBA", "15100", "GANADO PORCINO", "Guía de prueba"):
            self.assertNotIn(name, out)

    def test_only_the_listed_fields_are_read(self):
        self.assertEqual(set(P.COMPLEX_FIELDS), {"CodigoPRTR", "Municipio", "Provincia", "CodPRTRDEI"})
        self.assertEqual(set(P.EMISSION_FIELDS),
                         {"CodigoPRTR", "AnyoReferencia", "Contaminante", "CantidadTotalkgporaño", "MedioReceptor"})

    def test_unjoined_name_is_listed_not_guessed(self):
        d = P.aggregate(P.parse_complexes(io.BytesIO(COMPLEXES.replace(">Esparreguera<", ">Esparraguera<").encode())),
                        {}, MUNICIPALITIES)
        self.assertEqual(d["unmatched"], [{"municipality": "Esparraguera", "province_code": "08"}])
        self.assertNotIn("08077", d["municipalities"])

    def test_past_year_adds_only_co2_and_nox_to_air_by_province(self):
        nox, xml = P.HISTORY[1], ("<ArrayOfEmisiones>" + emission(2, CO2, "1000", year="2019") + emission(8070, CO2, "500", year="2019")
                                  + emission(8070, "Óxidos de nitrógeno (NOx/NO2)", "7", year="2019") + emission(2, "Metano (CH4)", "9", year="2019")
                                  + emission(2, CO2, "3", "Litoral", year="2019") + emission(9, CO2, "0", year="2019")
                                  + emission(777, CO2, "900", year="2019") + "</ArrayOfEmisiones>")  # 777: no longer in the register
        got = P.past_year(P.parse_complexes(P._xml(zipped(COMPLEXES, "c.xml"))), P.parse_emissions(P._xml(zipped(xml, "e.xml")), 2019))
        self.assertEqual(got, {"08": {CO2: {"kg": 1500.0, "n": 2}, nox: {"kg": 7.0, "n": 1}}, "28": {CO2: {"kg": 0.0, "n": 0}}})
        self.assertNotIn("Metano (CH4)", P.HISTORY)  # farms changed the way they work it out
        self.assertNotIn("Amoniaco (NH3)", P.HISTORY)

    def test_direct_water_leaves_out_what_goes_to_a_plant(self):
        cx = P.parse_complexes(P._xml(zipped(COMPLEXES.replace("%%CodPRTRDEI%%", "5.f"), "c.xml")))
        self.assertEqual({c: v["discharge"] for c, v in cx.items()}, {"2": "rest", "10847": "rest", "8070": "edar", "9": "rest"})
        got = P.direct_water(P._xml(zipped(EMISSIONS, "e.xml")), cx)  # 1500.25 kg sent to another plant, 0.75 kg to the sea
        self.assertEqual(got, {"Nitrógeno total": {"complexes": 1, "edar": {"sea": {"kg": 0.75, "n": 1}}}})
        xml = "<ArrayOfEmisiones>" + emission(2, "Fósforo total", "5", "Laguna nueva") + "</ArrayOfEmisiones>"
        with self.assertRaisesRegex(ValueError, "unknown receiving water"):
            P.direct_water(P._xml(zipped(xml, "e.xml")), cx)

    def test_bad_rows_are_errors(self):
        with self.assertRaises(ValueError):
            doc(EMISSIONS.replace("218.00000000000000", "n/d"))
        with self.assertRaises(ValueError):
            doc(EMISSIONS.replace("218.00000000000000", "-1"))
        with self.assertRaises(ValueError):
            doc(year=2023)  # a 2024 row in the file of 2023
        with self.assertRaises(ValueError):
            doc(EMISSIONS.replace("<CodigoPRTR>9<", "<CodigoPRTR>99999<"))  # a complex not in the register

    def test_verify_floors(self):
        with self.assertRaises(ValueError):
            P.verify(doc())  # 4 complexes, far below the floor

    def test_aliases_point_at_existing_municipalities(self):
        try:
            munis = {m["code"] for m in store.load_interim("gisco_lau")["municipalities"]}
        except FileNotFoundError:
            self.skipTest("no gisco_lau interim on this machine")
        self.assertEqual({c for c in P.ALIASES.values()} - munis, set())


class Source(unittest.TestCase):
    def test_registered_and_out_of_the_weekly_run(self):
        import tools.fuentes_semanal as semanal
        self.assertIs(type(BY_ID["prtr"]), P.Prtr)
        self.assertIn("prtr", semanal.FUERA)
        self.assertTrue(BY_ID["prtr"].info.used_for)  # the municipality page (emisiones.json)

    def test_fetch_takes_the_newest_year_and_offline_uses_the_cache(self):
        src = P.Prtr()
        with tempfile.TemporaryDirectory() as t:
            raw = Path(t)
            with mock.patch.object(P.Prtr, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(P.Prtr, "download") as dl, \
                    mock.patch.object(P.fetch, "url_exists", side_effect=lambda u, timeout=30: "emisiones2023" in u):
                src.fetch()
            self.assertEqual([c.args[1] for c in dl.call_args_list], ["Complejos.zip", *(f"emisiones{y}.zip" for y in (2023, 2022, 2021, 2020, 2019))])
            (raw / "emisiones2023.zip").write_bytes(b"")
            with mock.patch.object(P.Prtr, "raw_dir", new_callable=mock.PropertyMock, return_value=raw), \
                    mock.patch.object(P.Prtr, "offline", new_callable=mock.PropertyMock, return_value=True), \
                    mock.patch.object(P.Prtr, "download") as dl2, mock.patch.object(P.fetch, "url_exists") as ue:
                src.fetch()
            ue.assert_not_called()
            self.assertEqual([c.args[1] for c in dl2.call_args_list], ["Complejos.zip"])


if __name__ == "__main__":
    unittest.main()
