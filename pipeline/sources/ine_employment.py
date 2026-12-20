"""INE census: population aged 16 or more by activity status (Censo anual, tables 67078 and 67080, 2024).

Employed, unemployed and inactive residents of each municipality, both sexes. Table 67078 covers municipalities of 500
inhabitants or more (all ages, so only "16 y más años" is kept), table 67080 those of 50 to 500 (16 or more, no age
column). Smaller municipalities are not published. The files are read line by line (67078 is about 158 MB).
This is the census unemployment, measured on everyone aged 16 or more: NOT the SEPE registered unemployment.
"""

from __future__ import annotations

import csv

from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number
from .ine_dirce import cached_period, probe_period

CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
BIG_TABLE = "67078"  # municipalities of 500 inhabitants or more
SMALL_TABLE = "67080"  # municipalities of 50 to 500 inhabitants
YEAR = "2024"  # floor: the newest edition known when this was written; a newer one is found alone
PERIOD_COL = {BIG_TABLE: 4, SMALL_TABLE: 3}
AGE = "16 y más años"
HEADERS = {
    BIG_TABLE: ["Municipios de 500 habitantes o más", "Sexo", "Edad", "Relación con la actividad", "Periodo", "Total"],
    SMALL_TABLE: ["Municipios entre 50 y 500 habitantes", "Sexo", "Relación con la actividad", "Periodo", "Total"],
}
STATUS = {"Total": "total", "Ocupado/a": "employed", "Parado/a": "unemployed", "Inactivo/a": "inactive"}
MIN_MUNICIPALITIES = 7000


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


def parse_activity(rows, table: str, year: str = YEAR) -> dict[str, dict[str, int | None]]:
    """Rows -> {code: {"total", "employed", "unemployed", "inactive": int|None}} for sex Total, age 16 or more, one year.
    A secret or blank value is None (never 0)."""
    big = table == BIG_TABLE
    n = len(HEADERS[table])
    out: dict[str, dict[str, int | None]] = {}
    for r in rows:
        if len(r) != n or r[1].strip() != "Total":
            continue
        if big and r[2].strip() != AGE:
            continue
        status, period, value = r[3 if big else 2].strip(), r[4 if big else 3].strip(), r[n - 1]
        kind = STATUS.get(status)
        if kind is None or period != year:
            continue
        code = municipal_code(r[0])
        if code is not None:
            out.setdefault(code, {})[kind] = parse_number(value)
    return out


def mismatches(munis: dict) -> list[str]:
    """Codes whose employed + unemployed + inactive do not add up to the total (all four present)."""
    bad = []
    for code, m in munis.items():
        parts = [m.get(k) for k in ("employed", "unemployed", "inactive")]
        if m.get("total") is not None and None not in parts and sum(parts) != m["total"]:
            bad.append(code)
    return sorted(bad)


class IneEmployment(Source):
    info = SourceInfo(
        id="ine_employment",
        title="Censo: población de 16 años o más por relación con la actividad (ocupados, parados, inactivos)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=BIG_TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Ocupados, parados e inactivos de 16 años o más residentes en cada municipio de 50 habitantes o más "
        "(Censo anual de población, tablas 67078 y 67080), ambos sexos. No es el paro registrado del SEPE.",
        used_for=["Portada: tasa de paro del Censo", "Panel del municipio: tasa de empleo"],
    )
    tables = [BIG_TABLE, SMALL_TABLE]

    def fetch(self, force=False):
        # The addresses never change: each file grows a period. Refresh both when the INE lists a newer one in either.
        urls = {t: CSV_URL.format(id=t) for t in self.tables}
        if not force and not self.offline and all((self.raw_dir / f"{t}.csv").exists() for t in self.tables):
            for t in self.tables:
                remote = probe_period(urls[t], PERIOD_COL[t])
                if remote is not None and remote > cached_period(self.raw_dir / f"{t}.csv", PERIOD_COL[t], YEAR):
                    force = True
        for t in self.tables:
            dest = self.raw_dir / f"{t}.csv"
            try:
                self.download(urls[t], f"{t}.csv", force=force, expect_binary=False)
            except Exception as exc:
                if not (force and dest.exists()):
                    raise
                print(f"    newer edition of {t} not downloaded ({exc}); keeping the cached file")

    def process(self):
        # One period for both tables: the newest both files hold, never older than YEAR.
        year = min(cached_period(self.raw_dir / f"{t}.csv", PERIOD_COL[t], YEAR) for t in self.tables)
        big = parse_activity(read_rows(self.raw_dir / f"{BIG_TABLE}.csv", BIG_TABLE), BIG_TABLE, year)
        small = parse_activity(read_rows(self.raw_dir / f"{SMALL_TABLE}.csv", SMALL_TABLE), SMALL_TABLE, year)
        munis = {c: (big.get(c) or small[c]) for c in sorted(set(big) | set(small))}
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} municipalities in INE tables {BIG_TABLE}/{SMALL_TABLE} (expected about 7,560)")
        full = sum(1 for m in munis.values() if None not in (m.get("employed"), m.get("unemployed")))
        return {
            "vintage": f"INE: Censo anual de población, relación con la actividad {year}",
            "_files": [f"{t}.csv" for t in self.tables],
            "year": int(year),
            "tables": {
                BIG_TABLE: {"title": "Censo: relación con la actividad, municipios de 500 habitantes o más", "period": year,
                            "url": TABLE_URL.format(id=BIG_TABLE)},
                SMALL_TABLE: {"title": "Censo: relación con la actividad, municipios de 50 a 500 habitantes", "period": year,
                              "url": TABLE_URL.format(id=SMALL_TABLE)}},
            "municipalities": munis,
            "coverage": {"big": len(big), "small": len(small), "overlap": len(set(big) & set(small)),
                         "with_employed_and_unemployed": full, "sum_mismatches": len(mismatches(munis))},
        }
