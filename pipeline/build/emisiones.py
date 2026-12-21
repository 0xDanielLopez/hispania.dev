"""emisiones.json: what the industrial and livestock complexes of the PRTR-España register released in the newest year, per municipality,
province and Spain, for the municipality page.

* `municipios`: {INE code: {c: complexes in the register, r: those that reported that year, air: {key: tonnes a year}, water: {key: tonnes}}}.
  Only municipalities with 3 or more complexes: many complexes are farms of natural persons, so a municipality with 1 or 2 is never shown on its
  own (its figures only count in its province). `provincias` (all complexes of the province, joined to a municipality or not) and `nation` have
  the same shape.
* `pocos`: sorted INE codes of the municipalities with 1 or 2 complexes (codes only, no counts or figures), so the page can say that their
  figures only go into the total of their province. A municipality with no complex is in neither list.
* Subtraction: a province figure minus the published figures of its municipalities, and Spain minus the provinces, must also come
  from 0 or 3+ complexes; when not, the smallest municipal figure (or the Spain figure) goes out (`suppress`). The same for the
  counts: when 1 or 2 complexes are left outside the published municipalities, the province has no `r`. A province with fewer
  than 3 complexes (Ceuta, Melilla) is not in the file.
* A pollutant appears only when 3 or more complexes reported it (`meta.min_complexes`); tonnes are whole numbers and a figure under 0.5 t is left
  out. Absent = not reported or too few complexes, never 0. Soil and the pollutants outside the fixed list below stay out of the file.
No complex, owner, address or postcode: counts and totals only.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web

REQUIRES = ["prtr"]
PRODUCES = ["emisiones.json"]

MIN_COMPLEXES = 3
MIN_TOWNS, MAX_TOWNS = 900, 1300  # municipalities with 3 or more complexes (1,041 on 21-12-2026)
MAX_PROVINCES = 52
# key -> (name of the register, how a reader says it), per medium. Keys are short and ASCII.
AIR = {
    "co2": ("Dióxido de carbono (CO2)", "CO2"),
    "ch4": ("Metano (CH4)", "metano"),
    "co": ("Monóxido de carbono (CO)", "monóxido de carbono"),
    "nox": ("Óxidos de nitrógeno (NOx/NO2)", "óxidos de nitrógeno"),
    "sox": ("Óxidos de azufre (SOx/SO2)", "óxidos de azufre"),
    "nh3": ("Amoniaco (NH3)", "amoniaco"),
    "n2o": ("Óxido nitroso (N2O)", "óxido nitroso"),
    "pm10": ("Partículas (PM10)", "partículas PM10"),
    "covnm": ("Compuestos orgánicos volátiles distintos del metano (COVNM)", "compuestos orgánicos volátiles"),
}
WATER = {
    "n": ("Nitrógeno total", "nitrógeno total"),
    "p": ("Fósforo total", "fósforo total"),
    "dqo": ("DQO", "demanda química de oxígeno"),
    "cot": ("Carbono orgánico total (COT)", "carbono orgánico total"),
    "cl": ("Cloruros (como Cl total)", "cloruros"),
}
MEDIA = {"air": AIR, "water": WATER}


def _area(a: dict) -> dict:
    """One area as the web file carries it: counts, then tonnes per medium and key, only from MIN_COMPLEXES complexes."""
    out: dict = {"c": a["complexes"], "r": a["reporting"]}
    for med, keys in MEDIA.items():
        cells = {}
        for key, (name, _) in keys.items():
            cell = (a["releases"].get(med) or {}).get(name)
            tonnes = int(cell["kg"] / 1000 + 0.5) if cell else 0  # whole tonnes, half up (not banker's rounding)
            if cell and cell["n"] >= MIN_COMPLEXES and tonnes >= 1:  # under 0.5 t is left out
                cells[key] = tonnes
        if cells:
            out[med] = cells
    return out


def _n(area: dict | None, med: str, key: str) -> int:
    """How many complexes of the interim area reported this pollutant (0 if none)."""
    cell = ((area or {}).get("releases", {}).get(med) or {}).get(MEDIA[med][key][0])
    return cell["n"] if cell else 0


def remainders(p: dict, towns: dict, provs: dict, nation: dict) -> list[tuple[str, str, str, int]]:
    """Complexes behind what a reader gets by subtraction: a province figure minus the published figures of its municipalities,
    and the nation figure minus the published province figures. Each must be 0 or come from MIN_COMPLEXES complexes or more,
    or the difference is the figure of 1 or 2 complexes. Returns (area, medium, key, complexes) for every one that is not."""
    out = []
    for pc, pa in provs.items():
        for med, key, _ in _figures(pa):
            pub = sum(_n(p["municipalities"].get(m), med, key) for m, t in towns.items() if m[:2] == pc and key in (t.get(med) or {}))
            rest = _n(p["provinces"].get(pc), med, key) - pub
            if 0 < rest < MIN_COMPLEXES:
                out.append((pc, med, key, rest))
    for med, key, _ in _figures(nation):
        # the nearest published level under Spain: the province, or the municipalities of a province with no figure
        pub = sum(_n(p["provinces"].get(pc), med, key) if key in (provs.get(pc, {}).get(med) or {})
                  else sum(_n(p["municipalities"].get(m), med, key) for m, t in towns.items() if m[:2] == pc and key in (t.get(med) or {}))
                  for pc in p["provinces"])
        rest = _n(p["nation"], med, key) - pub
        if 0 < rest < MIN_COMPLEXES:
            out.append(("nation", med, key, rest))
    return out


def count_rests(towns: dict, provs: dict, nation: dict) -> list[tuple[str, int]]:
    """Complexes of a province outside its published municipalities (and of Spain outside its published provinces): when 1 or 2,
    the reporting count `r` minus the published ones says whether those 1 or 2 complexes reported, so that `r` must not be there."""
    out = []
    for pc, pa in provs.items():
        rest = pa["c"] - sum(t["c"] for m, t in towns.items() if m[:2] == pc)
        if 0 < rest < MIN_COMPLEXES and "r" in pa:
            out.append((pc, rest))
    rest = nation["c"] - sum(pa["c"] for pa in provs.values())
    if 0 < rest < MIN_COMPLEXES and "r" in nation:
        out.append(("nation", rest))
    return out


def _drop(area: dict, med: str, key: str) -> None:
    area[med].pop(key)
    if not area[med]:
        area.pop(med)


def suppress(p: dict, towns: dict, provs: dict, nation: dict) -> None:
    """Complementary suppression, in place. A province figure minus its published municipalities from 1 or 2 complexes: the
    municipal figure with the fewest tonnes (then the lowest code) goes out, until the rest is 0 or MIN_COMPLEXES complexes or more;
    the province figure stays (the page shows it). The nation minus the provinces from 1 or 2 complexes: the nation figure goes
    out (the page does not show it; dropping a province instead would leave nation minus provinces minus its municipalities)."""
    while True:
        prov = [r for r in remainders(p, towns, provs, nation) if r[0] != "nation"]
        if not prov:
            break
        pc, med, key, _ = prov[0]
        cands = sorted((t[med][key], m) for m, t in towns.items() if m[:2] == pc and key in (t.get(med) or {}))
        _drop(towns[cands[0][1]], med, key)  # a rest of 1-2 means at least one published municipal figure
    for _, med, key, _ in [r for r in remainders(p, towns, provs, nation) if r[0] == "nation"]:
        _drop(nation, med, key)
    for area, _ in count_rests(towns, provs, nation):
        (nation if area == "nation" else provs[area]).pop("r")


def build_doc(p: dict, known: set[str] | None = None) -> dict:
    nation_names = {n for med in p["nation"]["releases"].values() for n in med}
    missing = [n for keys in MEDIA.values() for n, _ in keys.values() if n not in nation_names]
    if missing:
        raise ValueError(f"emisiones: pollutants of the list missing from the national releases (renamed?): {missing}")
    towns = {c: _area(t) for c, t in sorted(p["municipalities"].items())
             if t["complexes"] >= MIN_COMPLEXES and (known is None or c in known)}
    # a province with 1 or 2 complexes (Ceuta and Melilla have 2 each, in one municipality) would be their own figures again
    provs = {c: _area(v) for c, v in sorted(p["provinces"].items()) if v["complexes"] >= MIN_COMPLEXES}
    nation = _area(p["nation"])
    suppress(p, towns, provs, nation)
    year = p["year"]
    when = p.get("complexes_date")
    attribution = ("Fuente: PRTR-España, Ministerio para la Transición Ecológica y el Reto Demográfico, emisiones de "
                   f"{year}" + (f" (registro de {'-'.join(reversed(when.split('-')))})." if when else "."))
    return {
        "meta": {
            "source": "prtr",
            "attribution": attribution,
            "min_complexes": MIN_COMPLEXES,
            "pollutants": {k: {"name": label} for keys in MEDIA.values() for k, (_, label) in keys.items()},
        },
        "year": year,
        "municipios": towns,
        "pocos": sorted(c for c, t in p["municipalities"].items()
                        if 0 < t["complexes"] < MIN_COMPLEXES and (known is None or c in known)),
        "provincias": provs,
        "nation": nation,
    }


def build() -> None:
    p = load_interim("prtr")
    doc = build_doc(p)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"emisiones.json: possible personal data, not written: {bad[:5]}")
    write_web("emisiones.json", doc)
    print(f"    emisiones: {len(doc['municipios'])} municipalities with {MIN_COMPLEXES}+ complexes, "
          f"{len(doc['provincias'])} provinces, {doc['year']}")


def _figures(area: dict):
    for med in MEDIA:
        yield from ((med, k, v) for k, v in (area.get(med) or {}).items())


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "emisiones.json"
    if not path.exists():
        return [("NOTE", "emisiones.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    towns, provs = d.get("municipios") or {}, d.get("provincias") or {}
    out.append(("PASS" if MIN_TOWNS <= len(towns) <= MAX_TOWNS else "FAIL",
                f"emisiones.json: {len(towns)} municipalities with {MIN_COMPLEXES}+ complexes ({MIN_TOWNS}-{MAX_TOWNS})"))
    few = [c for c, t in towns.items() if not isinstance(t.get("c"), int) or t["c"] < MIN_COMPLEXES]
    out.append(("FAIL", f"emisiones.json: municipalities with fewer than {MIN_COMPLEXES} complexes {few[:3]}") if few
               else ("PASS", f"emisiones.json: every municipality has {MIN_COMPLEXES}+ complexes"))
    pocos = d.get("pocos")
    overlap = sorted(set(pocos or []) & set(towns))
    out.append(("FAIL", f"emisiones.json: pocos missing, unsorted, with non-codes or overlapping municipios {overlap[:3]}")
               if not isinstance(pocos, list) or pocos != sorted(set(pocos)) or overlap or any(not (isinstance(c, str) and len(c) == 5 and c.isdigit()) for c in pocos)
               else ("PASS", f"emisiones.json: {len(pocos)} municipalities with 1-2 complexes listed in pocos, none in municipios"))
    allowed = {k for keys in MEDIA.values() for k in keys}
    bad = [(a, med, k, v) for a, area in [*towns.items(), *provs.items(), ("nation", d.get("nation") or {})]
           for med, k, v in _figures(area) if k not in allowed or not isinstance(v, int) or v < 1 or v > area["c"] * 10**8]
    out.append(("FAIL", f"emisiones.json: bad figures {bad[:3]}") if bad else ("PASS", "emisiones.json: figures are whole tonnes of known pollutants"))
    out.append(("PASS" if len(provs) <= MAX_PROVINCES else "FAIL", f"emisiones.json: {len(provs)} provinces (at most {MAX_PROVINCES})"))
    small = sorted(c for c, a in provs.items() if not isinstance(a.get("c"), int) or a["c"] < MIN_COMPLEXES)
    out.append(("FAIL", f"emisiones.json: provinces with fewer than {MIN_COMPLEXES} complexes {small}") if small
               else ("PASS", f"emisiones.json: every province has {MIN_COMPLEXES}+ complexes"))
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        unknown = sorted(c for c in [*towns, *(pocos or [])] if c not in known)
        out.append(("FAIL", f"emisiones.json: unknown INE codes {unknown[:5]}") if unknown else ("PASS", "emisiones.json: every code is a known INE code"))
    if any(not (len(c) == 2 and c.isdigit() and 1 <= int(c) <= 52) for c in provs):
        out.append(("FAIL", f"emisiones.json: unknown province codes {sorted(provs)[:5]}"))
    m = d.get("meta") or {}
    if "PRTR-España" not in (m.get("attribution") or "") or "Ministerio para la Transición Ecológica" not in m["attribution"] or m.get("min_complexes") != MIN_COMPLEXES:
        out.append(("FAIL", "emisiones.json: meta needs the attribution (PRTR-España, Ministerio para la Transición Ecológica) and min_complexes"))
    else:
        out.append(("PASS", "emisiones.json: attribution present"))
    # Every figure must come from MIN_COMPLEXES or more complexes: asserted from the interim when this machine has it.
    try:
        p = load_interim("prtr")
    except FileNotFoundError:
        out.append(("NOTE", "emisiones.json: sin el interim de prtr, no se comprueba n >= 3"))
    else:
        names = {med: {k: n for k, (n, _) in keys.items()} for med, keys in MEDIA.items()}
        low = []
        for label, area, src in [*((c, towns[c], p["municipalities"].get(c)) for c in towns),
                                 *((c, a, p["provinces"].get(c)) for c, a in provs.items()),
                                 ("nation", d.get("nation") or {}, p["nation"])]:
            for med, k, _ in _figures(area):
                cell = ((src or {}).get("releases", {}).get(med) or {}).get(names[med][k])
                if not cell or cell["n"] < MIN_COMPLEXES:
                    low.append((label, med, k))
        out.append(("FAIL", f"emisiones.json: figures from fewer than {MIN_COMPLEXES} complexes {low[:3]}") if low
                   else ("PASS", f"emisiones.json: every figure comes from {MIN_COMPLEXES}+ complexes (checked against the interim)"))
        rest = remainders(p, towns, provs, d.get("nation") or {}) + count_rests(towns, provs, d.get("nation") or {})
        out.append(("FAIL", f"emisiones.json: a subtraction gives the figure of 1-2 complexes {rest[:3]}") if rest
                   else ("PASS", f"emisiones.json: province minus municipalities and Spain minus provinces come from 0 or {MIN_COMPLEXES}+ complexes"))
    priv = privacy_violations(d)
    out.append(("FAIL", f"emisiones.json: possible personal data {priv[:3]}") if priv else ("PASS", "emisiones.json: privacy structure clean (codes and numbers only)"))
    return out
