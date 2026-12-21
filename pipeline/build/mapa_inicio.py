"""mapa_inicio.json: what web/mapa.html reads to paint its panel at rest on a plain load (no hash), and nothing more.
simple.json is 1 MB compressed; on a computer the heading of that panel is the largest text (PageSpeed's LCP), and waiting for
simple.json kept it at 1.5 s. A projection of simple.json and nothing new, so the page paints the panel from this small file and
fetches simple.json after that paint:
* `meta`, `indicators`: as they are (both small; the panel and its attribution read them).
* `series`: only `years` (the year of the panel).
* `nation`, `findings`, `provinces`: only the default indicator (income), the provinces with their code, name and that value.
* `coverage`: the share of the population with that value, as home.js coverage() computes it from the municipalities.
Format: see docs/DATA_CONTRACTS.md "mapa_inicio.json".
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["simple.json"]
PRODUCES = ["mapa_inicio.json"]

KEY = "income"  # the indicator of a plain load (setIndicator('income') in home.js boot())


def _num(v) -> bool:  # home.js isNum: v != null && !Number.isNaN(v) (JSON carries no NaN)
    return v is not None


def coverage(simple: dict, key: str) -> float:
    cols = simple["munis"]["cols"]
    ip, ik = cols.index("population"), cols.index(key)
    a = al = 0
    for r in simple["munis"]["rows"]:
        p = r[ip] or 0
        al += p
        if _num(r[ik]):
            a += p
    return a / al if al else 1


def project(simple: dict) -> dict:
    return {
        "meta": simple["meta"],
        "indicators": simple["indicators"],
        "series": {"years": simple["series"]["years"]},
        "nation": {KEY: simple["nation"][KEY]},
        "findings": {KEY: simple["findings"][KEY]} if KEY in (simple.get("findings") or {}) else {},
        "provinces": [{"code": p["code"], "name": p["name"], "values": {KEY: (p.get("values") or {}).get(KEY)}} for p in simple["provinces"]],
        "coverage": {KEY: coverage(simple, KEY)},
    }


def build() -> None:
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    doc = project(simple)
    write_web("mapa_inicio.json", doc)
    raw = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    print(f"    mapa_inicio: {len(doc['provinces'])} provinces, {len(gzip.compress(raw, 9)) / 1e3:.1f} kB gzip")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "mapa_inicio.json"
    if not path.exists():
        return [("NOTE", "mapa_inicio.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        simple = json.loads((web / "simple.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"mapa_inicio.json cannot be checked: {e}")]
    return check_doc(doc, simple)


def check_doc(doc: dict, simple: dict) -> list[tuple[str, str]]:
    try:
        want = project(simple)
    except (KeyError, ValueError, TypeError) as e:
        return [("FAIL", f"mapa_inicio.json: simple.json lacks what the panel reads ({e})")]
    out = [("PASS" if doc == want else "FAIL", "mapa_inicio.json equals its projection of simple.json (rebuild it after simple.json)")]
    out.append(("PASS" if doc.get("findings", {}).get(KEY) and len(doc.get("provinces") or []) >= 50 else "FAIL",
                f"mapa_inicio.json has the {KEY} finding and {len(doc.get('provinces') or [])} provinces"))
    return out
