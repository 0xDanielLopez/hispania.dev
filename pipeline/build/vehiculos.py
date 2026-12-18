"""vehiculos.json: vehicles domiciled in every municipality (DGT, "Datos municipales - información general"), for the municipality page.

* `year`: the year of the DGT file. `nation`: {c: cars, k: cars per 1,000 people (sum over sum), a: mean age of the cars weighted
  by cars, e: electrified vehicles}.
* `municipios`: {INE code: {c: cars, k: cars per 1,000 people (whole number), a: mean age of the cars in years (one decimal),
  e: electrified vehicles}}. A municipality whose vehicle cells are empty in the file is left out (never 0).
A vehicle counts where it is domiciled, not where it is driven: rental and company fleets make some villages read tens of
thousands of cars per 1,000 people. That is the file; the page says "domiciliados" and the note says why.
Only public numbers: no plates, no owners.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.dgt_parque import CARS_AGE_RANGE, MIN_MUNICIPALITIES, NATION_CARS_PER_1000

REQUIRES = ["dgt_parque", "gisco_lau"]
PRODUCES = ["vehiculos.json"]

MIN_TOWNS, MAX_TOWNS = MIN_MUNICIPALITIES, 8200
FLEET_NOTE_PER_1000 = 1500  # above this the page adds that the figure counts where vehicles are domiciled (52 municipalities in 2025)


def build_doc(p: dict, known: set[str]) -> dict:
    info = BY_ID["dgt_parque"].info
    towns: dict[str, dict] = {}
    for code, t in sorted(p["municipalities"].items()):
        if code not in known or t["cars"] is None or not t["pop"]:
            continue
        o = {"c": t["cars"], "k": round(t["cars"] / t["pop"] * 1000)}
        if t["cars_age"] is not None:
            o["a"] = round(t["cars_age"], 1)
        if t["electrified"] is not None:
            o["e"] = t["electrified"]
        towns[code] = o
    aged = [(t["cars_age"], t["cars"]) for t in p["municipalities"].values() if t["cars_age"] is not None and t["cars"]]
    n = p["nation"]
    return {
        "meta": {
            "source": f"{info.publisher}: datos municipales, información general {p['year']}",
            "attribution": p["attribution"],
            "license": info.license,
            "url": info.homepage,
            "note": ("Vehículos domiciliados en el municipio (parque, no matriculaciones): cuenta dónde está domiciliado el vehículo, "
                     "no dónde circula, así que las flotas de alquiler y de empresa disparan la cifra de algunos municipios. "
                     "c = turismos; k = turismos por 1.000 habitantes (población del mismo fichero); a = antigüedad media de los "
                     "turismos en años; e = vehículos electrificados. Un municipio sin cifras en el fichero no está."),
            "fleet_note_per_1000": FLEET_NOTE_PER_1000,
        },
        "year": p["year"],
        "nation": {"c": n["cars"], "k": round(n["cars_per_1000"]), "a": round(sum(a * c for a, c in aged) / sum(c for _, c in aged), 1),
                   "e": n["electrified"]},
        "municipios": towns,
    }


def build() -> None:
    known = {m["code"] for m in load_interim("gisco_lau")["municipalities"]}
    doc = build_doc(load_interim("dgt_parque"), known)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"vehiculos.json: possible personal data, not written: {bad[:5]}")
    write_web("vehiculos.json", doc)
    print(f"    vehiculos: {len(doc['municipios'])} municipalities, {doc['year']}, {doc['nation']['k']} cars per 1,000 people in Spain")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "vehiculos.json"
    if not path.exists():
        return [("NOTE", "vehiculos.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    towns = d.get("municipios") or {}
    out.append(("PASS" if MIN_TOWNS <= len(towns) <= MAX_TOWNS else "FAIL", f"vehiculos.json: {len(towns)} municipalities ({MIN_TOWNS}-{MAX_TOWNS})"))
    bada = [c for c, t in towns.items() if "a" in t and not CARS_AGE_RANGE[0] <= t["a"] <= CARS_AGE_RANGE[1]]
    out.append(("FAIL", f"vehiculos.json: car ages outside {CARS_AGE_RANGE}: {bada[:3]}") if bada else ("PASS", "vehiculos.json: every car age in range"))
    badc = [c for c, t in towns.items() if not (isinstance(t.get("c"), int) and t["c"] >= 0 and isinstance(t.get("k"), int))]
    out.append(("FAIL", f"vehiculos.json: bad car counts {badc[:3]}") if badc else ("PASS", "vehiculos.json: every car count is a whole number"))
    k = (d.get("nation") or {}).get("k")
    out.append(("PASS" if isinstance(k, int) and NATION_CARS_PER_1000[0] <= k <= NATION_CARS_PER_1000[1] else "FAIL",
                f"vehiculos.json: {k} cars per 1,000 people in Spain (expected {NATION_CARS_PER_1000})"))
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        unknown = sorted(c for c in towns if c not in known)
        out.append(("FAIL", f"vehiculos.json: unknown INE codes {unknown[:5]}") if unknown else ("PASS", "vehiculos.json: every code is a known INE code"))
    m = d.get("meta") or {}
    if not m.get("license") or "Dirección General de Tráfico" not in (m.get("attribution") or "") or "Origen de los datos" not in m["attribution"]:
        out.append(("FAIL", "vehiculos.json: meta needs attribution (Origen de los datos: Dirección General de Tráfico) and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"vehiculos.json: possible personal data {bad[:3]}") if bad else ("PASS", "vehiculos.json: privacy structure clean (codes and numbers only)"))
    return out
