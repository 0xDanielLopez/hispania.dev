"""alquiler.json: rent of main homes in every municipality, last year of SERPAVI (Ministerio de Vivienda y Agenda Urbana), for the
municipality page.

* `year`: the last year of the file. `provincias`: {province code: {m: monthly rent per m2 of flats, median of the province}}: the
  ministry's own province figure (sheet Provincias), not a mean of the municipalities.
* `municipios`: {INE code: {m: monthly rent per m2 of flats (median, EUR, two decimals), r: monthly rent of the whole flat (median,
  EUR, whole euros), n: let flats the figures come from, u: monthly rent per m2 of houses (median)}}. Keys without a figure are left
  out, never 0; a municipality with no flat and no house price that year is left out (the ministry publishes a price only from 10
  dwellings of that type).
It is the rent declared in force that year (tax returns crossed with the cadastre), not the asking price of new listings, and a
level in EUR: the INE rent index of the page (rent_change, IPVA) measures how much it went up since 2015, another thing.
Only public aggregates: no dwellings, no owners.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.serpavi import M2_RANGE, MIN_COUNT, MIN_PRICED_LAST_YEAR, PROVINCES

REQUIRES = ["serpavi", "gisco_lau"]
PRODUCES = ["alquiler.json"]

MIN_TOWNS, MAX_TOWNS = MIN_PRICED_LAST_YEAR, 4000  # municipalities with a flat or house price (3,346 in 2024: 2,555 with flats)
RENT_RANGE = (50, 5000)  # EUR a month, the whole flat


def _year(t: dict, year: int) -> dict:
    """The cells of one year; the interim is JSON, so its year keys are text."""
    ys = t.get("years") or {}
    return ys.get(str(year)) or ys.get(year) or {}


def build_doc(p: dict, known: set[str]) -> dict:
    info = BY_ID["serpavi"].info
    year = max(int(y) for y in p["years"])
    towns: dict[str, dict] = {}
    for code, t in sorted(p["municipalities"].items()):
        if code not in known:
            continue
        y = _year(t, year)
        o: dict = {}
        if y.get("m2_flat") is not None:
            o["m"] = round(y["m2_flat"], 2)
            if y.get("rent_flat") is not None:
                o["r"] = round(y["rent_flat"])
            if y.get("n_flat") is not None:
                o["n"] = y["n_flat"]
        if y.get("m2_house") is not None:
            o["u"] = round(y["m2_house"], 2)
        if o:
            towns[code] = o
    provinces = {c: {"m": round(_year(v, year)["m2_flat"], 2)}
                 for c, v in sorted((p.get("provinces") or {}).items()) if _year(v, year).get("m2_flat") is not None}
    return {
        "meta": {
            "source": f"{info.publisher}: SERPAVI, {year}",
            "attribution": p["attribution"],
            "license": info.license,
            "url": info.homepage,
            "note": ("Alquiler de las viviendas alquiladas como vivienda habitual, según las declaraciones de la renta cruzadas con el "
                     "catastro: contratos en vigor ese año, no precios de anuncios. m = alquiler mensual por m² de los pisos (mediana); "
                     "r = alquiler mensual del piso entero (mediana); n = pisos alquilados de los que sale la cifra; u = alquiler mensual "
                     f"por m² de las casas (mediana). El ministerio solo publica un precio con {MIN_COUNT} viviendas o más de cada tipo: "
                     "un municipio sin precio no está. provincias = la mediana de la provincia que publica el ministerio, no una media "
                     "de los municipios. Es un nivel en euros: la subida del alquiler desde 2015 de la ficha es otro dato (índice del INE)."),
        },
        "year": year,
        "provincias": provinces,
        "municipios": towns,
    }


def build() -> None:
    known = {m["code"] for m in load_interim("gisco_lau")["municipalities"]}
    doc = build_doc(load_interim("serpavi"), known)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"alquiler.json: possible personal data, not written: {bad[:5]}")
    write_web("alquiler.json", doc)
    flats = sum(1 for t in doc["municipios"].values() if "m" in t)
    print(f"    alquiler: {len(doc['municipios'])} municipalities ({flats} with a flat price), {doc['year']}, "
          f"{len(doc['provincias'])} provinces")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "alquiler.json"
    if not path.exists():
        return [("NOTE", "alquiler.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    towns = d.get("municipios") or {}
    out.append(("PASS" if MIN_TOWNS <= len(towns) <= MAX_TOWNS else "FAIL", f"alquiler.json: {len(towns)} municipalities ({MIN_TOWNS}-{MAX_TOWNS})"))
    badm = [c for c, t in towns.items() if not t or any(k in t and not (isinstance(t[k], (int, float)) and M2_RANGE[0] <= t[k] <= M2_RANGE[1])
                                                         for k in ("m", "u"))]
    out.append(("FAIL", f"alquiler.json: rents per m2 outside {M2_RANGE} or empty rows: {badm[:3]}") if badm else ("PASS", "alquiler.json: every rent per m2 in range"))
    badr = [c for c, t in towns.items() if "r" in t and not (isinstance(t["r"], int) and RENT_RANGE[0] <= t["r"] <= RENT_RANGE[1])]
    badn = [c for c, t in towns.items() if "n" in t and not (isinstance(t["n"], int) and t["n"] >= MIN_COUNT)]
    orphan = [c for c, t in towns.items() if ("r" in t or "n" in t) and "m" not in t]
    out.append(("FAIL", f"alquiler.json: bad whole-flat rents {badr[:3]}, counts {badn[:3]} or orphans {orphan[:3]}") if badr or badn or orphan
               else ("PASS", "alquiler.json: whole-flat rents and counts in range"))
    prov = d.get("provincias") or {}
    badp = [c for c, v in prov.items() if not M2_RANGE[0] <= (v or {}).get("m", -1) <= M2_RANGE[1]]
    out.append(("PASS" if len(prov) == PROVINCES and not badp else "FAIL", f"alquiler.json: {len(prov)} provinces (expected {PROVINCES}), out of range {badp[:3]}"))
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        unknown = sorted(c for c in towns if c not in known)
        out.append(("FAIL", f"alquiler.json: unknown INE codes {unknown[:5]}") if unknown else ("PASS", "alquiler.json: every code is a known INE code"))
    m = d.get("meta") or {}
    if not m.get("license") or "Ministerio de Vivienda y Agenda Urbana" not in (m.get("attribution") or "") or "SERPAVI" not in m["attribution"]:
        out.append(("FAIL", "alquiler.json: meta needs attribution (Ministerio de Vivienda y Agenda Urbana, SERPAVI) and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"alquiler.json: possible personal data {bad[:3]}") if bad else ("PASS", "alquiler.json: privacy structure clean (codes and numbers only)"))
    return out
