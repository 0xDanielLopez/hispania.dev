"""SERPAVI: rent reference prices by municipality (Ministerio de Vivienda y Agenda Urbana, one workbook for 2011-2024).

The Sistema Estatal de Referencia del Precio del Alquiler de Vivienda is a statistical use of tax returns (personal income tax,
form 100) crossed with the cadastre: dwellings let as a main home (lets to relatives left out). The ministry publishes the
whole database as one workbook ("BD Sistema Estatal Índices de Alquiler de Vivienda", sheets CCAA, Provincias, Municipios,
Distritos, Secciones censales; the reCAPTCHA of serpavi.mivau.gob.es is on the viewer only, not on this file). Only the sheet
Municipios is read here: one row per municipality (INE code of the 2021 census) and, for every year 2011-2024, 20 columns:
  - BI_ALVHEPCO_TV{C,U}: how many let dwellings the figures come from, VC = flats (vivienda colectiva), VU = houses
    (unifamiliar o rural).
  - ALQM2_LV_{M,25,75}_V{C,U}: monthly rent per m2 (median, 25th and 75th percentile), EUR.
  - ALQTBID12_{M,25,75}_V{C,U}: monthly rent of the whole dwelling, EUR.
  - SLVM2_{M,25,75}_V{C,U}: floor area, m2.
What the file says and does not say:
  - A figure is published only where at least 10 dwellings of that type were let (checked below): most small municipalities
    have counts and no prices, and an empty cell means "not published", never 0.
  - The tax data of the Basque Country and Navarra (their own tax offices) come in late: Navarra from 2021, Gipuzkoa from
    2022, Araba/Álava and Bizkaia from 2024. Before that their rows are empty.
  - It measures rents declared in force that year (stock of contracts), not asking prices of new listings: lower than the
    listing portals, and slower to move.
  - 2022 writes empty cells as empty text, the other years leave them out: both are None here.
  - One count in the 2011-2024 file is not a count: Valmadrid (50275), flats 2022 = 103.38323643410851 (0 in 2021 and 2023,
    no price that year). A count that is not a whole number is dropped (None) and listed in "bad_counts"; more than
    MAX_BAD_COUNTS of them is an error (a format change to look at).
  - Navarra 2022, monthly rent of the whole flat (ALQTBID12_{M,25,75}_VC_22): the median is below the 25th percentile in 82 of
    the 83 municipalities with a figure (Pamplona: median 491.03, p25 600, p75 715; 2021 and 2023 are coherent, and so is the
    rent per m2 of 2022). Those three values are dropped for every Navarra municipality of 2022 (KNOWN_DEFECTS) and listed in
    "dropped"; any other median outside its percentiles is an error.
Rents per m2 and per dwelling keep two decimals (the file carries float noise such as 8.370000000000001); areas one.
"""

from __future__ import annotations

import re

from ..core.source import Source, SourceInfo
from .dgt_parque import file_date
from .ine_sections import _xlsx_rows

URL = ("https://cdn.mivau.gob.es/portal-web-mivau/vivienda/serpavi/"
       "2026-03_09_bd_SERPAVI_2011-2024%20-%20DEFINITIVO%20WEB_v2.xlsx")
PAGE = "https://www.mivau.gob.es/vivienda/alquila-bien-es-tu-derecho/serpavi"
LICENSE_URL = "https://www.mivau.gob.es/ministerio/aviso-legal"  # read 19-12-2026
RAW = "bd_SERPAVI_2011-2024.xlsx"
SHEET = "Municipios"
YEARS = list(range(2011, 2025))
ID_COLUMNS = {"A": "CPRO", "B": "NPRO", "C": "CUMUN", "D": "NMUN"}
PROVINCE_SHEET = "Provincias"  # one row per province, the same 20 fields a year: the ministry's own province medians
PROVINCE_ID_COLUMNS = {"A": "CPRO", "B": "LITPRO"}
PROVINCES = 52  # 50 provinces, Ceuta and Melilla
# File field (without the _YY year) -> key here, kind. The order is the file's own, repeated once per year.
FIELDS = {
    "BI_ALVHEPCO_TVC": ("n_flat", "int"), "BI_ALVHEPCO_TVU": ("n_house", "int"),
    "ALQM2_LV_M_VC": ("m2_flat", "eur"), "ALQM2_LV_25_VC": ("m2_flat_p25", "eur"), "ALQM2_LV_75_VC": ("m2_flat_p75", "eur"),
    "ALQM2_LV_M_VU": ("m2_house", "eur"), "ALQM2_LV_25_VU": ("m2_house_p25", "eur"), "ALQM2_LV_75_VU": ("m2_house_p75", "eur"),
    "ALQTBID12_M_VC": ("rent_flat", "eur"), "ALQTBID12_25_VC": ("rent_flat_p25", "eur"), "ALQTBID12_75_VC": ("rent_flat_p75", "eur"),
    "ALQTBID12_M_VU": ("rent_house", "eur"), "ALQTBID12_25_VU": ("rent_house_p25", "eur"), "ALQTBID12_75_VU": ("rent_house_p75", "eur"),
    "SLVM2_M_VC": ("area_flat", "m2"), "SLVM2_25_VC": ("area_flat_p25", "m2"), "SLVM2_75_VC": ("area_flat_p75", "m2"),
    "SLVM2_M_VU": ("area_house", "m2"), "SLVM2_25_VU": ("area_house_p25", "m2"), "SLVM2_75_VU": ("area_house_p75", "m2"),
}
MAX_BAD_COUNTS = 3  # counts that are not whole numbers, dropped and listed (1 in the 2011-2024 file)
# (province code, year, measure, dwelling type) whose median and percentiles the file gets wrong: dropped, never used.
KNOWN_DEFECTS = {("31", 2022, "rent", "flat")}
MIN_COUNT = 10  # dwellings: below this the file publishes the count only (checked on every row)
MIN_MUNICIPALITIES = 8000  # rows of the sheet (8,099 in the 2011-2024 file)
MIN_PRICED_LAST_YEAR = 2400  # municipalities with a flat rent per m2 in the last year (2,555 in 2024)
M2_RANGE = (0.5, 40)  # EUR per m2 and month, any municipality and year (2024: 1.84 to 14.63)
ATTRIBUTION = ("Fuente: Ministerio de Vivienda y Agenda Urbana, Sistema Estatal de Referencia del Precio del Alquiler de Vivienda "
               "(SERPAVI), base de datos 2011-2024")


def attribution(fdate: str | None) -> str:
    """The credit the reuse conditions ask for: the source and the date of the last update of the file (when it carries one)."""
    if fdate and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fdate):
        return ATTRIBUTION + f" (fichero actualizado el {fdate[8:10]}-{fdate[5:7]}-{fdate[:4]})."
    return ATTRIBUTION + "."


def parse_value(text, kind: str):
    """A cell: '' or absent -> None (never 0); counts are whole numbers; rents keep two decimals, areas one."""
    t = (text or "").strip()
    if t == "":
        return None
    if kind == "int":
        if not t.isdigit():
            raise ValueError(f"serpavi: unexpected count {text!r}")
        return int(t)
    try:
        v = float(t)
    except ValueError:
        raise ValueError(f"serpavi: unexpected number {text!r}") from None
    if v < 0:
        raise ValueError(f"serpavi: negative value {text!r}")
    return round(v, 2 if kind == "eur" else 1)


def columns(header: dict, ids: dict = ID_COLUMNS) -> dict:
    """Column letter -> (year, key, kind), after checking the header: the id columns (`ids`), then every field of FIELDS for every
    year of YEARS, each exactly once. Anything else in the header is an error (a format change to look at)."""
    for col, head in ids.items():
        if (header.get(col) or "").strip() != head:
            raise ValueError(f"serpavi: column {col} is {header.get(col)!r}, expected {head!r}")
    out, seen = {}, set()
    for col, head in header.items():
        if col in ids:
            continue
        m = re.fullmatch(r"([A-Z0-9_]+)_(\d{2})", (head or "").strip())
        if not m or m.group(1) not in FIELDS or 2000 + int(m.group(2)) not in YEARS:
            raise ValueError(f"serpavi: unexpected column {col} {head!r}")
        year, (key, kind) = 2000 + int(m.group(2)), FIELDS[m.group(1)]
        if (year, key) in seen:
            raise ValueError(f"serpavi: {head!r} twice")
        seen.add((year, key))
        out[col] = (year, key, kind)
    missing = len(YEARS) * len(FIELDS) - len(seen)
    if missing:
        raise ValueError(f"serpavi: {missing} year columns missing from the header")
    return out


def parse_rows(rows, bad_counts: list | None = None) -> dict:
    """{code: {"name", "province", "years": {year: {key: value}}}}; the first row is the header, empty rows are skipped and a
    year with no cell at all is left out. A count that is a number but not a whole one goes to bad_counts as
    [code, year, key, text] and is left out."""
    it = iter(rows)
    cols = columns(next(it, {}))
    towns: dict[str, dict] = {}
    bad = bad_counts if bad_counts is not None else []
    for row in it:
        if not any((v or "").strip() for v in row.values()):
            continue
        code = (row.get("C") or "").strip()
        if not re.fullmatch(r"\d{5}", code) or not code.startswith((row.get("A") or "").strip() or "-"):
            raise ValueError(f"serpavi: bad INE code {code!r} (province {row.get('A')!r})")
        if code in towns:
            raise ValueError(f"serpavi: {code} twice")
        years: dict[int, dict] = {}
        for col, (year, key, kind) in cols.items():
            text = row.get(col)
            if kind == "int" and re.fullmatch(r"\d+\.\d+", (text or "").strip()):
                bad.append([code, year, key, text.strip()])
                continue
            v = parse_value(text, kind)
            if v is not None:
                years.setdefault(year, {})[key] = v
        towns[code] = {"name": (row.get("D") or "").strip(), "province": (row.get("B") or "").strip(),
                       "years": {y: years[y] for y in sorted(years)}}
    if len(bad) > MAX_BAD_COUNTS:
        raise ValueError(f"serpavi: {len(bad)} counts are not whole numbers (at most {MAX_BAD_COUNTS}): {bad[:5]}")
    return towns


def parse_provinces(rows) -> dict:
    """{province code: {"name", "years": {year: {key: value}}}} from the sheet Provincias: the ministry's medians for the whole
    province (not a mean of the municipalities). Same header check and cells as parse_rows; a count that is not a whole number
    is an error here (none in the 2011-2024 file)."""
    it = iter(rows)
    cols = columns(next(it, {}), PROVINCE_ID_COLUMNS)
    out: dict[str, dict] = {}
    for row in it:
        if not any((v or "").strip() for v in row.values()):
            continue
        code = (row.get("A") or "").strip()
        if not re.fullmatch(r"\d{2}", code) or not 1 <= int(code) <= PROVINCES:
            raise ValueError(f"serpavi: bad province code {code!r}")
        if code in out:
            raise ValueError(f"serpavi: province {code} twice")
        years: dict[int, dict] = {}
        for col, (year, key, kind) in cols.items():
            v = parse_value(row.get(col), kind)
            if v is not None:
                years.setdefault(year, {})[key] = v
        out[code] = {"name": (row.get("B") or "").strip(), "years": {y: years[y] for y in sorted(years)}}
    return out


def drop_known_defects(towns: dict) -> list:
    """Removes the median and percentiles of KNOWN_DEFECTS; returns [[code, year, measure, type], ...] for what was there."""
    dropped = []
    for code, t in towns.items():
        for prov, year, what, kind in KNOWN_DEFECTS:
            y = t["years"].get(year)
            if not code.startswith(prov) or not y:
                continue
            keys = [f"{what}_{kind}{s}" for s in ("", "_p25", "_p75")]
            if any(k in y for k in keys):
                for k in keys:
                    y.pop(k, None)
                dropped.append([code, year, what, kind])
    return dropped


def verify(towns: dict, provinces: dict | None = None) -> None:
    if len(towns) < MIN_MUNICIPALITIES:
        raise ValueError(f"serpavi: only {len(towns)} municipalities (expected about 8,099)")
    if provinces is not None:
        if len(provinces) != PROVINCES:
            raise ValueError(f"serpavi: {len(provinces)} provinces (expected {PROVINCES})")
        unpriced = sorted(c for c, p in provinces.items() if p["years"].get(YEARS[-1], {}).get("m2_flat") is None)
        if unpriced:
            raise ValueError(f"serpavi: provinces without a flat rent in {YEARS[-1]}: {unpriced}")
    for code, t in list(towns.items()) + [("p" + c, p) for c, p in (provinces or {}).items()]:
        for year, y in t["years"].items():
            for kind in ("flat", "house"):
                n, med = y.get("n_" + kind), y.get("m2_" + kind)
                if med is None:
                    continue
                if n is None or n < MIN_COUNT:
                    raise ValueError(f"serpavi: {code} {year} has a {kind} price from {n} dwellings (published from {MIN_COUNT})")
                if not M2_RANGE[0] <= med <= M2_RANGE[1]:
                    raise ValueError(f"serpavi: {code} {year} {kind} rent {med} EUR/m2 outside {M2_RANGE}")
                for what in ("m2", "rent", "area"):
                    lo, mid, hi = (y.get(f"{what}_{kind}{s}") for s in ("_p25", "", "_p75"))
                    if None not in (lo, mid, hi) and not lo - 0.01 <= mid <= hi + 0.01:
                        raise ValueError(f"serpavi: {code} {year} {what} {kind}: median {mid} outside p25 {lo} - p75 {hi}")
    last = sum(1 for t in towns.values() if t["years"].get(YEARS[-1], {}).get("m2_flat") is not None)
    if last < MIN_PRICED_LAST_YEAR:
        raise ValueError(f"serpavi: only {last} municipalities with a flat rent in {YEARS[-1]} (expected about 2,555)")


class Serpavi(Source):
    info = SourceInfo(
        id="serpavi",
        title="SERPAVI: Sistema Estatal de Referencia del Precio del Alquiler de Vivienda (base de datos 2011-2024)",
        publisher="Ministerio de Vivienda y Agenda Urbana",
        homepage=PAGE,
        license="Reutilización permitida, también comercial, con las condiciones del aviso legal del Ministerio de Vivienda y "
        "Agenda Urbana (" + LICENSE_URL + "): no desnaturalizar el contenido de la información, citar la fuente y mencionar la "
        "fecha de la última actualización de los documentos.",
        description="Alquiler mensual por m2, del piso entero y superficie (mediana y percentiles 25 y 75) de las viviendas "
        "alquiladas como vivienda habitual, por municipio y año (2011-2024), pisos y casas por separado, a partir de las "
        "declaraciones de la renta y del catastro. Solo se publica con 10 viviendas o más de cada tipo: celda vacía = sin dato, "
        "nunca 0. País Vasco y Navarra llegan tarde (Navarra 2021, Gipuzkoa 2022, Álava y Bizkaia 2024). Son alquileres "
        "declarados en vigor, no precios de anuncios.",
        used_for=["Ficha del municipio (Servicios y cuentas): alquiler mensual por m2 de pisos y casas y del piso entero, último año, "
                  "con la mediana de su provincia (alquiler.json); en nivel, aparte de la subida del índice del INE (IPVA)"],
    )

    def fetch(self, force: bool = False):
        self.download(URL, RAW, force=force, expect_binary=True)

    def process(self) -> dict:
        path = self.raw_dir / RAW
        if not path.exists():
            raise FileNotFoundError("no SERPAVI file in data/raw/serpavi - run: uv run python -m pipeline fetch serpavi")
        bad: list = []
        towns = parse_rows(_xlsx_rows(path, SHEET), bad)
        provinces = parse_provinces(_xlsx_rows(path, PROVINCE_SHEET))
        dropped = drop_known_defects(towns)
        verify(towns, provinces)
        priced = {y: sum(1 for t in towns.values() if t["years"].get(y, {}).get("m2_flat") is not None) for y in YEARS}
        fdate = file_date(path)
        print(f"    {len(towns)} municipalities; with a flat rent per m2: {priced[YEARS[0]]} in {YEARS[0]}, "
              f"{priced[YEARS[-1]]} in {YEARS[-1]}; counts dropped: {bad}; known defects dropped: {len(dropped)}")
        return {
            "vintage": f"SERPAVI, base de datos {YEARS[0]}-{YEARS[-1]}",
            "_files": [RAW], "years": YEARS, "file_date": fdate, "attribution": attribution(fdate),
            "municipalities": towns, "provinces": provinces,
            "coverage": {"municipalities": len(towns), "priced_flat": priced, "bad_counts": bad, "dropped": dropped},
        }
