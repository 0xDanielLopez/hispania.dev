"""depuradoras.json: the urban waste water treatment plants of Spain (MITECO, questionnaire 2023 of Directive 91/271/EEC) for the front-page layer
"Depuradoras", from the interim `miterd_edar` (see pipeline/sources/miterd_edar.py).

The front page projects `lon`, `lat` itself (as it does for the radars), so the file has no map coordinates.

Format: see docs/DATA_CONTRACTS.md "depuradoras.json". Only names, sizes, loads and the declared performance.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core.store import WEB_DATA, load_interim_payload, write_web
from ..sources.miterd_edar import SIZES

REQUIRES = ["miterd_edar", "gencat_depuradoras", "boja_aglomeraciones", "ura_aglomeraciones", "argos_depuradoras", "pigss_aglomeraciones", "augas_galicia", "mapa_municipios.json"]
PRODUCES = ["depuradoras.json"]

MAX_BYTES = 320_000
EXPECTED = 2139  # 2,357 rows: 35 not active, 183 agglomerations without a plant
TREATMENTS = ["primario", "secundario", "mas_riguroso"]
# In Gran Canaria the positions of the questionnaire are one row off: from Motor Grande to Teror, by name, each plant carries the position of the one before (Motor Grande that of Montaña Blanca, in
# Fuerteventura). Each one takes that of the next, and all nine fall in their municipality; with their own they were 3 to 183 km away (measured on 23-12-2026). The position of the last one, Valsequillo, is lost.
SHIFTED = ["ES5350120051020E", "ES5350330011090E", "ES5350200008040E", "ES5350020002010E", "ES5350160036110E", "ES5350120040010E", "ES5350260048010E", "ES5350160037020E", "ES5350270008070E", "ES5350310020050E"]
# Plants with a position that is not theirs, and no way to know theirs from the questionnaire: not drawn, and named in `meta.sin_posicion`.
MISPLACED = {
    "ES5350310020050E": "Valsequillo: that of Teror", "ES13280790001012E": "La China (Madrid): that of Sur", "ES13281280002010E": "Rozas de Puerto Real: that of Robledo, 27 km away",
    "ES8192800002010E": "Torrejón del Rey-Galápagos: that of El Casar", "ES4070480002020E": "Cala Tarida: in the sea, 33 km away", "ES13280220017010E": "Arroyo Valenoso (Boadilla del Monte): San Martín de la Vega, 30 km away",
    "ES1290040001011E": "Bajo Guadalhorce (Pizarra): the city of Málaga, 17 km away", "ES1410520001010E": "Lantejuela: Osuna, 15 km away",
}
ATTRIBUTION = ("Depuradoras: MITECO, depuradoras de aguas residuales urbanas, cuestionario 2023 de la Directiva 91/271/CEE. "
               "Datos reutilizados según el aviso legal del MITECO (Ley 37/2007), citando la fuente; no es CC BY.")
LICENSE = "Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011)"
SERVES = ("A qué municipios sirve cada planta: Agència Catalana de l'Aigua (Generalitat de Catalunya), Junta de Andalucía, Agencia Vasca del Agua (URA), EPSAR a través de ARGOS (Generalitat Valenciana), "
          "confederaciones hidrográficas, Govern de les Illes Balears, Augas de Galicia y Gobierno de Canarias; la fecha y la licencia de cada una, en la ficha del municipio.")
TERMS = "https://www.miteco.gob.es/es/atencion-al-ciudadano/aviso-legal.html"
SOURCE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/situacion-q2023.html"
NOTE = "El campo `bad` es el cumplimiento que declara cada depuradora en el cuestionario de 2023, no una medición propia. Las filas 'Sistemas de colectores sin depuradora' (aglomeraciones sin planta) no se dibujan: solo se cuentan en counts.sin_depuradora. En nueve plantas de Gran Canaria se corrige la posición, que en el fichero de origen va corrida una fila; las de `sin_posicion` no se dibujan porque llevan la de otra planta o caen lejos de su municipio."


def build_doc(payload: dict, write=lambda code, name: name, serves: dict | None = None) -> dict:
    """`write(code, name)`: how the page writes the name of a plant. `serves`: {plant code: the INE codes it serves, "*" behind those it serves only in part} (depuradoras_municipios.towns_of)."""
    serves = serves or {}
    at = {i[0]: (i[2], i[3]) for i in payload["items"]}
    moved = {a: at[b] for a, b in zip(SHIFTED, SHIFTED[1:]) if a in at and b in at}
    lost = [i for i in payload["items"] if i[0] in MISPLACED]
    drawn = [[*i[:2], *moved.get(i[0], i[2:4]), *i[4:]] for i in payload["items"] if i[0] not in MISPLACED]
    items = [[i[0], write(i[0], i[1]), i[2], i[3], i[4], i[5], SIZES.index(i[6]), None if i[7] is None else TREATMENTS.index(i[7]), i[8], serves.get(i[0], [])] for i in drawn]
    counts = {
        "total": len(items),
        "treatment": {**{t: sum(1 for i in items if i[7] == k) for k, t in enumerate(TREATMENTS)}, "none": sum(1 for i in items if i[7] is None)},
        "bad": {"true": sum(1 for i in items if i[8] is True), "false": sum(1 for i in items if i[8] is False), "null": sum(1 for i in items if i[8] is None)},
        "source_rows": payload["dropped"]["source_rows"],
        "not_active": payload["dropped"]["inactive"],
        "outside_spain": payload["dropped"]["outside_spain"],
        "sin_depuradora": payload["dropped"].get("sin_depuradora", 0),
    }
    return {
        "meta": {"date": payload["date"], "year": payload["year"], "attribution": ATTRIBUTION, "serves": SERVES, "license": LICENSE, "source": SOURCE, "terms": TERMS, "note": NOTE, "counts": counts, "sin_posicion": [[i[0], write(i[0], i[1]), i[8]] for i in lost]},
        "sizes": SIZES,
        "treatments": TREATMENTS,
        "items": items,
    }


def build() -> None:
    from .depuradoras_municipios import load, towns_of, who_serves  # it imports this module
    from .depuradoras_nombres import writer

    payload, *sources = load()
    out = build_doc(payload, writer(), towns_of(payload["items"], who_serves(payload, *sources)[0]))
    write_web("depuradoras.json", out)
    print(f"    depuradoras: {out['meta']['counts']}")


def check(web_dir) -> list[tuple[str, str]]:
    path = Path(web_dir) / "depuradoras.json"
    if not path.exists():
        return [("NOTE", "depuradoras.json not built")]
    try:
        kept = len(load_interim_payload("miterd_edar")["data"]["items"])
    except (FileNotFoundError, KeyError):
        kept = None
    return check_doc(json.loads(path.read_text(encoding="utf-8")), path.stat().st_size, kept)


def check_doc(doc: dict, size: int, kept: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def line(ok: bool, msg: str):
        out.append(("PASS" if ok else "FAIL", msg))

    items, meta = doc.get("items") or [], doc.get("meta") or {}
    is_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    is_i = lambda v: isinstance(v, int) and not isinstance(v, bool)

    def ok_item(s) -> bool:
        return (isinstance(s, list) and len(s) == 10 and isinstance(s[0], str) and bool(s[0]) and isinstance(s[1], str) and bool(s[1].strip())
                and is_n(s[2]) and is_n(s[3]) and -18.5 <= s[2] <= 4.5 and 27.5 <= s[3] <= 44
                and (s[4] is None or (is_i(s[4]) and s[4] >= 0)) and (s[5] is None or (is_i(s[5]) and s[5] >= 0))
                and is_i(s[6]) and 0 <= s[6] < len(SIZES) and (s[7] is None or (is_i(s[7]) and 0 <= s[7] < len(TREATMENTS))) and (s[8] is None or isinstance(s[8], bool))
                and isinstance(s[9], list) and all(isinstance(c, str) and re.fullmatch(r"\d{5}\*?", c) for c in s[9]) and len({c[:5] for c in s[9]}) == len(s[9]))

    bad = [s[0] if isinstance(s, list) and s else s for s in items if not ok_item(s)]
    line(abs(len(items) - EXPECTED) <= EXPECTED * 0.05 and not bad, f"{len(items)} plants (expected {EXPECTED} within 5 %), each named, with a position in Spain and valid size, treatment, `bad` and municipalities" + (f" (bad: {bad[:5]})" if bad else ""))
    lost = meta.get("sin_posicion") or []
    line(kept is None or len(items) + len(lost) == kept, f"the file has the {kept} rows the interim kept, {len(lost)} of them without a position" if kept is not None else "interim not present: row count not compared")
    loud = [s[1] for s in items if isinstance(s, list) and len(s) > 1 and isinstance(s[1], str) and sum(c.isalpha() for c in s[1]) > 3 and s[1] == s[1].upper()]
    line(not loud, f"no name in capitals (bad: {loud[:5]})")
    ids = [s[0] for s in items if isinstance(s, list) and s]
    line(len(ids) == len(set(ids)), "no duplicate codes")
    line(doc.get("sizes") == SIZES and doc.get("treatments") == TREATMENTS, "the size classes and the three treatment levels are the expected ones")
    good = [s for s in items if ok_item(s)]
    c = meta.get("counts", {})
    line(c.get("total") == len(items) and sum((c.get("treatment") or {}).values()) == len(items) and sum((c.get("bad") or {}).values()) == len(items)
         and c.get("bad") == {"true": sum(1 for s in good if s[8] is True), "false": sum(1 for s in good if s[8] is False), "null": sum(1 for s in good if s[8] is None)}, "`counts` match the items")
    line(size <= MAX_BYTES, f"depuradoras.json {size / 1e3:.0f} kB (limit {MAX_BYTES // 1000} kB)")
    line(sum(len(s[9]) > 1 for s in good) > 300 and sum(not s[9] for s in good) < 10 and "Augas de Galicia" in str(meta.get("serves")), "hundreds of plants serve several municipalities, nearly all of them one at least, and `meta.serves` credits who says it")
    line("MITECO" in str(meta.get("attribution")) and "Directiva 91/271/CEE" in str(meta.get("attribution")) and "Ley 37/2007" in str(meta.get("license")) and str(meta.get("source", "")).startswith("https://"),
         "attribution (MITECO, Directiva 91/271/CEE), licence (Ley 37/2007) and an https source in `meta`")
    line("\u2014" not in json.dumps(doc, ensure_ascii=False), "no em dash in the file")
    return out
