"""INE DIRCE: active companies by municipality and activity group (table 4721, 2025).

Companies per municipality for four rows of the "Grupos CNAE" column: Total, Industria, Construcción and
Comercio, transporte y hostelería. A cell is "" or "." when the INE gives no figure: "." is statistical secrecy and "" in a group row mostly means
no breakdown below about 1,000 inhabitants; both are `None` (sin dato), never 0. The CSV is about 100 MB and is read line by line. The INE counts a company in the municipality of its
head office, not where its establishments are (see docs/DATA_CONTRACTS.md, "Companies (DIRCE)").
"""

from __future__ import annotations

import csv
import urllib.request

from ..core import fetch
from ..core.source import Source, SourceInfo
from .ine import municipal_code, parse_number

CSV_URL = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc/{id}.csv"
TABLE_URL = "https://www.ine.es/jaxiT3/Tabla.htm?t={id}"
TABLE = "4721"
YEAR = "2025"  # floor: the newest edition known when this was written; a newer one is found alone
PROBE_BYTES = 16384
HEADER = ["Totales Territoriales", "Provincias", "Municipios", "Grupos CNAE", "Periodo", "Total"]
GROUPS = {"Total": "total", "Industria": "industry", "F Construcción": "construction",
          "Comercio, transporte y hostelería": "commerce"}
PERIOD_COL = 4
MIN_MUNICIPALITIES = 6000


def newest_period(rows, col: int, floor: str) -> str:
    """Newest 4-digit period in column `col` of `rows`, never older than `floor`."""
    best = floor
    for r in rows:
        if len(r) > col:
            p = r[col].strip()
            if len(p) == 4 and p.isdigit() and p > best:
                best = p
    return best


def probe_period(url: str, col: int, timeout: int = 30) -> str | None:
    """Newest period at the start of the remote CSV (the INE lists periods newest first), or None if it cannot be read.
    Reads only the first bytes; a failure or an HTML page is None, never an error."""
    try:
        req = urllib.request.Request(url, headers={"Range": f"bytes=0-{PROBE_BYTES - 1}", "User-Agent": "hispania-pipeline"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if (r.headers.get("Content-Type") or "").lower().startswith("text/html"):
                return None
            text = r.read(PROBE_BYTES).decode("utf-8-sig", errors="replace")
    except Exception:
        return None
    lines = text.splitlines()[1:-1]  # drop the header and the last (maybe cut) line
    best = None
    for r in csv.reader(lines, delimiter=";"):
        if len(r) > col and len(r[col].strip()) == 4 and r[col].strip().isdigit():
            best = max(best or "0", r[col].strip())
    return best


def cached_period(path, col: int, floor: str) -> str:
    """Newest period of a cached CSV (floor if the file is missing)."""
    if not path.exists():
        return floor
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        next(rd, None)
        return newest_period(rd, col, floor)


def check_header(header: list[str]) -> None:
    got = [h.lstrip("﻿").strip() for h in header]
    if got != HEADER:
        raise ValueError(f"INE table {TABLE}: unexpected header {got!r}, expected {HEADER!r}")


def read_rows(path):
    """Stream the rows of the CSV after validating the header."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f, delimiter=";")
        check_header(next(rd))
        yield from rd


def parse_companies(rows, year: str = YEAR):
    """Rows -> ({code: {"total", "industry", "construction", "commerce": int|None}}, official, extra_codes).

    `official` holds the INE national and provincial totals {"national": n, "provinces": {code: n}} for the check.
    `extra_codes` are the municipal cells whose code is not a 5-digit INE code (never mixed into the municipalities)."""
    munis: dict[str, dict[str, int | None]] = {}
    official = {"national": None, "provinces": {}}
    odd: set[str] = set()
    for r in rows:
        if len(r) != len(HEADER) or r[4].strip() != year:
            continue
        kind = GROUPS.get(r[3].strip())
        if kind is None:
            continue
        nat, prov, muni = r[0].strip(), r[1].strip(), r[2].strip()
        if muni:
            code = municipal_code(muni)
            if code is None:
                odd.add(muni)
                continue
            munis.setdefault(code, {})[kind] = parse_number(r[5])
        elif prov and kind == "total":
            official["provinces"][prov.split(" ", 1)[0]] = parse_number(r[5])
        elif not prov and kind == "total" and nat == "Total Nacional":
            official["national"] = parse_number(r[5])
    return munis, official, sorted(odd)


class IneDirce(Source):
    info = SourceInfo(
        id="ine_dirce",
        title="DIRCE: empresas activas por municipio y grupo de actividad (tabla 4721)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage=TABLE_URL.format(id=TABLE),
        license="Reutilización permitida, también comercial, citando la fuente. Elaboración propia con datos extraídos del "
        "sitio web del INE: www.ine.es. El INE no participa, patrocina ni apoya esta reutilización.",
        description="Empresas activas a 1 de enero de 2025 por municipio (Directorio Central de Empresas, tabla 4721): total y "
        "las de industria, construcción y comercio, transporte y hostelería. Una empresa cuenta en el municipio de su sede.",
        used_for=["Portada: empresas por 1.000 habitantes", "Panel del municipio: peso de comercio y hostelería, industria y construcción"],
    )
    tables = [TABLE]

    def fetch(self, force=False):
        url, dest = CSV_URL.format(id=TABLE), self.raw_dir / f"{TABLE}.csv"
        if not force and not self.offline and dest.exists():
            # The address never changes: the file grows a period. Refresh it only when the INE lists a newer one.
            remote = probe_period(url, PERIOD_COL)
            force = remote is not None and remote > cached_period(dest, PERIOD_COL, YEAR)
        try:
            self.download(url, f"{TABLE}.csv", force=force, expect_binary=False)
        except Exception as exc:
            if not (force and dest.exists()):
                raise
            print(f"    newer edition not downloaded ({exc}); keeping the cached file")

    def process(self):
        path = self.raw_dir / f"{TABLE}.csv"
        year = cached_period(path, PERIOD_COL, YEAR)  # newest edition in the file, never older than YEAR
        munis, official, odd = parse_companies(read_rows(path), year)
        full = sum(1 for m in munis.values() if m.get("total") is not None)
        if full < MIN_MUNICIPALITIES:
            raise ValueError(f"only {full} municipalities with companies in INE table {TABLE} (expected about 6,900)")
        return {
            "vintage": f"INE: Directorio Central de Empresas {year}",
            "_files": [f"{TABLE}.csv"],
            "year": int(year),
            "tables": {TABLE: {"title": "DIRCE: empresas por municipio y grupo de actividad", "period": year,
                               "url": TABLE_URL.format(id=TABLE)}},
            "municipalities": munis,
            "official": official,
            "extra_codes": odd,
            "coverage": {"municipalities_in_file": len(munis), "with_total": full, "extra_codes": len(odd)},
        }
