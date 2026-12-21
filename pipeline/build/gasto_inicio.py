"""gasto_inicio.json: what web/gasto-espana.html reads to paint its DEFAULT view (no hash), and nothing more.
gasto_municipios.json is 620 kB compressed; waiting for it delayed the first paint of the map on a phone (PageSpeed Speed Index 3.3 s).
A projection of gasto_municipios.json and nothing new, so the page paints from this small file and fetches the full one afterwards:
* `meta`, `nombres`: as they are (both are small).
* `polcodes`: the codes of the policy select, the same list the page derives from the full file (two-character codes with a name, in any municipality's `pol`, sorted).
* `municipios`: every municipality keeps `nofin` and, of `pol`, only the default policy (the map colours); the default municipality (Sevilla) is kept whole, because its card is part of the first view.
Format: see docs/DATA_CONTRACTS.md "gasto_inicio.json".
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["gasto_municipios.json"]
PRODUCES = ["gasto_inicio.json"]

DEF_POL = "23"  # the default policy of the page (DEF_POL in gasto-espana.js)
DEF_MUNI = "41091"  # the municipality whose card the default view shows (DEF_MUNI in gasto-espana.js)


def polcodes(gasto: dict) -> list[str]:
    seen = {k for m in gasto["municipios"].values() for k in m["pol"]}
    names = gasto["nombres"]
    return sorted(k for k in seen if names.get(k) and len(k) == 2)


def project(gasto: dict) -> dict:
    munis = {}
    for c, m in gasto["municipios"].items():
        if c == DEF_MUNI:
            munis[c] = m
        else:
            munis[c] = {"nofin": m["nofin"], "pol": {k: v for k, v in m["pol"].items() if k == DEF_POL}}
    return {"meta": gasto["meta"], "nombres": gasto["nombres"], "polcodes": polcodes(gasto), "municipios": munis}


def build() -> None:
    gasto = json.loads((WEB_DATA / "gasto_municipios.json").read_text(encoding="utf-8"))
    doc = project(gasto)
    write_web("gasto_inicio.json", doc)
    raw = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    print(f"    gasto_inicio: {len(doc['municipios'])} municipalities, {len(gzip.compress(raw, 9)) / 1e3:.0f} kB gzip")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "gasto_inicio.json"
    if not path.exists():
        return [("NOTE", "gasto_inicio.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        gasto = json.loads((web / "gasto_municipios.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"gasto_inicio.json cannot be checked: {e}")]
    return check_doc(doc, gasto)


def check_doc(doc: dict, gasto: dict) -> list[tuple[str, str]]:
    try:
        want = project(gasto)
    except (KeyError, AttributeError, TypeError) as e:
        return [("FAIL", f"gasto_inicio.json: gasto_municipios.json lacks what the page reads ({e})")]
    out: list[tuple[str, str]] = []
    out.append(("PASS" if doc == want else "FAIL", "gasto_inicio.json equals its projection of gasto_municipios.json (rebuild it after gasto_municipios.json)"))
    munis = doc.get("municipios") or {}
    out.append(("PASS" if len(munis) > 5000 and len(munis) == len(gasto["municipios"]) else "FAIL", f"gasto_inicio.json has {len(munis)} municipalities"))
    extra = {k for c, m in munis.items() if c != DEF_MUNI for k in (m.get("pol") or {})} - {DEF_POL}
    out.append(("PASS" if not extra and DEF_MUNI in munis and DEF_POL in (doc.get("polcodes") or []) else "FAIL", "gasto_inicio.json keeps only the default policy outside the default municipality"))
    return out
