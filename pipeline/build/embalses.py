"""embalses.json: the reservoirs of peninsular Spain and how full they are in the latest weekly bulletin (MITECO, Boletín
Hidrológico) for the front-page layer "Embalses", from the interim `miteco_embalses` (see pipeline/sources/miteco_embalses.py).

The front page projects `lon`, `lat` itself (as it does for the gauging stations), so the file has no map coordinates.
The totals in `meta` are the sums of ALL the reservoirs of the bulletin (the same figure MITECO publishes as "la reserva
hídrica"), never of the drawn points only. It is a weekly snapshot: refresh with `fetch miteco_embalses --force`.

Format: see docs/DATA_CONTRACTS.md "embalses.json".
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.store import load_interim_payload, write_web
from ..sources.miteco_embalses import USE_LIST

REQUIRES = ["miteco_embalses"]
PRODUCES = ["embalses.json"]

MAX_BYTES = 60_000
EXPECTED_RANGE = (340, 420)
ATTRIBUTION = ("Origen de los datos: MITECO, Boletín Hidrológico semanal (datos provisionales). "
               "Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.")
LICENSE = "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)"
TERMS = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
SOURCE = "https://www.miteco.gob.es/es/agua/temas/evaluacion-de-los-recursos-hidricos/boletin-hidrologico.html"
NOTE = ("Embalses de la España peninsular del boletín (sin Baleares ni Canarias). Capacidad y agua embalsada en hm³; "
        "el porcentaje es agua embalsada / capacidad. Un dato por semana: es una foto de esa semana, no un dato en directo.")


def pct(stored: float, cap: float) -> float:
    return round(100 * stored / cap, 1)


def build_doc(payload: dict) -> dict:
    # the bulletin areas (ámbitos) are listed once, the items point to them by index
    areas = sorted({i[4] for i in payload["items"] if i[4]})
    items = [[i[0], i[1], i[2], i[3], areas.index(i[4]) if i[4] else None, i[5], i[6], i[7], i[8]] for i in payload["items"]]
    cap, stored = sum(i[6] for i in items), sum(i[7] for i in items)
    by_area = []
    for n, a in enumerate(areas):
        c = sum(i[6] for i in items if i[4] == n)
        s = sum(i[7] for i in items if i[4] == n)
        by_area.append({"name": a, "count": sum(1 for i in items if i[4] == n), "capacity": round(c, 2), "stored": round(s, 2), "pct": pct(s, c)})
    totals = {"count": len(items), "capacity": round(cap, 2), "stored": round(stored, 2), "pct": pct(stored, cap),
              "source_rows": payload["dropped"]["source_rows"], "left_out": payload["dropped"]["outside_box"] + payload["dropped"]["no_capacity"]}
    return {
        "meta": {"week": payload["week"], "attribution": ATTRIBUTION, "license": LICENSE, "source": SOURCE, "terms": TERMS, "note": NOTE, "totals": totals},
        "areas": by_area,
        "uses": USE_LIST,
        "items": items,
    }


def build() -> None:
    out = build_doc(load_interim_payload("miteco_embalses")["data"])
    write_web("embalses.json", out)
    t = out["meta"]["totals"]
    print(f"    embalses: {t['count']} reservoirs, {t['stored']:.0f} of {t['capacity']:.0f} hm3 ({t['pct']} %), week {out['meta']['week']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "embalses.json"
    if not path.exists():
        return [("NOTE", "embalses.json not built")]
    try:
        kept = len(load_interim_payload("miteco_embalses")["data"]["items"])
    except (FileNotFoundError, KeyError):
        kept = None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, kept)


def check_doc(doc: dict, size: int, kept: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta, areas = doc.get("items") or [], doc.get("meta") or {}, doc.get("areas") or []
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    is_i = lambda v: isinstance(v, int) and not isinstance(v, bool)

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 9 and is_i(s[0]) and isinstance(s[1], str) and bool(s[1].strip())
                and is_n(s[2]) and is_n(s[3]) and -9.6 <= s[2] <= 3.5 and 35.8 <= s[3] <= 43.95
                and is_i(s[4]) and 0 <= s[4] < len(areas) and is_i(s[5]) and 0 <= s[5] < len(USE_LIST)
                and is_n(s[6]) and s[6] > 0 and is_n(s[7]) and 0 <= s[7] <= s[6] * 1.2 and (s[8] is None or is_n(s[8])))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(EXPECTED_RANGE[0] <= len(items) <= EXPECTED_RANGE[1] and not bad,
         f"{len(items)} reservoirs (expected {EXPECTED_RANGE[0]}-{EXPECTED_RANGE[1]}), each named, in the peninsula, with an area, a use, a capacity and stored water up to 120 % of it" + (f" (bad: {bad[:5]})" if bad else ""))
    line(kept is None or len(items) == kept, f"the file has the {kept} rows the interim kept" if kept is not None else "interim not present: row count not compared")
    line(len({s[0] for s in items if isinstance(s, list) and s}) == len(items), "no duplicate reservoir id")
    line(doc.get("uses") == USE_LIST, "the two uses are the expected ones")
    good = [s for s in items if ok_item(s)]
    t = meta.get("totals") or {}
    cap, stored = sum(s[6] for s in good), sum(s[7] for s in good)
    line(t.get("count") == len(items) and is_n(t.get("capacity")) and abs(t["capacity"] - cap) < 0.5 and is_n(t.get("stored")) and abs(t["stored"] - stored) < 0.5
         and cap > 0 and t.get("pct") == round(100 * stored / cap, 1), "`totals` are the sums of all the reservoirs")
    line(all(a.get("count") == sum(1 for s in good if s[4] == n) and abs(a.get("capacity", 0) - sum(s[6] for s in good if s[4] == n)) < 0.5 for n, a in enumerate(areas)),
         "`areas` match the items")
    line(isinstance(meta.get("week"), str) and len(meta["week"]) == 10 and meta["week"][4] == "-", "the bulletin week is a date")
    line(size <= MAX_BYTES, f"embalses.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line("MITECO" in str(meta.get("attribution")) and "Boletín Hidrológico" in str(meta.get("attribution")) and "Ley 37/2007" in str(meta.get("license")) and str(meta.get("source", "")).startswith("https://"),
         "attribution (MITECO, Boletín Hidrológico), licence (Ley 37/2007) and an https source in `meta`")
    line("—" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out
