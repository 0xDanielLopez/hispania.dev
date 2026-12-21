"""personajes_inicio.json: what personajes.html reads of personajes.json to paint its default view (no #m= in the hash), and nothing more.
personajes.json is 376 kB compressed and 343 kB of it are the lists of up to 10 people per municipality (`munis`); the map and the KPIs
only need how many people each municipality has. A projection of personajes.json and nothing new:
* `meta`, `national` and `ccaa` as they are (the sources line, the KPIs, the footer, the list of the country and of each comunidad).
* `counts`: {municipality code: number of people listed}, the length of each list of `munis`, same key order. No name of a municipality list is in this file.
The page paints from this file and fetches personajes.json after that paint (the lists of a municipality are shown from the full file).
Format: see docs/DATA_CONTRACTS.md "personajes_inicio.json".
"""
from __future__ import annotations

import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

REQUIRES = ["personajes.json"]
PRODUCES = ["personajes_inicio.json"]


def project(full: dict) -> dict:
    return {
        "meta": full["meta"],
        "national": full["national"],
        "ccaa": full["ccaa"],
        "counts": {code: len(rows) for code, rows in full["munis"].items()},
    }


def build() -> None:
    full = json.loads((WEB_DATA / "personajes.json").read_text(encoding="utf-8"))
    doc = project(full)
    write_web("personajes_inicio.json", doc)
    print(f"    personajes_inicio: {len(doc['counts'])} municipalities with people, {len(doc['national'])} national, {len(doc['ccaa'])} ccaa")


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "personajes_inicio.json"
    if not path.exists():
        return [("NOTE", "personajes_inicio.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        full = json.loads((web / "personajes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"personajes_inicio.json cannot be checked: {e}")]
    return check_doc(doc, full)


def check_doc(doc: dict, full: dict) -> list[tuple[str, str]]:
    try:
        want = project(full)
    except (KeyError, TypeError, AttributeError) as e:
        return [("FAIL", f"personajes_inicio.json: personajes.json lacks what the page reads ({e})")]
    out: list[tuple[str, str]] = []
    out.append(("PASS" if doc == want else "FAIL", "personajes_inicio.json equals its projection of personajes.json (rebuild it after personajes.json)"))
    counts = doc.get("counts") or {}
    listed = (doc.get("meta") or {}).get("counts", {}).get("listed_in_municipalities")
    out.append(("PASS" if listed == sum(counts.values()) else "FAIL", f"the counts add up to the {listed} entries listed in meta"))
    out.append(("PASS" if counts and all(isinstance(n, int) and 1 <= n <= 10 for n in counts.values()) else "FAIL", "every count is a whole number from 1 to 10"))
    out.append(("PASS" if "munis" not in doc else "FAIL", "no municipality lists in the light file"))
    return out
