"""personajes_inicio.json: a projection of personajes.json (counts instead of the municipality lists), checked on a small synthetic input with placeholder names."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.build import personajes_inicio as pi  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "web"


def person(i):
    return [f"Q{i}", f"Persona de prueba {i}", 1900, 1980, "oficio de prueba", 10 + i, f"Persona_de_prueba_{i}", "01001"]


def full_doc():
    munis = {"01001": [person(i) for i in range(1, 4)], "01002": [person(9)], "02003": [person(i) for i in range(10, 20)]}
    return {
        "meta": {"counts": {"people": 20, "listed_in_municipalities": 14}, "license": "CC0"},
        "munis": munis,
        "provinces": {"01": [person(30)]},
        "ccaa": {"16": [person(31), person(32)]},
        "national": [person(40), person(41)],
    }


class ProjectionTest(unittest.TestCase):
    def test_counts_equal_the_list_lengths_and_aggregates_match(self):
        full = full_doc()
        doc = pi.project(full)
        self.assertEqual({"01001": 3, "01002": 1, "02003": 10}, doc["counts"])
        self.assertEqual(list(full["munis"]), list(doc["counts"]))  # same key order
        self.assertEqual(sum(len(v) for v in full["munis"].values()), sum(doc["counts"].values()))
        self.assertEqual(sum(1 for v in full["munis"].values() if len(v) == 10), sum(1 for n in doc["counts"].values() if n == 10))
        for k in ("meta", "national", "ccaa"):
            self.assertEqual(full[k], doc[k])

    def test_no_name_of_a_municipality_list_survives(self):
        full = full_doc()
        text = json.dumps(pi.project(full), ensure_ascii=False)
        for rows in full["munis"].values():
            for r in rows:
                if r[1] not in json.dumps(full["national"] + full["ccaa"]["16"], ensure_ascii=False):
                    self.assertNotIn(r[1], text)
        self.assertNotIn("munis", pi.project(full))

    def test_projection_is_deterministic(self):
        self.assertEqual(json.dumps(pi.project(full_doc())), json.dumps(pi.project(copy.deepcopy(full_doc()))))

    def test_check_flags_a_stale_file(self):
        full = full_doc()
        doc = pi.project(full)
        self.assertTrue(all(s == "PASS" for s, _ in pi.check_doc(doc, full)))
        full["munis"]["01002"].append(person(50))  # personajes.json moved on, the light file did not
        self.assertIn("FAIL", [s for s, _ in pi.check_doc(doc, full)])
        self.assertIn("FAIL", [s for s, _ in pi.check_doc({**doc, "munis": {}}, full_doc())])
        self.assertEqual("FAIL", pi.check_doc(doc, {"meta": {}})[0][0])

    def test_builder_is_wired_after_the_full_file(self):
        self.assertEqual(["personajes.json"], pi.REQUIRES)
        self.assertEqual(["personajes_inicio.json"], pi.PRODUCES)


class BuiltFileTest(unittest.TestCase):
    def test_built_file_is_small_and_current(self):
        path = WEB / "data" / "personajes_inicio.json"
        if not path.exists():
            self.skipTest("personajes_inicio.json not built")
        self.assertLess(path.stat().st_size, 200_000)
        res = pi.check(WEB / "data")
        self.assertTrue(res and all(s == "PASS" for s, _ in res), res)


if __name__ == "__main__":
    unittest.main()
