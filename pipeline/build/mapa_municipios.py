"""mapa_municipios.json: what the map pages (sueldos, servicios, gasto-espana, personajes) read from simple.json, and nothing more.
simple.json is 2.9 MB (1 MB compressed) and these pages read a tenth of its columns; with the whole file the map painted late on a
phone (PageSpeed Speed Index 2.8-3.7 s). A projection of simple.json and nothing new:
* `provinces`: code, name, ccaa, ccaa_name, population of each province (not its indicator values).
* `munis`: `cols` = the first five columns of simple.json (code, name, province, ccaa, population: the search box ranks by the fifth)
  plus `mayor_pay`; `rows` in the same order as simple.json; `mayor_ded` as it is.
* `shapes` (w, h, munis, from_world) and `munis_centroid`, as they are.
Format: see docs/DATA_CONTRACTS.md "mapa_municipios.json".
"""
from __future__ import annotations

import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["simple.json"]
PRODUCES = ["mapa_municipios.json"]

COLS = ["code", "name", "province", "ccaa", "population", "mayor_pay"]
PROVINCE_KEYS = ("code", "name", "ccaa", "ccaa_name", "population")


def project(simple: dict) -> dict:
    munis = simple["munis"]
    idx = [munis["cols"].index(c) for c in COLS]  # a column missing from simple.json is an error, not a page without data
    return {
        "provinces": [{k: p.get(k) for k in PROVINCE_KEYS} for p in simple["provinces"]],
        "munis": {"cols": COLS, "rows": [[r[i] for i in idx] for r in munis["rows"]], "mayor_ded": munis.get("mayor_ded")},
        "shapes": simple["shapes"],
        "munis_centroid": simple["munis_centroid"],
    }


def build() -> None:
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    doc = project(simple)
    write_web("mapa_municipios.json", doc)
    print(f"    mapa_municipios: {len(doc['munis']['rows'])} municipalities, {len(doc['shapes']['munis'])} outlines")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "mapa_municipios.json"
    if not path.exists():
        return [("NOTE", "mapa_municipios.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        simple = json.loads((web / "simple.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"mapa_municipios.json cannot be checked: {e}")]
    return check_doc(doc, simple)


def check_doc(doc: dict, simple: dict) -> list[tuple[str, str]]:
    try:
        want = project(simple)
    except (KeyError, ValueError) as e:
        return [("FAIL", f"mapa_municipios.json: simple.json lacks what the map pages read ({e})")]
    out: list[tuple[str, str]] = []
    out.append(("PASS" if doc == want else "FAIL", "mapa_municipios.json equals its projection of simple.json (rebuild it after simple.json)"))
    rows = (doc.get("munis") or {}).get("rows") or []
    out.append(("PASS" if len(rows) > 8000 else "FAIL", f"mapa_municipios.json has {len(rows)} municipalities"))
    sev = next((r for r in rows if r[0] == "41091"), None)
    ok = bool(sev) and sev[1] == "Sevilla" and isinstance(sev[4], int) and sev[4] > 600_000 and "41091" in (doc.get("shapes") or {}).get("munis", {})
    out.append(("PASS" if ok else "FAIL", f"41091 is Sevilla with population > 600000 and an outline ({sev and sev[:5]})"))
    return out
