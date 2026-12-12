"""ibi.json: IBI urbano of every town hall for the latest year (Dirección General del Catastro, series económico-financieras).

* `year`: the ejercicio. `nation`: {receipts, quota (euros), mean (euros per receipt)} over the municipalities in the file.
* `ayuntamientos`: {INE code: {t: general rate in percent, m: mean euros per urban receipt = round(quota / receipts), s: surcharge on empty homes in
  percent (only when the town hall charges one)}}. A town hall without receipts or quota has no `m`; one without a rate has no `t`. Never 0 for "no figure".
* País Vasco and Navarra (provinces 01, 20, 48, 31) are not in the file (foral tax offices) and not here.
Only public bodies and numbers: no persons.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..check import privacy_violations
from ..core.store import load_interim, write_web
from ..sources import BY_ID
from ..sources.catastro_ibi import ATTRIBUTION, FOREAL_PROVINCES, MIN_MUNICIPALITIES, RATE_RANGE

REQUIRES = ["catastro_ibi", "gisco_lau"]
PRODUCES = ["ibi.json"]

MIN_TOWNS, MAX_TOWNS = MIN_MUNICIPALITIES, 7700
MEAN_RANGE = (10, 3000)  # euros per receipt
NATION_MEAN_RANGE = (250, 450)


def build_doc(p: dict, known: set[str]) -> dict:
    info = BY_ID["catastro_ibi"].info
    year = p["year"]
    towns: dict[str, dict] = {}
    receipts = quota = 0
    for r in sorted(p["municipalities"], key=lambda a: a["code"]):
        if r["code"] not in known:
            continue
        o: dict = {}
        if r["rate"] is not None:
            o["t"] = r["rate"]
        if r["receipts"] and r["quota"] is not None:
            o["m"] = round(r["quota"] / r["receipts"])
            receipts += r["receipts"]
            quota += r["quota"]
        if r["surcharge"] is not None and r["surcharge"] > 0:
            o["s"] = r["surcharge"]
        if o:
            towns[r["code"]] = o
    return {
        "meta": {
            "source": f"{info.publisher}: series económico-financieras del IBI",
            "attribution": f"{ATTRIBUTION} (IBI, ejercicio {year})",
            "license": info.license,
            "url": info.homepage,
            "note": ("IBI de naturaleza urbana. t = tipo general en %; m = cuota líquida entre recibos, en euros por recibo (un recibo es un "
                     "inmueble, no una vivienda: incluye locales y garajes); s = recargo a viviendas desocupadas en %. Sin País Vasco ni "
                     "Navarra (haciendas forales)."),
        },
        "year": year,
        "nation": {"receipts": receipts, "quota": quota, "mean": round(quota / receipts)},
        "ayuntamientos": towns,
    }


def build() -> None:
    known = {m["code"] for m in load_interim("gisco_lau")["municipalities"]}
    doc = build_doc(load_interim("catastro_ibi"), known)
    bad = privacy_violations(doc)
    if bad:
        raise AssertionError(f"ibi.json: possible personal data, not written: {bad[:5]}")
    write_web("ibi.json", doc)
    print(f"    ibi: {len(doc['ayuntamientos'])} town halls, ejercicio {doc['year']}, national mean {doc['nation']['mean']} EUR per receipt")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "ibi.json"
    if not path.exists():
        return [("NOTE", "ibi.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8"))
    out: list[tuple[str, str]] = []
    towns = d.get("ayuntamientos") or {}
    out.append(("PASS" if MIN_TOWNS <= len(towns) <= MAX_TOWNS else "FAIL", f"ibi.json: {len(towns)} town halls ({MIN_TOWNS}-{MAX_TOWNS})"))
    badt = [c for c, a in towns.items() if "t" in a and not (isinstance(a["t"], (int, float)) and RATE_RANGE[0] <= a["t"] <= RATE_RANGE[1])]
    out.append(("FAIL", f"ibi.json: rates outside {RATE_RANGE}: {badt[:3]}") if badt else ("PASS", f"ibi.json: every rate between {RATE_RANGE[0]} and {RATE_RANGE[1]} %"))
    badm = [c for c, a in towns.items() if "m" in a and not (isinstance(a["m"], int) and MEAN_RANGE[0] <= a["m"] <= MEAN_RANGE[1])]
    out.append(("FAIL", f"ibi.json: mean receipt outside {MEAN_RANGE} euros: {badm[:3]}") if badm else ("PASS", f"ibi.json: every mean receipt between {MEAN_RANGE[0]} and {MEAN_RANGE[1]} euros"))
    nm = (d.get("nation") or {}).get("mean")
    out.append(("PASS" if isinstance(nm, (int, float)) and NATION_MEAN_RANGE[0] <= nm <= NATION_MEAN_RANGE[1] else "FAIL", f"ibi.json: national mean {nm} euros per receipt (expected {NATION_MEAN_RANGE[0]}-{NATION_MEAN_RANGE[1]})"))
    badc = [c for c in towns if not (len(c) == 5 and c.isdigit()) or c[:2] in FOREAL_PROVINCES]
    counties = Path(web_dir) / "counties.json"
    if counties.exists():
        known = {r[0] for r in json.loads(counties.read_text(encoding="utf-8")).get("rows", [])}
        badc += [c for c in towns if c not in known]
    out.append(("FAIL", f"ibi.json: codes that are not known INE codes (or are foral): {sorted(set(badc))[:5]}") if badc else ("PASS", "ibi.json: every code is a known non-foral INE code"))
    m = d.get("meta") or {}
    if not m.get("license") or "Dirección General del Catastro" not in (m.get("attribution") or "") or "Origen de los datos" not in m["attribution"]:
        out.append(("FAIL", "ibi.json: meta needs attribution (Origen de los datos: Dirección General del Catastro) and license"))
    bad = privacy_violations(d)
    out.append(("FAIL", f"ibi.json: possible personal data {bad[:3]}") if bad else ("PASS", "ibi.json: privacy structure clean (codes and numbers only)"))
    return out
