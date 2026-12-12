"""aforos.json: the active gauging stations of Spain (MITECO, Anuario de aforos) for the front-page layer "Estaciones de aforo",
from the interim `miterd_aforos` (see pipeline/sources/miterd_aforos.py).

The front page projects `lon`, `lat` itself (as it does for the radars), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "aforos.json". Only names, kind, first year of measures, basin authority, municipality and province.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web
from ..sources.miterd_aforos import KIND_LIST

REQUIRES = ["miterd_aforos"]
PRODUCES = ["aforos.json"]

MAX_BYTES = 260_000
EXPECTED_RANGE = (1300, 1700)
ATTRIBUTION = ("Origen de los datos: MITECO, Anuario de aforos (Red Oficial de Estaciones de Aforo). "
               "Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.")
LICENSE = "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)"
TERMS = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
SOURCE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/anuario-de-aforos.html"
NOTE = "Solo se dibujan las estaciones en alta (en activo); las estaciones dadas de baja del anuario no se incluyen y solo se cuentan en counts.not_active."


def build_doc(payload: dict) -> dict:
    # the basin authorities are listed once, the items point to them by index
    basins = sorted({i[6] for i in payload["items"] if i[6]})
    items = [[i[0], i[1], i[2], i[3], i[4], i[5], basins.index(i[6]) if i[6] else None, i[7], i[8], i[9]] for i in payload["items"]]
    counts = {
        "total": len(items),
        "kind": {k: sum(1 for i in items if i[4] == n) for n, k in enumerate(KIND_LIST)},
        "source_rows": payload["dropped"]["source_rows"],
        "not_active": payload["dropped"]["baja"],
        "outside_spain": payload["dropped"]["outside_spain"],
    }
    return {
        "meta": {"date": payload["date"], "attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "terms": TERMS, "note": NOTE, "counts": counts},
        "kinds": KIND_LIST,
        "basins": basins,
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("miterd_aforos")["data"])
    write_web("aforos.json", out)
    print(f"    aforos: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "aforos.json"
    if not path.exists():
        return [("NOTE", "aforos.json not built")]
    try:
        kept = len(load_interim_payload("miterd_aforos")["data"]["items"])
    except (FileNotFoundError, KeyError):
        kept = None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, kept)


def check_doc(doc: dict, size: int, kept: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    basins = doc.get("basins") or []
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    is_i = lambda v: isinstance(v, int) and not isinstance(v, bool)
    opt_s = lambda v: v is None or (isinstance(v, str) and bool(v.strip()))

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 10 and is_i(s[0]) and isinstance(s[1], str) and bool(s[1].strip())
                and is_n(s[2]) and is_n(s[3]) and -18.5 <= s[2] <= 4.5 and 27.5 <= s[3] <= 44
                and is_i(s[4]) and 0 <= s[4] < len(KIND_LIST) and (s[5] is None or (is_i(s[5]) and 1800 <= s[5] <= 2100))
                and (s[6] is None or (is_i(s[6]) and 0 <= s[6] < len(basins))) and opt_s(s[7]) and opt_s(s[8]) and opt_s(s[9]))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(EXPECTED_RANGE[0] <= len(items) <= EXPECTED_RANGE[1] and not bad,
         f"{len(items)} active stations (expected {EXPECTED_RANGE[0]}-{EXPECTED_RANGE[1]}), each named, with a position in Spain and a valid kind, year and basin" + (f" (bad: {bad[:5]})" if bad else ""))
    line(kept is None or len(items) == kept, f"the file has the {kept} rows the interim kept" if kept is not None else "interim not present: row count not compared")
    keys = [json.dumps(s) for s in items]
    line(len(keys) == len(set(keys)), "no duplicate rows")
    line(doc.get("kinds") == KIND_LIST, "the four kinds of station are the expected ones")
    good = [s for s in items if ok_item(s)]
    c = meta.get("counts", {})
    line(c.get("total") == len(items) and c.get("kind") == {k: sum(1 for s in good if s[4] == n) for n, k in enumerate(KIND_LIST)} and sum((c.get("kind") or {}).values()) == len(items), "`counts` match the items")
    line(size <= MAX_BYTES, f"aforos.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line("MITECO" in str(meta.get("attribution")) and "Anuario de aforos" in str(meta.get("attribution")) and "Ley 37/2007" in str(meta.get("license")) and str(meta.get("source", "")).startswith("https://"),
         "attribution (MITECO, Anuario de aforos), licence (Ley 37/2007) and an https source in `meta`")
    line("—" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out
