"""The line "Aguas residuales" of the municipality page (web/home/facts.js edarHTML, variant A chosen on 22-12-2026) and its data file
(pipeline/build/depuradoras_municipios.py): which municipality each treatment plant serves."""
import json
import re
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
        self.assertEqual(B.owner("ES1290040001011E"), "29080")  # Bajo Guadalhorce: Pizarra, not Alfarnatejo
        with self.assertRaises(ValueError):
            B.owner("ES12E")

    def test_build(self):
        items = [plant("ES10030020001010E"), plant("ES10030020002010E", "MAZAGON", "mas_riguroso", True), plant("ES3330690411010E", "Y", "primario", None)]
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


class Regions(unittest.TestCase):
    """Andalucía (`boja_aglomeraciones`) and the Basque Country (`ura_aglomeraciones`): the municipalities that share the plant of another one."""
    KNOWN = {"41091": "Sevilla", "41038": "Dos Hermanas", "41004": "Alcalá de Guadaíra", "29067": "Málaga", "29008": "Alhaurín el Grande", "11027": "El Puerto de Santa María", "18905": "Las Gabias", "18087": "Granada",
             "18097": "Huéneja", "48020": "Bilbao", "48013": "Barakaldo", "48055": "Lemoa", "48014": "Barrika", "48065": "Ugao-Miraballes", "48002": "Abanto y Ciérvana-Abanto Zierbena", "48071": "Muskiz", "48913": "Zierbena"}

    def test_bare_names(self):
        self.assertEqual([B.bare(n) for n in ("GANGOSA (LA)", "PUERTO DE SANTA MARÍA, EL", "El Puerto de Santa María", "HUERTO SAN ANTONIO Y SAN VICENTE")], ["la gangosa", "el puerto de santa maria", "el puerto de santa maria", "huerto san antonio y san vicente"])

    def test_andalucia(self):
        items = [plant("ES1410910002012E", "COPERO"), plant("ES1410910002014E", "SAN JERONIMO"), plant("ES1290670005022E", "GUADALHORCE"), plant("ES1180870004011E", "LOS VADOS (EDAR OESTE)")]
        boja = {"items": [["ES1410910002012", "SEVILLA I (COPERO)", {"41091": ["SEVILLA"], "41038": ["DOS HERMANAS", "QUINTO"], "41004": ["URBANIZACIÓN SEVILLA-GOLF"]}],
                          ["ES1410040002010", "OTRA", {"41004": ["ALCALÁ DE GUADAÍRA"]}],  # not in the questionnaire: it only says where the town is
                          ["ES1290670005022", "MALAGA OESTE", {"29067": ["MÁLAGA"], "29008": ["VILLAFRANCO DEL GUADALHORCE"]}], ["ES1290080001010", "ALHAURÍN EL GRANDE", {"29008": ["ALHAURÍN EL GRANDE"]}],
                          ["ES1180870004011", "GRANADA LOS VADOS", {"18087": ["GRANADA"], "18905": ["GABIA GRANDE"], "18097": ["URBANIZACIÓN LOS OLIVOS"]}]]}
        none = [["ES1290080001010E", "SIN EDAR ALHAURIN EL GRANDE", 0, 0, None]]
        m = B.build_doc({"year": 2023, "items": items, "no_plant": none}, self.KNOWN, None, boja)
        self.assertEqual(m["municipios"], {
            "18087": {"t": [0, 1, 0]}, "18905": {"t": [0, 1, 0], "n": ["Los Vados"]},  # and not Huéneja, 58 km away
            "29008": {"s": 1}, "29067": {"t": [0, 1, 0]},  # the declaration of the town wins over the settlement that has a plant
            "41004": {"t": [0, 1, 0], "n": ["El Copero"], "p": 1}, "41038": {"t": [0, 1, 0], "n": ["El Copero"]}, "41091": {"t": [0, 2, 0]}})  # San Jerónimo, that the order no longer has, stays in Sevilla
        self.assertIn("Junta de Andalucía", m["meta"]["boja"])
        with self.assertRaises(ValueError):  # a town that is not called like its municipality
            B.served_boja([["ES1180870004011", "X", {"18087": ["GRANADA"], "29008": ["VILLAFRANCO"]}]], self.KNOWN)

    def test_basque_country(self):
        items = [plant("ES16480200001010E", "Galindo"), plant("ES16480710004010E", "Muskiz")]
        ura = {"date": "2026-12-23", "items": [["ES16480200001010", "GRAN BILBAO", "Municipios de Barakaldo, Bilbao" + "x" * 240, ["48013", "48020", "48055", "48002"]],
                                               ["ES16480710004010", "MUSKIZ", "Núcleos de La Arena del municipio de Zierbena", []], ["ES16999990001010", "OTRA", "", ["48013"]]]}
        m = B.build_doc({"year": 2023, "items": items, "no_plant": []}, self.KNOWN, None, None, ura)
        self.assertEqual(m["municipios"], {
            "48002": {"t": [0, 2, 0], "n": ["Galindo", "Muskiz"]}, "48013": {"t": [0, 1, 0], "n": ["Galindo"]}, "48014": {"t": [0, 1, 0], "n": ["Galindo"]}, "48020": {"t": [0, 1, 0]},  # Lemoa stays out
            "48065": {"t": [0, 1, 0], "n": ["Galindo"]}, "48071": {"t": [0, 1, 0]}, "48913": {"t": [0, 1, 0], "n": ["Muskiz"], "p": 1}})
        self.assertIn("consulta del 23-12-2026", m["meta"]["ura"])
        ura["items"][1][3] = ["48013"]  # inside the drawing and not in a description that is whole
        with self.assertRaises(ValueError):
            B.build_doc({"year": 2023, "items": items, "no_plant": []}, self.KNOWN, None, None, ura)

    def test_the_rest_of_spain(self):
        names = {"28079": "Madrid", "28065": "Getafe", "28106": "Parla", "31201": "Pamplona / Iruña", "31193": "Cendea de Olza / Oltza Zendea", "47186": "Valladolid", "47052": "Cistérniga"}
        items = [plant("ES13280790001019E", "ARROYO CULEBRO CUENCA BAJA"), plant("ES15311930001010E", "ARAZURI"), plant("ES7471860005010E", "VALLADOLID"), plant("ES13280790001011E", "SUR")]
        pigss = {"items": [["ES13280790001019", [["28065", "Getafe", 0], ["28106", "Parla", 1]]], ["ES15311930001010", [["31201", "Pamplona", 0], ["31193", "Cendea de Olza", 0]]],
                           ["ES7471860005010", [["47186", "Valladolid", 0], ["47052", "Cistérniga", 0]]], ["ES9999999999999", [["28079", "Madrid", 0]]]]}
        m = B.build_doc({"year": 2023, "items": items, "no_plant": [["ES7470520001010E", "SIN EDAR CISTERNIGA", 0, 0, None]]}, names, None, None, None, None, pigss)
        one = {"t": [0, 1, 0]}
        self.assertEqual(m["municipios"], {"28065": one, "28079": one, "28106": {**one, "n": ["Arroyo Culebro Cuenca Baja"], "p": 1}, "31193": one, "31201": {**one, "n": ["Arazuri"]}, "47052": {"s": 1}, "47186": one})
        self.assertIn("confederaciones hidrográficas (2024)", m["meta"]["pigss"])
        with self.assertRaises(ValueError):  # a name that is not that of its code
            B.served_pigss([["X", [["28065", "Parla", 0]]]], names)

    def test_comunitat_valenciana(self):
        names = {"46250": "València", "46169": "Mislata", "46077": "Buñol", "46213": "Riba-roja de Túria", "46202": "La Pobla de Vallbona", "46181": "Oliva", "46001": "Ador", "12040": "Castelló de la Plana", "12028": "Benicasim / Benicàssim"}
        items = [plant("ES10462500001010E", "PINEDO 2_EDAR+ERA"), plant("ES10460770001010E", "BUÑOL"), plant("ES10462020001010E", "CAMP DE TURIA II"), plant("ES10461810000001E", "OLIVA - CAMPING SAN FERNANDO"),
                 plant("ES10120400001010E", "CASTELLO DE LA PLANA"), plant("ES1410910002012E", "COPERO")]
        argos = {"date": "2026-12-23", "year": 2025, "items": [
            ["Pinedo 2. EDAR+ERA", "València", ["València", "Mislata"]], ["Buñol", "Buñol", ["Buñol"]], ["Buñol", "Riba-roja de Túria", ["Riba-roja de Túria"]],  # the same name in another town is another plant
            ["Camp de Turia II", "Riba-roja de Túria", ["Riba-roja de Túria", "Pobla de Vallbona, la"]], ["Oliva (camping San Fernando)", "Ador", ["Ador", "Oliva"]],
            ["Castelló de la Plana", "Castellón de la Plana", ["Castellón de la Plana", "Benicasim"]]]}
        m = B.build_doc({"year": 2023, "items": items, "no_plant": []}, {**names, "41091": "Sevilla"}, None, None, None, argos)
        one = {"t": [0, 1, 0]}
        self.assertEqual(m["municipios"], {"12028": {**one, "n": ["Castelló de la Plana"]}, "12040": one, "41091": one, "46077": one, "46169": {**one, "n": ["Pinedo 2"]}, "46181": one, "46202": one,
                                           "46213": {**one, "n": ["Camp de Túria II"]}, "46250": one})  # and not Ador
        self.assertIn("datos de 2025, consultados el 23-12-2026", m["meta"]["argos"])
        with self.assertRaises(ValueError):  # a plant without its row
            B.served_argos(argos["items"], names, [plant("ES10462500009010E", "PERELLONET")])
        with self.assertRaises(ValueError):  # a town that is not of the INE
            B.served_argos([["X", "València", ["Atlantis"]]], names, [])

    def test_the_towns_named_by_the_plant(self):
        names = {r[0]: r[1] for r in json.loads((WEB / "data" / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]}
        drawn = json.loads((WEB / "data" / "depuradoras.json").read_text(encoding="utf-8"))
        plants = {B.join_key(i[0]): (i[0], B.fold(i[1])) for i in drawn["items"] + drawn["meta"]["sin_posicion"]}
        served = B.served_pigss([], names)  # stops with a name that is not that of its code
        for code, towns in B.NAMED.items():
            plant, text = plants[B.join_key(code)]
            self.assertEqual(B.owner(plant), towns[:5], code)
            for ine, name, part in B.rows(towns)[1:]:
                self.assertEqual((served[B.join_key(code)][1][ine], part), (True, 0))
                self.assertTrue({w for w in B.fold(name).split() if len(w) > 3} & set(text.split()), (code, name, text))
        with self.assertRaises(ValueError):  # an official source for a plant of NAMED
            B.served_pigss([["ES8130530003010", [["13053", "Manzanares", 0]]]], names)
        for code, towns in B.NOTICES.items():
            self.assertEqual(B.owner(plants[B.join_key(code)][0]), towns[:5], code)
        san = ["ES6390060001010", [["39006", "Arnuero", 0]]]  # ADDED: a town that the inventory does not name, until it does
        self.assertEqual(B.served_pigss([san], names)[B.join_key(san[0])][1], {"39006": True, "39009": False})
        with self.assertRaises(ValueError):
            B.served_pigss([[san[0], [*san[1], ["39009", "Bárcena de Cicero", 0]]]], names)

    def test_the_tables_point_to_the_towns_they_say(self):
        names = {r[0]: r[1] for r in json.loads((WEB / "data" / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]}
        src = Path(B.__file__).read_text(encoding="utf-8")
        for line in src.split("BASQUE = {")[1].split("\n}")[0].splitlines()[1:]:
            code, note = line.split(": {")[0].strip(' "'), B.fold(line.split("#")[1])
            for c in B.BASQUE[code]:
                self.assertIn(B.fold(names[c]).split()[0], note, line)
        self.assertEqual({names[c] for _, c in B.BASQUE_OUT}, {"Murueta", "Antzuola", "Arantzazu", "Artea", "Zeanuri", "Lemoa", "Bedia", "Areatza", "Igorre"})
        self.assertEqual({names[c] for _, c in B.BOJA_WRONG} | {names[c] for c in B.ANDALUSIAN_TOWN}, {"Bédar", "Huéneja", "Las Gabias", "Vegas del Genil"})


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
        self.assertEqual([m[c] for c in ("41038", "11031", "48013", "48044", "20067")], [{"t": [0, 0, 1], "n": ["El Copero"]}, {"t": [0, 1, 0], "n": ["Cádiz-San Fernando"]}, {"t": [0, 0, 1], "n": ["Galindo"]},
                                                                                       {"t": [0, 0, 1], "n": ["Galindo"]}, {"t": [0, 1, 0], "n": ["Loiola"]}])  # Dos Hermanas, San Fernando, Barakaldo, Getxo, Errenteria
        self.assertEqual((m["29008"], m["18050"], m["41903"]), ({"s": 1}, {"s": 1}, {"t": [0, 0, 1]}))  # Alhaurín el Grande, Cogollos de la Vega, El Cuervo de Sevilla
        self.assertEqual([c for c in ("48055", "48094", "18097") if c in m and "n" in m[c]], [])  # Lemoa, Igorre, Huéneja
        bajo = {"t": [0, 1, 0], "n": ["Bajo Guadalhorce"]}
        self.assertEqual([m[c] for c in ("29012", "29042", "29080")], [bajo, bajo, {"t": [0, 1, 0]}])  # Álora, Coín, Pizarra
        self.assertEqual([m[c] for c in ("03122", "46169", "46001", "46230")], [{"t": [0, 0, 1], "n": ["Rincón de León"]}, {"t": [0, 0, 2], "n": ["Pinedo 2", "Quart-Benàger"]}, {"t": [0, 0, 1]},
                                                                             {"t": [0, 0, 1], "n": ["Pinedo 2"]}])  # San Vicente del Raspeig, Mislata; Ador and Silla without the plants of Oliva and Gandia
        valencian = {n for c, r in m.items() for n in r.get("n", []) if c[:2] in B.VALENCIAN}
        self.assertEqual({n for n in B.ARGOS_NAMES.values() if n not in valencian} | {n for n in valencian if "(" in n or " - " in n}, set())
        shared = {n for c, r in m.items() for n in r.get("n", []) if c[:2] in B.ANDALUSIAN + B.BASQUE_COUNTRY}
        self.assertEqual({n for n in B.SHARED_NAMES.values() if n not in shared}, set())  # no name left over
        self.assertEqual((m["21055"]["n"], m["21055"]["p"]), (["Mazagón"], 1))  # Palos de la Frontera: its town declares a treatment, but the plant did not work; half of Mazagón is its own
        self.assertNotIn("29004", m)  # Alfarnatejo: Bajo Guadalhorce is not its own
        drawn = json.loads((WEB / "data" / "depuradoras.json").read_text(encoding="utf-8"))
        written = {re.sub(r" \([^()]*\)$", "", i[1]) for i in drawn["items"] + drawn["meta"]["sin_posicion"]}
        self.assertEqual([n for c, r in m.items() if c[:2] not in B.CATALAN for n in r.get("n", []) if "(" in n], [])  # the line has its own brackets
        w = {n for c, r in m.items() for n in r.get("w", []) if c[:2] not in B.VALENCIAN}
        self.assertEqual((set(B.NAMES.values()) - w, w - {*B.NAMES.values(), *B.REST_NAMES.values(), *written}), (set(), set()))  # no name left over (the Valencian ones come from ARGOS)
        rest = {n for c, r in m.items() for n in r.get("n", []) if c[:2] not in B.CATALAN + B.ANDALUSIAN + B.BASQUE_COUNTRY + B.VALENCIAN}
        self.assertEqual({n for n in B.REST_NAMES.values() if n not in rest} | {n for n in rest if n not in {*B.NAMES.values(), *B.REST_NAMES.values(), *written}}, set())
        strict = lambda *names: {"t": [0, 0, len(names)], "n": list(names)}
        self.assertEqual([m[c] for c in ("28074", "31201", "39087", "13056", "28065")], [strict("Arroyo Culebro Cuenca Media-Alta"), strict("Arazuri"), strict("Vuelta Ostrera"), strict("Ciudad Real-Miguelturra"),
                                                                                       strict("Sur", "Arroyo Culebro Cuenca Baja", "Arroyo Culebro Cuenca Media-Alta", "Butarque")])  # Leganés, Pamplona, Torrelavega, Miguelturra, Getafe
        self.assertEqual((sum(m["28079"]["t"]), sum(m["50297"]["t"]), "n" in m["37274"], "Hervás" in str(m["10035"])), (8, 4, False, False))  # Madrid without the two of Arroyo Culebro, Zaragoza, Salamanca; Cabezuela del Valle
        self.assertEqual([m[c] for c in ("28066", "28149", "28050", "28036", "28150")], [strict("Guatén")] * 4 + [{"t": [0, 0, 1]}])  # Griñón, Torrejón de la Calzada, Cubas de la Sagra, Casarrubuelos; Torrejón de Velasco
        self.assertEqual([m[c] for c in ("15054", "15017", "36026", "32008")], [strict("Ferrol-Narón"), strict("Bens"), strict("Placeres"), strict("Ourense")])  # Narón, Cambre, Marín, Barbadás
        self.assertEqual([(m[c]["n"], m[c]["p"]) for c in ("15034", "36030")], [(["Carnota"], 1), (["Mondariz-Balneario"], 1)])  # Dumbría, Mondariz: less than half of each
        self.assertEqual([c for c in ("27039", "36043", "32058", "15029") if c in m], [])  # Outeiro de Rei, Ponte Caldelas, O Pereiro de Aguiar, Coristanco: less than a tenth
        self.assertEqual([m[c]["n"] for c in ("35022", "35011", "35018", "38008", "13054")], [["Sureste"], ["Sureste"], ["Arrecife"], ["Breñas-Mazo"], ["Manzanares-Membrilla"]])
        self.assertEqual([c for c in ("35021", "38039", "38053", "38027", "31083", "28162", "39102") if c in m], [])  # Santa Brígida, Santa Úrsula, Mazo, El Paso, Echarri, Valdeolmos-Alalpardo, Voto: no official text says it
        self.assertEqual({c for c, r in m.items() if "u" in r}, {"01002", "01010", "01036", "14058", "39002", "39023", "39035", "39038", "48075"})
        self.assertEqual(m["01036"]["u"][:2], ["la depuradora que las tratará (Basaurbe)", "aún no estaba en servicio"])  # Laudio
        orotava = {"t": [0, 1, 0], "n": ["Comarcal Valle de La Orotava"], "p": 1}
        self.assertEqual([m[c] for c in ("38026", "38031", "38028", "38043", "38046")], [orotava, orotava, {"t": [0, 2, 0]}, *[{"t": [0, 1, 0], "n": ["Comarcal del Noreste"]}] * 2])  # La Orotava, Los Realejos, Puerto de la Cruz, Tacoronte, Tegueste
        self.assertEqual([(m[c]["t"], m[c]["n"][0]) for c in ("38038", "38032")], [([4, 0, 1], "Buenos Aires"), ([2, 0, 1], "Buenos Aires")])  # Santa Cruz de Tenerife, El Rosario
        self.assertEqual([m[c] for c in ("28172", "28100", "19171", "45203", "26138", "33074", "24070")], [strict(n) for n in ("Torres de la Alameda", "Ambite", "Guadalajara", "Sagra Centro", "Haro", "Figueras", "Vega de Espinareda")])
        self.assertEqual([m[c] for c in ("31202", "39009", "39027")], [{"t": [0, 1, 0], "n": ["Bajo Arga"]}, {"t": [0, 1, 0], "n": ["San Pantaleón"], "p": 1}, {**strict("Reinosa"), "p": 1}])  # Peralta, Bárcena de Cicero, Campoo de Enmedio
        self.assertEqual(m["47052"], {"s": 1})  # La Cistérniga: its declaration wins over the inventory
        self.assertEqual([m[c] for c in ("29038", "23060", "11902", "18132")], [{"s": 1}, {"s": 1}, {"s": 1}, {"s": ["Tiena", "Olivares"]}])  # Cártama, Martos, San José del Valle, Moclín
        self.assertEqual(m["34225"], {**strict("Palencia"), "v": ["Calabazanos"]})  # Villamuriel de Cerrato
        self.assertEqual({c: r["v"] for c, r in m.items() if "v" in r}, {"02037": ["Isso"], "06153": ["Valdivia"], "11006": ["Jédula"], "14007": ["Albendín"], "14038": ["Navas del Selpillar"], "34225": ["Calabazanos"],
                                                                        "41049": ["el núcleo de Guillena"], "41095": ["Guadalema de los Quintero"]})
        self.assertEqual([c for c in ("41041", "25033", "43907") if c in m], [])  # they declare a treatment too, or the town is served by a neighbour
        plants = json.loads((WEB / "data" / "depuradoras.json").read_text(encoding="utf-8"))
        self.assertEqual(set(B.OWNER) - {"ES11100760001010E", "ES1110210003020E", "ES1119000001010E", "ES1410950002010E"} - {i[0] for i in [*plants["items"], *plants["meta"]["sin_posicion"]]}, set())


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Line(unittest.TestCase):
    def test_sentences(self):
        d = {"year": 2023, "at": 2022, "municipios": {
            "1": {"t": [0, 1, 0]}, "2": {"t": [0, 1, 0], "b": 1}, "3": {"t": [0, 0, 2]}, "4": {"t": [0, 0, 9]}, "5": {"t": [0, 2, 5], "b": 1, "w": ["Mazagón"]},
            "6": {"t": [1, 1, 1], "b": 1, "w": ["<b>"], "x": 1}, "7": {"t": [1, 0, 0], "x": 1}, "8": {"t": [0, 2, 0], "b": 2, "w": ["A", "B"]}, "9": {"t": [0, 3, 0], "x": 1}, "a": {"s": 1}, "b": {"s": ["Tiena", "<i>"]},
            "c": {"t": [0, 1, 2], "n": ["Besòs", "El Prat de Llobregat", "Vallvidrera"]}, "d": {"t": [0, 0, 1], "n": ["Centelles"], "p": 1}, "e": {"t": [0, 2, 0], "n": ["Abrera", "Igualada"], "p": 1}, "f": {"t": [0, 1, 0], "n": ["<b>"]}, "g": {"t": [0, 1, 0], "v": ["Jédula"]}, "h": {"t": [0, 1, 0], "v": ["A", "<i>"]}, "i": {"u": ["la depuradora <i>", "aún no estaba en servicio", "en mayo de 2026, según X", "crédito"]}}}
        prog = (f"const {{ edarHTML, FACT_FILES }} = await import({json.dumps((WEB / 'home' / 'facts.js').as_uri())});\nconst d = {json.dumps(d)};\n"
                "console.log(JSON.stringify({ out: Object.keys(d.municipios).map((c) => edarHTML(d, c)), none: edarHTML(d, '08019'), files: FACT_FILES.edar }));\n")
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            got = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        head, end = '<p class="cap m-extra m-edar">🚰 Aguas residuales, fin de 2022: <b>', "</p>"
        self.assertEqual(got["out"][17:], ['<p class="cap m-extra m-edar">🚰 Aguas residuales: la depuradora &lt;i&gt; <b>aún no estaba en servicio</b> en mayo de 2026, según X; desde entonces puede haber cambiado</p>'])
        self.assertEqual(got["out"][11:17], [head + t + end for t in (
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
        self.assertIn("F.edar.municipios[code] ? F.edar.municipios[code].u ? F.edar.municipios[code].u[3] : att('edar') + (F.edar.municipios[code].n ? ' ' + F.edar.meta[/^(08|17|25|43)/.test(code) ? 'aca' : /^(01|20|48)/.test(code) ? 'ura' : /^(03|12|46)/.test(code) ? 'argos' : /^(04|11|14|18|21|23|29|41)/.test(code) ? 'boja' : /^(15|27|32|36)/.test(code) ? 'augas' : /^3[58]/.test(code) ? 'canarias' : 'pigss'] : '') : ''", js)
        self.assertIn('<link rel="modulepreload" href="home/facts.js?v=15">', (WEB / "municipio.html").read_text(encoding="utf-8"))
        self.assertIn("../home/facts.js?v=15'", js)


if __name__ == "__main__":
    unittest.main()
