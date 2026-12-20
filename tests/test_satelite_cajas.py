"""satelite/cajas.json (pipeline/build/satelite_cajas.py): the box of each municipality for the satellite page, and the page reading
it instead of parsing municipios_geo.json on its main thread."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from pipeline.build import satelite_cajas as C

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "satelite" / "satelite.js").read_text(encoding="utf-8")


def sq(x, y, d):
    return [[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]


class Box(unittest.TestCase):
    def test_polygon(self):
        self.assertEqual(C.box({"type": "Polygon", "coordinates": [sq(-3.0, 40.0, 0.1), sq(-2.99, 40.01, 0.01)]}), [-3.0, 40.0, -2.9, 40.1])  # holes are not read

    def test_far_island_left_out_near_part_kept(self):
        main, near, far = sq(-3.0, 40.0, 0.2), sq(-2.7, 40.05, 0.02), sq(-1.0, 40.0, 0.05)  # near: about 8 km away; far: about 150 km
        b = C.box({"type": "MultiPolygon", "coordinates": [[near], [main], [far]]})
        self.assertEqual(b, [-3.0, 40.0, -2.68, 40.2])

    def test_first_of_equal_parts_is_the_main_one(self):
        a, b = sq(-3.0, 40.0, 0.1), sq(0.0, 40.0, 0.1)  # same size, far apart: the first wins, as Array.reduce with '>'
        self.assertEqual(C.box({"type": "MultiPolygon", "coordinates": [[a], [b]]}), [-3.0, 40.0, -2.9, 40.1])


class Files(unittest.TestCase):
    def test_real_file_equals_the_outlines(self):
        res = C.check(WEB / "data")
        self.assertFalse([m for lvl, m in res if lvl == "FAIL"], res)
        self.assertTrue([m for lvl, m in res if lvl == "PASS" and "equal to the boxes" in m], res)
        d = json.loads((WEB / "data" / "satelite" / "cajas.json").read_text(encoding="utf-8"))["cajas"]
        self.assertEqual(len(d), 8132)

    def test_check_finds_a_stale_box(self):
        geo = {"type": "FeatureCollection", "features": [{"type": "Feature", "id": 41091, "properties": {"c": "41091"},
                                                          "geometry": {"type": "Polygon", "coordinates": [sq(-6.0, 37.3, 0.1)]}}]}
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "municipios_geo.json").write_text(json.dumps(geo), encoding="utf-8")
            (t / "satelite").mkdir()
            doc = C.build_doc(geo)
            (t / "satelite" / "cajas.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertFalse([m for lvl, m in C.check(t) if lvl == "FAIL"])
            doc["cajas"]["41091"][0] -= 0.5
            (t / "satelite" / "cajas.json").write_text(json.dumps(doc), encoding="utf-8")
            self.assertTrue([m for lvl, m in C.check(t) if lvl == "FAIL" and "rebuild satelite_cajas" in m])


class Page(unittest.TestCase):
    def test_outlines_go_to_the_worker_by_url(self):
        self.assertIn("map.getSource('m').setData(GEO);", JS)  # a URL: MapLibre's worker fetches and parses it
        self.assertNotIn("fetch(GEO)", JS)  # never parsed on the page's main thread
        self.assertNotIn("function bbox(", JS)
        self.assertIn("fetch(SAT('cajas.json'))", JS)
        self.assertIn("S.boxes.set(c, [[b[0], b[1]], [b[2], b[3]]])", JS)
        self.assertIn("if (ev && ev.sourceId === 'm') { state(GEO_DOWN); return; }", JS)  # outlines that fail to load say so
        self.assertRegex((WEB / "satelite.html").read_text(encoding="utf-8"), r'src="satelite/satelite\.js\?v=6"')
        self.assertIn("satelite/cajas.json", C.PRODUCES)


if __name__ == "__main__":
    unittest.main()
