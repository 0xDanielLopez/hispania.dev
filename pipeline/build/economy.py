"""Cities: the INE functional urban areas (AUF), named and placed on the map.

build() writes the "_cities" interim (id, name, core, x, y, population, counties; sorted by population, descending),
which the map builders read to know which city a municipality belongs to and how its name is spelt, and
data/reference/cities.json (id, name, core, x, y), in git, for the readers that run without interims
(pipeline/scopes.py, tools/gen_live_cities.py, pipeline/check.py). Nothing here is published. The GDP, jobs, CCAA and
national figures of the removed strategy map went on 13-12-2026. Formats: docs/DATA_CONTRACTS.md.

Pure helpers (no I/O) come first so the tests can feed them synthetic data.
"""

from __future__ import annotations

import unicodedata

from ..core.geo import MapProjection
from ..core.store import load_interim, save_interim, write_reference
from .world import ring_area_centroid

REQUIRES = ["_world", "gisco_lau", "ine", "auf"]
PRODUCES = ["_cities", "reference/cities.json"]

CITY_KEYS = ("id", "name", "core", "x", "y", "population", "counties")
REFERENCE_KEYS = ("id", "name", "core", "x", "y")


def _fold(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch)).lower()


def display_name(literal: str) -> str:
    """INE AUF literal -> map name: "AUF de Coruña, A" -> "A Coruña", "AUF de Pamplona/Iruña" -> "Pamplona / Iruña"."""
    name = literal.removeprefix("AUF de ").strip()
    parts = []
    for part in name.split("/"):
        part = part.strip()
        if ", " in part:
            base, article = part.rsplit(", ", 1)
            if len(article) <= 3:
                part = f"{article} {base}"
        parts.append(part)
    return " / ".join(parts)


def named_core(literal: str, by_pop: list, muni: dict) -> str:
    """The member the INE names the area after (e.g. Oviedo, not the more populous Gijón); else the most populous."""
    want = {_fold(p) for p in display_name(literal).split(" / ")}
    for m in by_pop:
        names = {_fold(p) for p in display_name(muni[m]["name"]).split(" / ")}
        if want & names:
            return m
    return by_pop[0]


def population_of(codes, ine_m: dict) -> int:
    return int(sum((ine_m.get(c) or {}).get("pop") or 0 for c in codes))


def core_xy(rings: list, proj: MapProjection) -> tuple[float, float]:
    """Map km of the centroid of the largest projected ring (inset-aware, as world.py projects rings)."""
    projected = [proj.project_ring(r) for r in rings]
    _, x, y = ring_area_centroid(max(projected, key=lambda r: ring_area_centroid(r)[0]))
    return x, y


def city_reference(cities: list[dict]) -> list[dict]:
    """The few city fields read without the interims (pipeline/scopes.py, tools/gen_live_cities.py, check.py), same order."""
    return [{k: c[k] for k in REFERENCE_KEYS} for c in cities]


def build() -> None:
    world = load_interim("_world")
    lau = load_interim("gisco_lau")
    ine_m = load_interim("ine")["municipalities"]
    auf = load_interim("auf")

    proj = MapProjection(**world["projection"])
    index = set(world["counties"])
    muni = {m["code"]: m for m in lau["municipalities"]}
    pop = {c: (ine_m.get(c) or {}).get("pop") or 0 for c in index}

    cities, missing_members = [], []
    for a in auf["cities"]:
        members = [m for m in a["members"] if m in index]
        missing_members += [m for m in a["members"] if m not in index]
        by_pop = sorted(members, key=lambda m: (-pop[m], m))
        name = display_name(a["literal"])
        core = named_core(a["literal"], by_pop, muni)
        x, y = core_xy(muni[core]["rings"], proj)
        cities.append({"id": a["id"], "name": name, "core": core, "x": round(x, 1), "y": round(y, 1),
                       "population": population_of(members, ine_m), "counties": sorted(members)})
    cities.sort(key=lambda c: -c["population"])  # stable: ties keep the AUF order
    save_interim("_cities", {"cities": cities})
    write_reference("cities.json", city_reference(cities))
    print(f"    {len(cities)} cities")
    if missing_members:
        print(f"    {len(missing_members)} AUF members not in the municipality list: {', '.join(missing_members[:8])}")
