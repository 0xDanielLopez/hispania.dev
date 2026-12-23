"""Gauging stations (MITECO Anuario de aforos): parse rules on 3 verbatim features of the WFS GeoJSON, aforos.json builder and checks, the committed file, front-page wiring."""
import json
import re
import subprocess
import unittest
from pathlib import Path

from pipeline.build import aforos as build
from pipeline.sources import miterd_aforos as src

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
SPRITE = (ROOT / "web" / "icons" / "lucide-sprite.svg").read_text(encoding="utf-8")

# 3 features copied verbatim from the WFS answer: an active river station, an active reservoir with a messy province ("... / code"), a BAJA one
FEATURES = json.loads(r'''[{"type":"Feature","id":"Estaciones_Aforos.36222","geometry":{"type":"Point","coordinates":[-7.3345,43.4785]},"geometry_name":"shape","properties":{"organismo_cuenca_visor":"Augas de Galicia - Xunta de Galicia","nom_anuario":"MASMA","cod_hidro":1431,"cod_saih":"","cod_saica":null,"situacion_estacion":"RÍO","cod_situacion_estacion":"4","rio":"MASMA","estado":"ALTA","ano_inicio_medidas":1970,"ano_fin_medidas":null,"coord_utmx_h30_etrs89":149439,"coord_utmy_h30_etrs89":4823089,"termino_municipal":"MONDOÑEDO","provincia":"LUGO","hoja_1_50000":"MONDOÑEDO (24)","sistema_explo":"Río Masma","cuenca_recep":145.27,"cod_dma":"","cota_z":46,"num_cuenca":"1246","tipo_estacion":"Sección delimitada por puente","regimen_rio":"","long_rc":"","anch_rc":"","escala_rc":"SI","tipo_esc_rc":"","pasarela_rc":"","vertedero_rc":"","tipo_vert_rc":"","caseta_rc":"Sí","tipo_caseta_rc":"Armario","propietario":"","volumen_e":null,"nmn_e":null,"evaporimetro_tanque":null,"evaporimetro_piche":null,"termometro":null,"pluviometro":null,"psicometro":null,"anemometro":null,"localizacion":null,"cod_masa_agua":"","cuenca_total":291.34,"sensor_1":"RADAR","transm_1":"","fotografia":"FR1431.jpg","seccion":"N.D.jpg","plano":"N.D.jpg","coord_utmx":"149439","coord_utmy":"4823089","cod_demar":14,"gdb_geomattr_data":null},"bbox":[-7.3345,43.4785,-7.3345,43.4785]},{"type":"Feature","id":"Estaciones_Aforos.37031","geometry":{"type":"Point","coordinates":[-5.9802,39.1892]},"geometry_name":"shape","properties":{"organismo_cuenca_visor":"C.H. GUADIANA","nom_anuario":"BÚRDALO","cod_hidro":4186,"cod_saih":"E2-34","cod_saica":"","situacion_estacion":"EMBALSE","cod_situacion_estacion":"2","rio":"","estado":"ALTA","ano_inicio_medidas":null,"ano_fin_medidas":null,"coord_utmx_h30_etrs89":242608,"coord_utmy_h30_etrs89":4342001,"termino_municipal":"","provincia":"CÁCERES / 10037","hoja_1_50000":"","sistema_explo":"","cuenca_recep":null,"cod_dma":"","cota_z":null,"num_cuenca":null,"tipo_estacion":null,"regimen_rio":null,"long_rc":null,"anch_rc":null,"escala_rc":null,"tipo_esc_rc":null,"pasarela_rc":null,"vertedero_rc":null,"tipo_vert_rc":null,"caseta_rc":null,"tipo_caseta_rc":null,"propietario":"","volumen_e":"","nmn_e":null,"evaporimetro_tanque":null,"evaporimetro_piche":null,"termometro":null,"pluviometro":null,"psicometro":null,"anemometro":null,"localizacion":null,"cod_masa_agua":"","cuenca_total":null,"sensor_1":null,"transm_1":null,"fotografia":"FE4186.jpg","seccion":"SE4186.jpg","plano":"PE4186.jpg","coord_utmx":"242608","coord_utmy":"4342001","cod_demar":40,"gdb_geomattr_data":null},"bbox":[-5.9802,39.1892,-5.9802,39.1892]},{"type":"Feature","id":"Estaciones_Aforos.36233","geometry":{"type":"Point","coordinates":[-8.0025,43.3948]},"geometry_name":"shape","properties":{"organismo_cuenca_visor":"Augas de Galicia - Xunta de Galicia","nom_anuario":"CAPELA","cod_hidro":1456,"cod_saih":"","cod_saica":null,"situacion_estacion":"RÍO","cod_situacion_estacion":"4","rio":"EUME","estado":"BAJA","ano_inicio_medidas":1952,"ano_fin_medidas":1958,"coord_utmx_h30_etrs89":94842,"coord_utmy_h30_etrs89":4816829,"termino_municipal":"AS PONTES DE GARCÍA RODRÍGUEZ","provincia":"A CORUÑA","hoja_1_50000":"PONTEDEUME (22)","sistema_explo":"","cuenca_recep":400,"cod_dma":"","cota_z":null,"num_cuenca":"1272","tipo_estacion":"","regimen_rio":"","long_rc":"","anch_rc":"","escala_rc":"","tipo_esc_rc":"","pasarela_rc":"","vertedero_rc":"","tipo_vert_rc":"","caseta_rc":"","tipo_caseta_rc":"","propietario":"","volumen_e":null,"nmn_e":null,"evaporimetro_tanque":null,"evaporimetro_piche":null,"termometro":null,"pluviometro":null,"psicometro":null,"anemometro":null,"localizacion":null,"cod_masa_agua":"","cuenca_total":471,"sensor_1":"","transm_1":"","fotografia":"N.D.jpg","seccion":"N.D.jpg","plano":"N.D.jpg","coord_utmx":"94842","coord_utmy":"4816829","cod_demar":14,"gdb_geomattr_data":null},"bbox":[-8.0025,43.3948,-8.0025,43.3948]}]''')


class ParseTest(unittest.TestCase):
    def test_only_active_stations_with_the_wanted_fields(self):
        items, drop = src.parse(FEATURES)
        self.assertEqual(len(items), 2)
        self.assertEqual(drop, {"source_rows": 3, "baja": 1, "outside_spain": 0})
        by = {i[0]: i for i in items}
        masma = by[1431]
        self.assertEqual(masma, [1431, "Masma", -7.3345, 43.4785, 0, 1970, "Augas de Galicia - Xunta de Galicia", "Mondoñedo", "Lugo", "Masma"])
        for i in items:
            self.assertEqual(len(i), 10)
            self.assertTrue(i[1].strip())
            self.assertNotIn("/", i[8] or "")

    def test_nothing_else_of_the_source_is_kept(self):
        blob = json.dumps(src.parse(FEATURES)[0], ensure_ascii=False)
        for key in ("propietario", "FR1431.jpg", "coord_utm", "sensor"):
            self.assertNotIn(key, blob)

    def test_basin_and_province_cleaning(self):
        self.assertEqual(src.basin("C.H. Segura"), "C.H. SEGURA")
        self.assertEqual(src.basin("C.H. SEGURA"), "C.H. SEGURA")
        self.assertEqual(src.basin("Augas de Galicia - Xunta de Galicia"), "Augas de Galicia - Xunta de Galicia")
        self.assertEqual(src.province("BADAJOZ / 6015"), "Badajoz")
        self.assertEqual(src.province("JAÉN, PROVINCIA / 23"), "Jaén")
        self.assertEqual(src.province("Lérida"), "Lérida")
        self.assertIsNone(src.province("D:\\Imagenes\\FE9884.jpg"))
        self.assertIsNone(src.province(""))

    def test_unknown_kind_and_outside_box(self):
        bad = json.loads(json.dumps(FEATURES[0]))
        bad["properties"]["situacion_estacion"] = "OTRA"
        with self.assertRaises(ValueError):
            src.parse([bad])
        far = json.loads(json.dumps(FEATURES[0]))
        far["geometry"]["coordinates"] = [30.0, 40.0]
        self.assertEqual(src.parse([far]), ([], {"source_rows": 1, "baja": 0, "outside_spain": 1}))


class BuildTest(unittest.TestCase):
    def doc(self):
        items, drop = src.parse(FEATURES)
        return build.build_doc({"date": "2026-12-12", "dropped": drop, "items": items})

    def test_builder_output(self):
        d = self.doc()
        self.assertEqual(d["kinds"], ["rio", "embalse", "conduccion", "evaporimetrica"])
        self.assertEqual(d["meta"]["counts"]["total"], 2)
        self.assertEqual(d["meta"]["counts"]["not_active"], 1)
        self.assertIn("Anuario de aforos", d["meta"]["attribution"])
        self.assertIn(d["basins"][d["items"][0][6]], d["basins"])

    def test_check_doc_flags_problems(self):
        d = self.doc()
        # only 2 stations: the range check must fail, everything else passes
        res = build.check_doc(d, 1000, 2)
        self.assertEqual([m for lv, m in res if lv == "FAIL"][0][:2], "2 ")
        d["items"][0][1] = " "
        self.assertTrue(any(lv == "FAIL" for lv, _ in build.check_doc(d, 1000, 2)))

    def test_committed_file(self):
        d = json.loads((ROOT / "web" / "data" / "aforos.json").read_text(encoding="utf-8"))
        res = build.check_doc(d, (ROOT / "web" / "data" / "aforos.json").stat().st_size)
        self.assertEqual([m for lv, m in res if lv != "PASS"], [])
        self.assertNotIn("\u2014", json.dumps(d, ensure_ascii=False))
        for k in ("propietario", "fotografia"):
            self.assertNotIn(k, json.dumps(d))


class WiringTest(unittest.TestCase):
    def test_state_keys_defs_and_dispatch(self):
        for needle in ("gauges: false", "'bano', 'edar', 'gauges', 'reservoirs', 'quakes'", "gauges: ['📏', 'Estaciones de aforo', '']",
                       "else if (k === 'gauges') { if (on !== st.layers.gauges) setGauges(on); }", "else if (k === 'gauges') setGauges(on);",
                       "drawGauges();", "gaugesAttr(), reservoirsAttr(), quakesAttr()", "st.layers.gauges ? gaugesAttr() : ''",
                       "const gg = gaugeAt(px, py); if (gg) return gaugeTip(gg);", "areaLoad(GA, 'aforos.json'", "layerFailed('gauges')", "k === 'gauges' ? hasTrains() : k === 'fuel'"):
            self.assertIn(needle, JS)
        self.assertNotIn("\u2014", JS)

    def test_loaded_only_when_turned_on_and_credit_while_on(self):
        self.assertEqual(JS.count("gaugesLoad()"), 1)
        self.assertIsNotNone(re.search(r"function gaugesAttr\(\) \{\n  if \(!st\.layers\.gauges \|\| SC\.on\) return '';", JS))

    def test_group_icon_and_unique_symbol(self):
        self.assertIn("['Agua', ['bano', 'edar', 'gauges', 'reservoirs']]", JS)
        self.assertIn("gauges: ['radio', '#9b6a3c']", JS)
        self.assertIn('<symbol id="i-radio"', SPRITE)
        icons = re.search(r"const LAYER_ICON = \{(.*?)\};", JS).group(1)
        self.assertEqual(len(re.findall(r"'radio'", icons)), 1)
        self.assertEqual(len(re.findall(r"#9b6a3c", icons)), 1)

    def test_tooltip_strings(self):
        for needle in ("embalse: 'Embalse'", "conduccion: 'Conducción (canal)'", "evaporimetrica: 'Estación evaporimétrica'", "`<span>Río ${esc(it.rv)}</span>`", "Mide desde ${it.yr}"):
            self.assertIn(needle, JS)
        for field in ("it.n", "it.rv", "it.b", "it.m", "it.pv"):
            self.assertIn("esc(" + field + ")", JS)

    def test_credit_says_which_basins_are_missing(self):
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        self.assertIn("no tiene las cuencas internas de Cataluña, Andalucía y el País Vasco, ni Baleares ni Canarias.'", js)
        self.assertIn("+ ' ' + GAUGE_SCOPE;", js)

    def test_row_mapper_never_overwrites_the_point_position(self):
        # review 12-12: areaLoad spreads mk() over {x, y}; a year under the key `y` drew every station on the top edge
        js = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
        line = next(l for l in js.splitlines() if l.startswith("const gaugesLoad = "))
        self.assertIsNone(re.search(r"[{,]\s*[xy]\s*:", line), line)

    def test_home_js_parses_as_a_module(self):
        # review 12-12: a second `const ga` in pointTipAt (gdacs already used it) stopped the whole map with a SyntaxError
        r = subprocess.run(["node", "--input-type=module", "--check"], input=(ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8"), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[:500])

    def test_versions(self):
        self.assertIn("home/home.js?v=111&d=72", HTML)
        self.assertIn("home/home.css?v=66", HTML)


if __name__ == "__main__":
    unittest.main()
