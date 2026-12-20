"""INE Atlas de distribución de renta de los hogares, two more tables (2024): inequality and sources of income.

Table 37677: Gini index and P80/P20 ratio per municipality. Table 30825: share of the income that comes from each of five
sources (salary, pensions, unemployment benefits, other benefits, other income). Both have the layout of the other Atlas
tables (columns Municipios, Distritos, Secciones, indicator, Periodo, Total); only municipal rows are kept. The files are
read line by line (hundreds of MB). A blank or secret cell is None (never 0).
"""

from __future__ import annotations

import csv
import re
import urllib.request

from ..core import fetch
from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
GINI_TABLE = "37677"
MIX_TABLE = "30825"
YEAR = "2024"  # floor: the newest period known when this was written
HEAD_BYTES = 65536
PERIOD_RE = re.compile(r"^\d{4}$")
HEADERS = {
    GINI_TABLE: ["Municipios", "Distritos", "Secciones", "Indicadores de renta media", "Periodo", "Total"],
    MIX_TABLE: ["Municipios", "Distritos", "Secciones", "Distribución por fuente de ingresos", "Periodo", "Total"],
}
GINI_LABELS = {"Índice de Gini": "gini", "Distribución de la renta P80/P20": "p80p20"}
MIX_LABELS = {
    "Fuente de ingreso: salario": "salary",
    "Fuente de ingreso: pensiones": "pensions",
    "Fuente de ingreso: prestaciones por desempleo": "unemployment",
    "Fuente de ingreso: otras prestaciones": "benefits",
    "Fuente de ingreso: otros ingresos": "other",
}
MIN_MUNICIPALITIES = {GINI_TABLE: 6000, MIX_TABLE: 6000}


def check_header(table: str, header: list[str]) -> None:
    got = [h.lstrip("﻿").strip() for h in header]
    if got != HEADERS[table]:
        raise ValueError(f"INE table {table}: unexpected header {got!r}, expected {HEADERS[table]!r}")


def read_rows(path, table: str):
    """Stream the rows of the CSV after validating the header."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        check_header(table, next(rd))
        yield from rd


def parse_atlas(rows, table: str, year: str = YEAR) -> dict[str, dict[str, float | int | None]]:
    """Rows -> {code: {key: value | None}} for municipal rows (no district or section) of one year. Unknown labels are ignored."""
    labels = GINI_LABELS if table == GINI_TABLE else MIX_LABELS
    n = len(HEADERS[table])
    out: dict[str, dict[str, float | int | None]] = {}
    for r in rows:
        if len(r) != n or r[1].strip() or r[2].strip() or r[4].strip() != year:
            continue
        key = labels.get(r[3].strip())
        code = municipal_code(r[0])
        if key is None or code is None:
            continue
        out.setdefault(code, {})[key] = parse_number(r[5])
    return out


def newest_period(head: bytes) -> str | None:
    """Newest period in the first bytes of a table CSV. The INE lists the newest period first inside each municipality."""
    best = None
    for line in head.decode("utf-8-sig", errors="replace").splitlines()[1:-1]:  # the last line may be cut
        cells = line.split(";")
        if len(cells) == 6 and cells[1] == "" and cells[2] == "" and PERIOD_RE.match(cells[4].strip()):
            best = max(best or "", cells[4].strip())
    return best


def cached_period(path) -> str | None:
    try:
        with open(path, "rb") as f:
            return newest_period(f.read(HEAD_BYTES))
    except OSError:
        return None


def remote_period(table: str, timeout: int = 30) -> str | None:
    """Newest period the INE serves today (ranged GET of the file head); None on any failure or an HTML answer."""
    try:
        req = fetch._request(CSV_URL.format(id=table), "GET", {"Range": f"bytes=0-{HEAD_BYTES - 1}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if (r.headers.get("Content-Type") or "").lower().startswith("text/html"):
                return None
            return newest_period(r.read(HEAD_BYTES))
    except Exception:
        return None


class _AtlasTable(Source):
    table = ""

    def _csv(self):
        return self.raw_dir / f"{self.table}.csv"

    def _year(self) -> str:
        """Newest period in the cached file, never below the floor YEAR."""
        return max(YEAR, cached_period(self._csv()) or "")

    def fetch(self, force=False):
        url, rel = CSV_URL.format(id=self.table), f"{self.table}.csv"
        if not force and self._csv().exists() and not fetch.OFFLINE:
            # The file holds every period under one URL: re-download only when the INE serves a newer one.
            newer = remote_period(self.table)
            if newer and newer > self._year():
                print(f"    INE table {self.table}: new period {newer}")
                try:
                    self.download(url, rel, force=True, expect_binary=False)
                except Exception as exc:  # keep the cached edition
                    print(f"    ! {self.table}: refresh failed ({exc}); keeping the cached file")
            return
        self.download(url, rel, force=force, expect_binary=False)

    def _process(self, title: str):
        year = self._year()
        munis = parse_atlas(read_rows(self._csv(), self.table), self.table, year)
        if len(munis) < MIN_MUNICIPALITIES[self.table]:
            raise ValueError(f"only {len(munis)} municipalities in INE table {self.table}")
        keys = list((GINI_LABELS if self.table == GINI_TABLE else MIX_LABELS).values())
        return {
            "vintage": f"INE: Atlas de distribución de renta de los hogares {year}, tabla {self.table}",
            "_files": [f"{self.table}.csv"],
            "year": int(year),
            "tables": {self.table: {"title": title, "period": year, "url": TABLE_URL.format(id=self.table)}},
            "municipalities": dict(sorted(munis.items())),
            "coverage": {"municipalities": len(munis),
                         **{k: sum(1 for m in munis.values() if m.get(k) is not None) for k in keys}},
        }


class IneGini(_AtlasTable):
    table = GINI_TABLE
    info = SourceInfo(
        id="ine_gini",
        title="Atlas de renta: índice de Gini y relación P80/P20 por municipio",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=GINI_TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Desigualdad de la renta de los hogares de cada municipio (Atlas de distribución de renta, tabla 37677, 2024): "
        "índice de Gini y cuántas veces es la renta que abre el 20 % más rico la que cierra el 20 % más pobre (cociente P80/P20 de percentiles, no de sumas de renta).",
        used_for=["Portada: desigualdad de la renta (índice de Gini)", "Panel del municipio: P80/P20"],
    )

    def process(self):
        return self._process("Atlas de distribución de renta de los hogares: indicadores de desigualdad (Gini y P80/P20)")


class IneIncomeSources(_AtlasTable):
    table = MIX_TABLE
    info = SourceInfo(
        id="ine_income_sources",
        title="Atlas de renta: origen de los ingresos por municipio",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=MIX_TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Porcentaje de la renta de cada municipio que viene de salarios, pensiones, prestaciones por desempleo, "
        "otras prestaciones y otros ingresos (Atlas de distribución de renta, tabla 30825, 2024).",
        used_for=["Portada: ingresos que vienen de pensiones", "Panel del municipio: reparto entre las cinco fuentes"],
    )

    def process(self):
        return self._process("Atlas de distribución de renta de los hogares: distribución por fuente de ingresos")
