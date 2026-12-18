"""DGT: vehicle fleet by municipality (one XLSX per year, "Datos municipales - información general").

The Dirección General de Tráfico publishes, in "DGT en cifras" > Información municipal, one workbook per year with a row per
municipality (INE code + name): population, drivers, the registered fleet by type (mopeds, motorcycles, cars, vans, trucks and
the total), its age, its fuel and its environmental label (B, C, ECO, 0, none). It is a stock (vehicles registered with that
municipality as their address), not new registrations, and it is already an aggregate: no plates, no owners.
What the file says and does not say:
  - A vehicle counts where it is domiciled, not where it is driven. Rental and company fleets are domiciled where the company
    says (often a small municipality with a low vehicle tax): a few villages have tens of thousands of cars. That is the file,
    not an error, so nothing here clamps it; a page must say "vehículos domiciliados".
  - A municipality created recently (codes 9xx) can still have its vehicles under the municipality it split from: three of them
    have every vehicle cell empty in 2025 (Usansolo, Fuente Carreteros, Pueblonuevo de Miramontes) and some have a fraction of
    their fleet. Empty cell -> None, never 0.
  - One row per province "(Municipio Sin Especificar)" (code PP000) holds the vehicles without a municipality: kept apart.
Only the columns a page may use are kept (population, cars, total fleet, the age of the cars, electrified vehicles and the
environmental labels); sex and driver counts are left out.
"""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET
import zipfile

from ..core import fetch
from ..core.source import Source, SourceInfo
from .ine_sections import _xlsx_rows

URL = ("https://www.dgt.es/export/sites/web-DGT/.galleries/downloads/dgt-en-cifras/informacion_municipal/Datos-municipales-general/"
       "DatosMunicipalesGeneral_{year}.xlsx")
PAGE = "https://datos.gob.es/es/catalogo/e00130502-datos-municipales-informacion-general-{year}"
FIRST_YEAR = 2021  # the oldest file of the series checked on 18-12-2026
RAW_RE = re.compile(r"^DatosMunicipalesGeneral_(\d{4})\.xlsx$")
# Column letter -> (header written in the file, key here, kind). The header is checked cell by cell before reading a row.
COLUMNS = {
    "A": ("Código INE", "code", "code"),
    "B": ("Municipio", "name", "text"),
    "E": ("Población Total", "pop", "int"),
    "M": ("Parque Turismos", "cars", "int"),
    "P": ("Parque Total", "vehicles", "int"),
    "AQ": ("Antigüedad Media de Turismos", "cars_age", "float"),
    "AV": ("Electrificado", "electrified", "int"),
    "AZ": ("Distintivo B", "label_b", "int"),
    "BA": ("Distintivo C", "label_c", "int"),
    "BB": ("Distintivo ECO", "label_eco", "int"),
    "BC": ("Distintivo 0", "label_0", "int"),
    "BD": ("Sin Distintivo", "no_label", "int"),
}
COUNTS = [k for _, k, kind in COLUMNS.values() if kind == "int" and k != "pop"]
MIN_MUNICIPALITIES = 8000
CARS_AGE_RANGE = (0.5, 30)  # years, mean age of the cars of one municipality (2025: 1.6 in Escorca, a rental fleet, to 22.1)
NATION_CARS_PER_1000 = (400, 700)  # 525 in the 2025 file
LABEL_SLACK = 5  # vehicles: labels may exceed the fleet by this much (one row by 1 in 2025)
ATTRIBUTION = "Origen de los datos: Dirección General de Tráfico (DGT), Datos municipales - información general {year}"
LICENSE_URL = "https://datos.gob.es/es/aviso-legal"  # the licence of the DGT dataset in the datos.gob.es catalogue (read 18-12-2026)


def attribution(year: int, file_date: str | None) -> str:
    """The credit the reuse conditions ask for: the source and the date of the last update of the file (when it carries one)."""
    if file_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", file_date):
        return ATTRIBUTION.format(year=year) + f" (fichero actualizado el {file_date[8:10]}-{file_date[5:7]}-{file_date[:4]})."
    return ATTRIBUTION.format(year=year) + "."


def _norm(text) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def parse_value(text, kind: str):
    """A cell: '' -> None (never 0); counts are whole numbers; the age keeps two decimals. Anything else is an error."""
    t = _norm(text)
    if t == "":
        return None
    if kind == "int":
        if not t.isdigit():
            raise ValueError(f"dgt_parque: unexpected count {text!r}")
        return int(t)
    if kind == "float":
        try:
            return round(float(t), 2)
        except ValueError:
            raise ValueError(f"dgt_parque: unexpected number {text!r}") from None
    return t


def check_header(row: dict) -> None:
    for col, (head, _, _) in COLUMNS.items():
        if _norm(row.get(col)) != head:
            raise ValueError(f"dgt_parque: column {col} is {row.get(col)!r}, expected {head!r}")


def parse_rows(rows) -> dict:
    """{"municipalities": {code: {pop, cars, vehicles, ...}}, "unspecified": {vehicles, cars}}; the first row is the header."""
    it = iter(rows)
    check_header(next(it, {}))
    towns: dict[str, dict] = {}
    unspecified = {"vehicles": 0, "cars": 0}
    for row in it:
        code = _norm(row.get("A"))
        if not code:
            continue
        if not re.fullmatch(r"\d{5}", code):
            raise ValueError(f"dgt_parque: bad INE code {code!r}")
        rec = {key: parse_value(row.get(col), kind) for col, (_, key, kind) in COLUMNS.items() if key not in ("code", "name")}
        if code.endswith("000"):  # "(Municipio Sin Especificar)" of a province
            unspecified["vehicles"] += rec["vehicles"] or 0
            unspecified["cars"] += rec["cars"] or 0
            continue
        if code in towns:
            raise ValueError(f"dgt_parque: {code} twice")
        towns[code] = {"name": _norm(row.get("B")), **rec}
    return {"municipalities": towns, "unspecified": unspecified}


def nation(towns: dict) -> dict:
    """Sums over the municipalities with a figure (sum over sum, never a mean of ratios)."""
    out = {k: sum(t[k] for t in towns.values() if t[k] is not None) for k in ["pop"] + COUNTS}
    out["cars_per_1000"] = round(out["cars"] / out["pop"] * 1000, 1)
    return out


def verify(d: dict) -> None:
    towns = d["municipalities"]
    if len(towns) < MIN_MUNICIPALITIES:
        raise ValueError(f"dgt_parque: only {len(towns)} municipalities (expected about 8,132)")
    for code, t in towns.items():
        if t["pop"] is None or t["pop"] <= 0:
            raise ValueError(f"dgt_parque: {code} without population")
        if t["cars_age"] is not None and not CARS_AGE_RANGE[0] <= t["cars_age"] <= CARS_AGE_RANGE[1]:
            raise ValueError(f"dgt_parque: {code} mean car age {t['cars_age']} outside {CARS_AGE_RANGE}")
        if t["vehicles"] is not None and t["cars"] is not None and t["cars"] > t["vehicles"]:
            raise ValueError(f"dgt_parque: {code} has more cars than vehicles")
        labels = [t[k] for k in ("label_b", "label_c", "label_eco", "label_0", "no_label")]
        # labels never cover more than the fleet, give or take the file's own rounding (2025: Benifato 191 labels, 190 vehicles)
        if t["vehicles"] is not None and None not in labels and sum(labels) > t["vehicles"] + LABEL_SLACK:
            raise ValueError(f"dgt_parque: {code} labels add up to more than its fleet")
    n = nation(towns)
    if not NATION_CARS_PER_1000[0] <= n["cars_per_1000"] <= NATION_CARS_PER_1000[1]:
        raise ValueError(f"dgt_parque: {n['cars_per_1000']} cars per 1,000 people in Spain, outside {NATION_CARS_PER_1000}")


def file_date(path) -> str | None:
    """Date (YYYY-MM-DD) the workbook was last saved, from its docProps; None if the file has none."""
    try:
        with zipfile.ZipFile(path) as zf:
            root = ET.fromstring(zf.read("docProps/core.xml"))
    except (KeyError, OSError, ET.ParseError, zipfile.BadZipFile):
        return None
    for el in root.iter():
        if el.tag.endswith("}modified") and el.text:
            return el.text[:10]
    return None


class DgtParque(Source):
    info = SourceInfo(
        id="dgt_parque",
        title="DGT: parque de vehículos por municipio (datos municipales, información general)",
        publisher="Dirección General de Tráfico (Ministerio del Interior)",
        homepage=PAGE.format(year=2025),
        license="Reutilización permitida, también comercial, con las condiciones generales del aviso legal de datos.gob.es (licencia del "
        "conjunto de la DGT en el catálogo, " + LICENSE_URL + "): no desnaturalizar el sentido de la información, citar la fuente, "
        "mencionar la fecha de la última actualización y no sugerir que la DGT participa, patrocina o apoya la reutilización.",
        description="Vehículos domiciliados en cada municipio (parque, no matriculaciones): turismos y total, antigüedad media de los "
        "turismos, vehículos electrificados y distintivo ambiental. Cuenta donde está domiciliado el vehículo, no donde circula: las "
        "flotas de alquiler y de empresa disparan la cifra de algunos pueblos. Los municipios creados hace poco pueden tener aún sus "
        "vehículos en el municipio del que se separaron. Celda vacía = sin dato, nunca 0. Sin matrículas ni titulares.",
        used_for=["Ficha del municipio: turismos domiciliados, por 1.000 habitantes, su antigüedad media y los electrificados (Servicios y cuentas)"],
    )

    def _cached(self):
        return sorted((p for p in self.raw_dir.glob("DatosMunicipalesGeneral_*.xlsx") if RAW_RE.match(p.name)),
                      key=lambda p: int(RAW_RE.match(p.name).group(1)))

    def fetch(self, force: bool = False):
        if self.offline and self._cached():
            return
        for year in range(datetime.date.today().year, FIRST_YEAR - 1, -1):  # the newest file published
            url = URL.format(year=year)
            if fetch.url_exists(url, timeout=60):
                self.download(url, f"DatosMunicipalesGeneral_{year}.xlsx", force=force, expect_binary=True)
                return
        raise RuntimeError(f"dgt_parque: no DatosMunicipalesGeneral_<year>.xlsx from {FIRST_YEAR} on")

    def process(self) -> dict:
        files = self._cached()
        if not files:
            raise FileNotFoundError("no DGT file in data/raw/dgt_parque - run: uv run python -m pipeline fetch dgt_parque")
        path = files[-1]
        year = int(RAW_RE.match(path.name).group(1))
        d = parse_rows(_xlsx_rows(path, f"DatosMunicipalesGeneral_{year}"))
        verify(d)
        towns = d["municipalities"]
        empty = sorted(c for c, t in towns.items() if t["vehicles"] is None)
        n = nation(towns)
        fdate = file_date(path)
        print(f"    {len(towns)} municipalities ({len(empty)} without vehicle figures: {', '.join(empty)}), "
              f"{n['cars_per_1000']} cars per 1,000 people, {year}")
        return {
            "vintage": f"DGT: parque de vehículos por municipio, {year}",
            "_files": [path.name], "year": year, "file_date": fdate, "attribution": attribution(year, fdate),
            "municipalities": towns, "unspecified": d["unspecified"], "nation": n,
            "coverage": {"municipalities": len(towns), "without_vehicles": empty},
        }
