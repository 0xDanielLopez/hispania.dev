"""ficha/<pp>.json: the first screen of the municipality page, one small file per province, so the card can paint its head and the
strip "Lo que ha cambiado" before simple.json (about 1 MB compressed) arrives.

Nothing new is computed: every value is copied as it is from simple.json and simple_series.json, for the municipalities of one
province (the first two digits of the INE code, which is also their `province` column).
* `meta`, `indicators`, `cols`: as in simple.json (the strip reads labels, formats, years and sources from them).
* `province`: that province's entry of simple.json `provinces`.
* `rows`: simple.json `munis.rows` of the province, in the same order and with the same columns.
* `series`: {years, munis: {code: income series}} as in simple.json `series` (only `years` and the province's `munis`).
* `ser`: {keys, years, munis: {code: [series per key]}} as in simple_series.json (only `keys`, `years` and the province's `munis`).
The page (web/simple/simple.js) still loads simple.json for the rest of the card; it draws the head and the strip once, from
whichever file arrives first, and never twice.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import WEB_DATA, write_web

PROVINCES = 52  # INE province codes 01-52 (50 provinces, Ceuta and Melilla)
REQUIRES = ["simple.json", "simple_series.json"]
PRODUCES = [f"ficha/{p:02d}.json" for p in range(1, PROVINCES + 1)]

MAX_BYTES = 250_000  # one file, uncompressed (Burgos, 371 municipalities, is the largest: 163 kB, 46 kB gzipped)


def build_docs(simple: dict, series: dict) -> dict[str, dict]:
    """{province code: doc}. Raises if a municipality's code does not start with its province column."""
    cols = simple["munis"]["cols"]
    ci = {c: i for i, c in enumerate(cols)}
    by_prov: dict[str, list] = {}
    for r in simple["munis"]["rows"]:
        code, prov = r[ci["code"]], r[ci["province"]]
        if code[:2] != prov:
            raise ValueError(f"ficha: municipality {code} is in province {prov}, not {code[:2]}")
        by_prov.setdefault(prov, []).append(r)
    provinces = {p["code"]: p for p in simple["provinces"]}
    inc, ser = simple["series"]["munis"], series["munis"]
    docs = {}
    for prov, rows in sorted(by_prov.items()):
        codes = [r[ci["code"]] for r in rows]
        docs[prov] = {
            "meta": simple["meta"],
            "indicators": simple["indicators"],
            "cols": cols,
            "province": provinces[prov],
            "rows": rows,
            "series": {"years": simple["series"]["years"], "munis": {c: inc[c] for c in codes if c in inc}},
            "ser": {"keys": series["keys"], "years": series["years"], "munis": {c: ser[c] for c in codes if c in ser}},
        }
    return docs


def build() -> None:
    simple = json.loads((WEB_DATA / "simple.json").read_text(encoding="utf-8"))
    series = json.loads((WEB_DATA / "simple_series.json").read_text(encoding="utf-8"))
    docs = build_docs(simple, series)
    for old in (WEB_DATA / "ficha").glob("*.json"):
        if old.stem not in docs:
            old.unlink()
    for prov, doc in docs.items():
        write_web(f"ficha/{prov}.json", doc)
    print(f"    ficha: {len(docs)} provinces, {sum(len(d['rows']) for d in docs.values())} municipalities")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    folder = Path(web_dir) / "ficha"
    if not folder.is_dir():
        return [("NOTE", "ficha/ no construido (opcional)")]
    out: list[tuple[str, str]] = []
    files = sorted(folder.glob("*.json"))
    out.append(("PASS" if len(files) == PROVINCES else "FAIL", f"ficha/: {len(files)} province files (expected {PROVINCES})"))
    big = [f.name for f in files if f.stat().st_size > MAX_BYTES]
    out.append(("FAIL", f"ficha/: files over {MAX_BYTES} bytes: {big}") if big else ("PASS", f"ficha/: every file under {MAX_BYTES} bytes"))
    simple_path, series_path = Path(web_dir) / "simple.json", Path(web_dir) / "simple_series.json"
    if simple_path.exists() and series_path.exists():
        want = build_docs(json.loads(simple_path.read_text(encoding="utf-8")), json.loads(series_path.read_text(encoding="utf-8")))
        stale = [f.stem for f in files if json.loads(f.read_text(encoding="utf-8")) != want.get(f.stem)]
        missing = sorted(set(want) - {f.stem for f in files})
        out.append(("FAIL", f"ficha/: not equal to simple.json and simple_series.json (rebuild ficha): {stale[:5]} missing {missing[:5]}")
                   if stale or missing else ("PASS", "ficha/: every file equal to simple.json and simple_series.json"))
    return out
