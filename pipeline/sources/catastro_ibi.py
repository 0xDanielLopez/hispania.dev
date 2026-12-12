"""IBI urbano by town hall, Dirección General del Catastro (Estadísticas, "Series económico-financieras" of the impuestos locales).

One CSV for every year 2008-2025 and every municipality outside País Vasco and Navarra (7,612 per year; those two have their own foral
tax offices). ISO-8859-1, CRLF, `;` separator, text between single quotes, decimal comma, 60 columns. Euros are whole euros.

Only the LATEST `EJERCICIO` is read. Per INE code (CODINE): number of urban receipts (RECIBOS_URBANA), the quota billed (CLIQUIDA_URBANA,
euros), the general rate in percent (TIPO_GENERAL_U) and the surcharge on empty homes in percent (RECARGO_DESOCUPADOS, often empty).
An empty cell is None, never 0. Nothing about people: public bodies and amounts only. Standard library only.
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from ..core.source import Source, SourceInfo

URL = "https://www.catastro.hacienda.gob.es/documentos/estadisticas/economicofinanciera/serie_eco_fin.csv"
PAGE_URL = "https://www.catastro.hacienda.gob.es/es-ES/estadisticas_5.html"
LEGAL_URL = "https://www.catastro.hacienda.gob.es/es-ES/avisolegal.html"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"  # the server refuses bare clients
ATTRIBUTION = "Origen de los datos: Dirección General del Catastro"
FILE = "serie_eco_fin.csv"
HEADER_START = ("EJERCICIO", "CODINE", "MUNINENOMBRE", "CPROV")
HEADER_COLUMNS = 60
FOREAL_PROVINCES = ("01", "20", "48", "31")  # Álava, Gipuzkoa, Bizkaia, Navarra: foral tax offices, not in the file
MIN_MUNICIPALITIES = 7000
RATE_RANGE = (0.1, 1.3)
COLS = {"year": "EJERCICIO", "code": "CODINE", "receipts": "RECIBOS_URBANA", "quota": "CLIQUIDA_URBANA", "rate": "TIPO_GENERAL_U",
        "surcharge": "RECARGO_DESOCUPADOS"}


def _num(text, what: str, *, integer: bool = False):
    """'0,428' -> 0.428; '' -> None; anything that is not a finite number >= 0 is an error."""
    t = (text or "").strip()
    if t == "":
        return None
    try:
        v = float(t.replace(",", "."))
    except ValueError:
        raise ValueError(f"catastro_ibi: unexpected {what} cell {text!r}") from None
    if v != v or v in (float("inf"), float("-inf")) or v < 0:
        raise ValueError(f"catastro_ibi: unexpected {what} cell {text!r}")
    return int(round(v)) if integer else v


def parse(text: str) -> dict:
    """CSV text -> {"year": latest EJERCICIO, "rows": {INE code: {receipts, quota, rate, surcharge}}}; the other years are ignored."""
    reader = csv.reader(io.StringIO(text), delimiter=";", quotechar="'")
    header = next(reader, None)
    if not header or tuple(header[:4]) != HEADER_START or len(header) != HEADER_COLUMNS:
        raise ValueError(f"catastro_ibi: unexpected header {header[:5] if header else header!r} ({len(header or [])} columns)")
    idx = {}
    for k, name in COLS.items():
        if header.count(name) != 1:
            raise ValueError(f"catastro_ibi: column {name} not found exactly once")
        idx[k] = header.index(name)
    body = [r for r in reader if r]
    if not body:
        raise ValueError("catastro_ibi: no data rows")
    for r in body:
        if len(r) != HEADER_COLUMNS or not re.fullmatch(r"\d{4}", r[idx["year"]]):
            raise ValueError(f"catastro_ibi: malformed row {r[:3]!r} ({len(r)} columns)")
    year = max(int(r[idx["year"]]) for r in body)
    rows: dict[str, dict] = {}
    for r in body:
        if int(r[idx["year"]]) != year:
            continue
        code = r[idx["code"]]
        if not re.fullmatch(r"\d{5}", code):
            raise ValueError(f"catastro_ibi: bad INE code {code!r}")
        if code in rows:
            raise ValueError(f"catastro_ibi: {code} twice in {year}")
        rows[code] = {"receipts": _num(r[idx["receipts"]], "receipts", integer=True), "quota": _num(r[idx["quota"]], "quota", integer=True),
                      "rate": _num(r[idx["rate"]], "rate"), "surcharge": _num(r[idx["surcharge"]], "surcharge")}
    return {"year": year, "rows": rows}


def check(parsed: dict) -> None:
    """Sanity of a parsed file; raises ValueError."""
    rows = parsed["rows"]
    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError(f"catastro_ibi: only {len(rows)} municipalities (at least {MIN_MUNICIPALITIES})")
    foral = sorted(c for c in rows if c[:2] in FOREAL_PROVINCES)
    if foral:
        raise ValueError(f"catastro_ibi: codes of the foral provinces {FOREAL_PROVINCES} should not be here: {foral[:3]}")
    bad = sorted(c for c, v in rows.items() if v["rate"] is not None and not (RATE_RANGE[0] <= v["rate"] <= RATE_RANGE[1]))
    if bad:
        raise ValueError(f"catastro_ibi: rate outside {RATE_RANGE}: {bad[:3]}")


class CatastroIbi(Source):
    info = SourceInfo(
        id="catastro_ibi",
        title="Catastro: series económico-financieras del IBI (impuesto sobre bienes inmuebles urbanos)",
        publisher="Dirección General del Catastro (Ministerio de Hacienda)",
        homepage=PAGE_URL,
        license="Reproducción permitida siempre que se cite expresamente su origen (aviso legal del Catastro; no es una licencia CC BY). "
        "No se sugiere que el Catastro participe, patrocine o apoye este trabajo. " + LEGAL_URL,
        description="Recibos, cuota líquida, tipo general y recargo de viviendas desocupadas del IBI urbano de cada municipio, último "
        "ejercicio (2025). Sin País Vasco ni Navarra (haciendas forales). Sin datos personales.",
        used_for=["Datos: IBI urbano (tipo y recibo medio) de cada municipio"],
    )

    def fetch(self, force=False):
        path = self.raw_dir / FILE
        if self.offline:
            if not path.exists():
                raise FileNotFoundError("no Catastro IBI file cached")
            return
        self.download(URL, FILE, force=force, headers={"User-Agent": BROWSER_UA})

    def process(self):
        path = self.raw_dir / FILE
        if not path.exists():
            raise FileNotFoundError("no Catastro IBI file in data/raw/catastro_ibi (run fetch)")
        parsed = parse(path.read_bytes().decode("iso-8859-1"))
        check(parsed)
        return {"year": parsed["year"], "municipalities": [{"code": c, **v} for c, v in sorted(parsed["rows"].items())],
                "vintage": f"Catastro: series económico-financieras, ejercicio {parsed['year']}", "_files": [FILE]}
