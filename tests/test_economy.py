"""pipeline.build.economy on synthetic data: city names, core municipality, population and what the builder writes.

Since 13-12-2026 economy only builds the city list (the strategy map's GDP, jobs, CCAA and national figures are gone)."""

import unittest

from pipeline.build import BUILDERS, economy


class Names(unittest.TestCase):
    def test_display_name(self):
        self.assertEqual(economy.display_name("AUF de Coruña, A"), "A Coruña")
        self.assertEqual(economy.display_name("AUF de Pamplona/Iruña"), "Pamplona / Iruña")
        self.assertEqual(economy.display_name("AUF de Madrid"), "Madrid")

    def test_named_core_prefers_the_named_member(self):
        muni = {"33044": {"name": "Oviedo"}, "33024": {"name": "Gijón"}}
        self.assertEqual(economy.named_core("AUF de Oviedo", ["33024", "33044"], muni), "33044")
        self.assertEqual(economy.named_core("AUF de Nadie", ["33024", "33044"], muni), "33024")


class Numbers(unittest.TestCase):
    def test_population(self):
        ine = {"a": {"pop": 110}, "b": {"pop": 300}, "c": {"pop": None}}
        self.assertEqual(economy.population_of(["a", "b", "c", "x"], ine), 410)

    def test_reference_is_the_projection(self):
        city = {"id": "ES001F", "name": "Madrid", "core": "28079", "x": 1.0, "y": 2.0, "population": 5, "counties": ["28079"]}
        self.assertEqual(economy.city_reference([city]), [{"id": "ES001F", "name": "Madrid", "core": "28079", "x": 1.0, "y": 2.0}])


class Outputs(unittest.TestCase):
    def test_only_the_city_list(self):
        self.assertEqual(economy.PRODUCES, ["_cities", "reference/cities.json"])
        self.assertEqual(economy.REQUIRES, ["_world", "gisco_lau", "ine", "auf"])
        self.assertEqual(economy.CITY_KEYS, ("id", "name", "core", "x", "y", "population", "counties"))

    def test_no_strategy_map_definitions_left(self):
        for name in ("YIELDS", "RANK_KEYS", "PEERS", "yields_of", "add_ranks", "add_peers", "footprints", "impute_gdp",
                     "aggregate", "region_record", "assign_cells", "growth_of", "income_of", "land_of", "ATTRIBUTION"):
            self.assertFalse(hasattr(economy, name), name)


class Registry(unittest.TestCase):
    def test_registered_and_ordered(self):
        self.assertIn("economy", BUILDERS)
        self.assertNotIn("base", BUILDERS)
        names = list(BUILDERS)
        self.assertLess(names.index("world"), names.index("economy"))


if __name__ == "__main__":
    unittest.main()
