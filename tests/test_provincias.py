"""provincias.json (pipeline/build/provincias.py): the dissolve of municipalities into province outlines, holes only where another
province lies in them, shared borders that stay together after simplifying, and the built file against emisiones.json and mapa_municipios.json."""
import copy
import json
import re
import unittest
from pathlib import Path

from pipeline.build import BUILDERS
from pipeline.build import provincias as P

WEB = Path(__file__).resolve().parent.parent / "web"


def sq(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def area(ring):
    n = len(ring)
    return abs(sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1] for i in range(n))) / 2


class Dissolve(unittest.TestCase):
    def test_two_squares_sharing_an_edge_are_one_ring(self):
        rings = P.dissolve([[sq(0, 0, 1, 1)], [sq(1, 0, 2, 1)]])
        self.assertEqual(len(rings), 1)
        self.assertEqual(area(rings[0]), 2)
        self.assertEqual(len(rings[0]), 6)  # the two points of the shared edge stay on the straight sides

    def test_two_far_squares_stay_two_rings(self):
        self.assertEqual(len(P.dissolve([[sq(0, 0, 1, 1)], [sq(5, 5, 6, 6)]])), 2)

    def test_closed_input_rings_are_accepted(self):
        closed = sq(0, 0, 1, 1) + [(0, 0)]
        self.assertEqual(len(P.dissolve([[closed], [sq(1, 0, 2, 1)]])[0]), 6)

    def test_an_enclave_of_another_province_keeps_the_hole(self):
        a = [[sq(0, 0, 3, 3), sq(1, 1, 2, 2)]]  # province A: a square with a square hole
        b = [[sq(1, 1, 2, 2)]]                  # province B fills it
        out = P.province_rings({"A": a, "B": b})
        self.assertEqual(sorted(h for _, h in out["A"]), [False, True])
        self.assertEqual([h for _, h in out["B"]], [False])

    def test_a_hole_of_nobody_goes_away(self):
        out = P.province_rings({"A": [[sq(0, 0, 3, 3), sq(1, 1, 2, 2)]]})
        self.assertEqual([h for _, h in out["A"]], [False])

    def test_a_gap_between_municipalities_of_one_province_goes_away(self):
        ring_a = [[(0, 0), (3, 0), (3, 1), (2, 1), (1, 1), (0, 1)]]
        ring_b = [[(0, 2), (1, 2), (2, 2), (3, 2), (3, 3), (0, 3)]]
        ring_c = [[(0, 1), (1, 1), (1, 2), (0, 2)]]
        ring_d = [[(2, 1), (3, 1), (3, 2), (2, 2)]]
        out = P.province_rings({"A": [ring_a, ring_b, ring_c, ring_d]})  # a 1x1 hole in the middle that nobody fills
        self.assertEqual([h for _, h in out["A"]], [False])

    def test_a_hole_of_water_stays(self):
        x, y = P.WATER[0]
        lagoon = sq(x - .1, y - .1, x + .1, y + .1)
        out = P.province_rings({"A": [[sq(x - 1, y - 1, x + 1, y + 1), lagoon]]})
        self.assertEqual(sorted(h for _, h in out["A"]), [False, True])

    def test_the_pieces_inside_a_hole_that_goes_away_go_with_it(self):
        out = P.province_rings({"A": [[sq(0, 0, 9, 9), sq(1, 1, 8, 8)], [sq(3, 3, 5, 5)]]})
        self.assertEqual([(area(r), h) for r, h in out["A"]], [(81, False)])


class Outlines(unittest.TestCase):
    def two_provinces(self, wobble):
        a = [(0, 0), (1, 0), (1 + wobble, 1), (1, 2), (1 + wobble, 3), (1, 4), (0, 4)]
        b = [(1, 0), (2, 0), (2, 4), (1, 4), (1 + wobble, 3), (1, 2), (1 + wobble, 1)]
        return {"A": [[a]], "B": [[b]]}

    def test_the_shared_border_is_the_same_line_on_both_sides(self):
        for eps, wobble, n in ((0.5, 0.03, 2), (0.01, 0.3, 5)):  # wobble flattened away, and wobble kept
            out = P.outlines(self.two_provinces(wobble), lambda r: [(x * 10, y * 10) for x, y in r], eps=eps)
            ca = {p for p in out["A"][0][0] if 10 <= p[0] <= 14}
            cb = {p for p in out["B"][0][0] if 10 <= p[0] <= 14}
            self.assertEqual(ca, cb, (eps, wobble))
            self.assertEqual(len(ca), n)

    def test_the_shared_border_agrees_when_the_rings_start_at_other_points(self):
        provs = self.two_provinces(0.3)
        provs["B"] = [[provs["B"][0][0][3:] + provs["B"][0][0][:3]]]  # same ring, another start
        out = P.outlines(provs, lambda r: [(x * 10, y * 10) for x, y in r], eps=0.01)
        self.assertEqual({p for p in out["A"][0][0] if 10 <= p[0] <= 14}, {p for p in out["B"][0][0] if 10 <= p[0] <= 14})

    def test_holes_run_the_other_way_and_the_label_is_outside_them(self):
        provs = {"A": [[sq(0, 0, 30, 30), sq(10, 10, 20, 20)]], "B": [[sq(10, 10, 20, 20)]]}
        out = P.outlines(provs, lambda r: r, eps=0.1)
        (outer, o), (hole, h) = out["A"]
        self.assertEqual((o, h), (False, True))
        sgn = lambda r: sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r)))
        self.assertGreater(sgn(outer) * sgn(hole), -1e9)
        self.assertLess(sgn(outer) * sgn(hole), 0)
        x, y = P.label_point(out["A"])
        self.assertTrue(P.inside((x, y), outer))
        self.assertFalse(P.inside((x, y), hole))

    def test_small_secondary_rings_go_and_the_main_one_stays(self):
        provs = {"A": [[sq(0, 0, 20, 20)], [sq(30, 30, 31, 31)], [sq(40, 40, 50, 50)]]}
        out = P.outlines(provs, lambda r: r, eps=0.1, min_part=2.0)
        self.assertEqual(len(out["A"]), 2)  # the 1 x 1 speck is gone, the 10 x 10 island stays
        tiny = P.outlines({"A": [[sq(0, 0, 1, 1)]]}, lambda r: r, eps=0.1, min_part=2.0)
        self.assertEqual(len(tiny["A"]), 1)

    def test_label_point_of_a_c_shape_is_inside(self):
        c = [(0, 0), (30, 0), (30, 10), (10, 10), (10, 20), (30, 20), (30, 30), (0, 30)]
        x, y = P.label_point([(c, False)])
        self.assertTrue(P.inside((x, y), c))

    def test_path_is_absolute_moves_one_subpath_per_ring(self):
        self.assertEqual(P.path_d([([(1, 2), (3, 4), (5, 0)], False), ([(0, 0), (1, 0), (1, 1)], True)]), "M1 2 L3 4 L5 0 ZM0 0 L1 0 L1 1 Z")


class Project(unittest.TestCase):
    MAPA = {"shapes": {"w": 1000, "h": 900, "munis": {c + "001": "M0 0 L10 0 L10 10 L0 10 Z" for c in ("01", "39", "51")}},
            "munis": {"rows": [["01001", "a", "01"], ["39001", "c", "39"], ["51001", "z", "51"]]},
            "provinces": [{"code": "01", "name": "A", "ccaa": "16", "ccaa_name": "X", "population": 5},
                          {"code": "39", "name": "C", "ccaa": "06", "ccaa_name": "Y", "population": 6},
                          {"code": "51", "name": "Ceuta", "ccaa": "18", "ccaa_name": "Z", "population": 7}]}
    EMI = {"year": 2024, "meta": {"attribution": "Fuente: PRTR", "min_complexes": 3},
           "provincias": {"01": {"c": 9, "r": 8, "air": {"co2": 100, "ch4": 5, "co": 3, "sox": 2, "nox": 7}, "water": {"n": 1}},
                          "39": {"c": 4, "r": 1, "water": {"n": 1}}}, "nation": {"c": 15}}
    PRTR = {"provinces": {"01": {"complexes": 9, "sectors": {"1": 5, "7": 4}}, "39": {"complexes": 4, "sectors": {"2": 3, "7": 1}}},
            "nation": {"complexes": 15, "farms": {"pigs": 3, "birds": 2}},
            "water_direct": {n: {"complexes": 30, **{w: {t: {"kg": k * 1000, "n": 3} for t in ("sea", "river")} for w, k in (("edar", 9), ("fish", 2), ("rest", 1))}}
                             for n in ("Nitrógeno total", "Fósforo total")},
            "history": {"2022": {"01": {P.PAST_KEYS["co2"]: {"kg": 2_500, "n": 3}, P.PAST_KEYS["nox"]: {"kg": 9_000, "n": 2}}, "39": {P.PAST_KEYS["co2"]: {"kg": 80_000, "n": 2}}},
                        "2023": {"01": {P.PAST_KEYS["co2"]: {"kg": 90_400, "n": 5}, P.PAST_KEYS["nox"]: {"kg": 300, "n": 4}}}}}
    OUT = {c: [([(0, 0), (10, 0), (10, 10), (0, 10)], False)] for c in ("01", "39", "51")}

    def test_figures_are_copied_and_absent_where_absent(self):
        doc = P.project(self.OUT, self.EMI, self.MAPA, self.PRTR)
        rows = {r["code"]: r for r in doc["provinces"]}
        self.assertEqual(rows["01"]["air"], {"co2": 100, "ch4": 5, "nox": 7})  # only the four pollutants, no nh3 invented
        self.assertEqual((rows["01"]["c"], rows["01"]["r"]), (9, 8))
        self.assertNotIn("air", rows["39"])
        self.assertNotIn("water", rows["01"])
        self.assertTrue({"c", "r", "air"}.isdisjoint(rows["51"]))
        self.assertEqual(rows["51"]["name"], "Ceuta")

    def test_years_never_show_one_or_two_complexes_and_end_in_the_published_figure(self):
        doc = P.project(self.OUT, self.EMI, self.MAPA, self.PRTR)
        rows = {r["code"]: r for r in doc["provinces"]}
        self.assertEqual(doc["years"], [2022, 2023, 2024])
        self.assertEqual(rows["01"]["h"], {"co2": [3, 90, 100], "nox": [None, None, 7]})  # 2 complexes; then 0.3 t
        self.assertNotIn("h", rows["39"])  # two complexes and nothing else
        self.assertNotIn("h", rows["51"])
        ok = lambda d: [s for s, m in P.check_doc(d, self.EMI, self.MAPA) if "CO2 and NOx of every year" in m]
        self.assertEqual(ok(doc), ["PASS"])
        doc["provinces"][0]["h"]["co2"][-1] = 101
        self.assertEqual(ok(doc), ["FAIL"])

    def test_water_is_national_and_from_three_complexes_or_more(self):
        self.assertEqual(P.project(self.OUT, self.EMI, self.MAPA, self.PRTR)["water"]["n"], {"c": 30, "t": 24, "edar": [9, 9], "fish": [2, 2], "rest": [1, 1]})
        w = copy.deepcopy(self.PRTR["water_direct"])
        w["Fósforo total"]["fish"]["river"]["n"] = 2
        with self.assertRaises(ValueError):
            P.water_totals(w)

    def test_farm_counts_never_show_one_or_two_complexes(self):
        doc = P.project(self.OUT, self.EMI, self.MAPA, self.PRTR)
        rows = {r["code"]: r for r in doc["provinces"]}
        self.assertEqual(rows["01"]["g"], 4)
        self.assertNotIn("g", rows["39"])  # one farm
        self.assertNotIn("g", rows["51"])  # not in emisiones.json
        self.assertEqual(doc["farms"], {"n": 5, "c": 15, "pigs": 3, "birds": 2, "fish": 0})
        self.assertEqual([P.farm_count({"complexes": c, "sectors": {"7": g} if g else {}}) for c, g in ((9, 0), (9, 2), (9, 3), (9, 7), (9, 9))], [0, None, 3, None, 9])
        self.assertTrue(any(s == "FAIL" and "farms outside the counts: 1" in m for s, m in P.check_doc(doc, self.EMI, self.MAPA)))
        with self.assertRaises(ValueError):
            P.farm_totals({"complexes": 3, "farms": {"other": 3}})

    def test_check_passes_on_its_own_document_and_fails_when_a_figure_moves(self):
        mapa = copy.deepcopy(self.MAPA)
        doc = P.project(self.OUT, self.EMI, mapa, {**self.PRTR, "nation": {"complexes": 15, "farms": {"pigs": 4}}})
        fails = [m for s, m in P.check_doc(doc, self.EMI, mapa) if s == "FAIL"]
        self.assertEqual(len(fails), 1, fails)  # only "52 provinces": this toy has 3
        doc["provinces"][0]["air"]["co2"] += 1
        self.assertTrue(any("c, r and air" in m for s, m in P.check_doc(doc, self.EMI, mapa) if s == "FAIL"))


class BuiltFile(unittest.TestCase):
    def test_built_file_matches_its_sources_and_is_small(self):
        path = WEB / "data" / "provincias.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        emi = json.loads((WEB / "data" / "emisiones.json").read_text(encoding="utf-8"))
        mapa = json.loads((WEB / "data" / "mapa_municipios.json").read_text(encoding="utf-8"))
        bad = [(s, m) for s, m in P.check_doc(doc, emi, mapa, size=path.stat().st_size) if s != "PASS"]
        self.assertEqual(bad, [])
        rows = {r["code"]: r for r in doc["provinces"]}
        self.assertEqual(len(rows), 52)
        self.assertNotIn("air", rows["39"])  # Cantabria
        self.assertTrue({"c", "r", "air"}.isdisjoint(rows["51"]) and {"c", "r", "air"}.isdisjoint(rows["52"]))
        self.assertEqual(doc["years"], [2019, 2020, 2021, 2022, 2023, 2024])
        self.assertEqual(rows["22"]["h"]["co2"], [372391, 237270, 364578, 245368, 240248, 212854])  # Huesca, files of 22-12-2026
        self.assertEqual([c for c, r in rows.items() if None in r.get("h", {}).get("co2", [None])], ["32", "39", "51", "52"])  # Ourense without 2022; Cantabria without 2021 and 2024
        self.assertEqual([c for c, r in rows.items() if None in r.get("h", {}).get("nox", [None])], ["39", "51", "52"])
        self.assertEqual(doc["water"]["n"], {"c": 500, "t": 57165, "edar": [29514, 16967], "fish": [5392, 1021], "rest": [3156, 1115]})
        self.assertEqual(doc["water"]["p"]["t"], 4886)  # the sum of the rounded cells is 4,887
        self.assertEqual(rows["22"]["g"], 710)  # Huesca, register of 21-12-2026
        self.assertEqual([c for c, r in rows.items() if "c" in r and "g" not in r], ["07", "33", "39"])  # one farm each
        self.assertEqual(rows["01"]["d"].count("M"), 2)  # Araba/Álava with Treviño's hole
        self.assertTrue(all(re.match(r"^M-?\d", r["d"]) for r in rows.values()))
        self.assertLess(path.stat().st_size, 130_000)


    def test_check_fails_when_an_outline_is_not_that_of_its_municipalities(self):
        doc, emi, mapa = (json.loads((WEB / "data" / f).read_text(encoding="utf-8")) for f in ("provincias.json", "emisiones.json", "mapa_municipios.json"))
        self.assertNotIn("FAIL", [s for s, _ in P.check_doc(doc, emi, mapa)])
        madrid = next(r for r in doc["provinces"] if r["code"] == "28")
        x, y = madrid["x"], madrid["y"]
        madrid["d"] = f"M{x - 3} {y - 3} L{x + 3} {y - 3} L{x} {y + 5} Z"
        self.assertEqual([m for s, m in P.check_doc(doc, emi, mapa) if s == "FAIL" and "area" not in m], [])
        self.assertTrue(any(s == "FAIL" and "28 -" in m for s, m in P.check_doc(doc, emi, mapa)))

    def test_neighbours_share_their_border_and_the_mar_menor_is_water(self):
        rows = json.loads((WEB / "data" / "provincias.json").read_text(encoding="utf-8"))["provinces"]
        seen: dict = {}
        for r in rows:
            for pt in set(P._numbers(r["d"])):
                seen.setdefault(pt, set()).add(r["code"])
        self.assertGreater(sum(len(v) > 1 for v in seen.values()), 3850)  # 3,932 with the arcs; 3,765 when each side simplifies on its own
        murcia = next(r for r in rows if r["code"] == "30")
        self.assertEqual(murcia["d"].count("M"), 2)


class Registered(unittest.TestCase):
    def test_builder_is_discovered_and_runs_after_its_inputs(self):
        names = list(BUILDERS)
        self.assertIn("provincias", names)
        for dep in ("emisiones", "mapa_municipios"):
            self.assertLess(names.index(dep), names.index("provincias"))
        self.assertEqual(P.PRODUCES, ["provincias.json"])


if __name__ == "__main__":
    unittest.main()
