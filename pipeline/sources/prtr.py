"""PRTR-España: the register of industrial and livestock complexes and what each releases (Ministerio para la Transición
Ecológica y el Reto Demográfico), added up by municipality.

Two downloads of the register (prtr-es.miteco.gob.es, Informes > Descargas), each a zip with one XML:
  - PRTR_Espana_MITECO_Complejos.zip: every registered complex (9,430 on 21-12-2026), whether it reported last year or
    not, with its municipality and province as text (no INE code, no coordinates), its activity code of the register
    (CodPRTRDEI, "7.a.ii": the first number is the sector) and the names of the complex and of its owner.
  - PRTR_Espana_MITECO_emisiones<year>.zip: one row per complex, pollutant and receiving medium of that year (air, water
    in its many kinds, soil), in kg. The newest year published is looked for from last year back (2024 on 21-12-2026;
    2025 answered 404). The files of the years before it, back to 2019, are kept too, only for the totals per province of
    two pollutants (HISTORY below).
What this source keeps and what it never keeps:
  - Many complexes are farms whose owner is a natural person, and the file names them (complex and parent company). This
    source reads only the code, the municipality, the province and the activity code of each complex, and the code,
    year, pollutant, medium and quantity of each release: no name, address, postcode or activity text is ever read into
    memory, and the interim holds only totals per municipality (tests/test_prtr.py checks it).
  - A municipality with one or two complexes still shows what one installation releases, so every release carries "n",
    the number of complexes behind the figure, and the province totals count every complex of the province: the
    builder (pipeline/build/emisiones.py) publishes only figures from 3 or more complexes.
  - The municipality is joined to its INE code by name and province against gisco_lau (pipeline/sources/ispa.py,
    match_names, then ALIASES); the names the join cannot resolve stay out of the municipal totals and are listed in "unmatched" (place
    names only). A complex with no municipality in the register counts in its province (when it has one) and in the national total.
  - The register publishes releases above the reporting thresholds of Real Decreto 508/2007: a complex below every
    threshold of a pollutant does not report it. An absent pollutant means "not reported", never 0.
Quantities are kg a year, rounded to 3 decimals (the file carries 14).
"""

from __future__ import annotations

import datetime
import io
import re
import xml.etree.ElementTree as ET
import zipfile

from ..core import fetch
from ..core.source import Source, SourceInfo
from ..core.store import load_interim
from .ispa import match_names, name_keys, province_code

BASE = "https://prtr-es.miteco.gob.es/informes/descargas/"
COMPLEXES_URL = BASE + "PRTR_Espana_MITECO_Complejos.zip"
EMISSIONS_URL = BASE + "PRTR_Espana_MITECO_emisiones{year}.zip"
PAGE = "https://prtr-es.miteco.gob.es/informes/descargas.aspx"
LICENSE_URL = "https://prtr-es.miteco.gob.es/pie/Aviso-Legal-637102007.html"
COMPLEXES_RAW = "Complejos.zip"
FIRST_YEAR = 2020  # the oldest year looked for: older ones are there, but a new year never goes back
# Year by year, per province: only the two pollutants whose change is a change in what the complexes release. Methane and ammonia
# stay out: they come from farms, and farms changed the way they work them out between 2021 and 2024, not all regions at once
# (measured on 22-12-2026: same pig farms of Aragón, x0.55 ammonia and x2.7 methane for those that left the fixed factors, x1.00 for the rest).
HISTORY_FROM = 2019
HISTORY = ("Dióxido de carbono (CO2)", "Óxidos de nitrógeno (NOx/NO2)")
MIN_REPORTING_PAST = 5_000  # 5,673 complexes in 2019, the lowest
# Fields read from each record; nothing else of the record is kept.
COMPLEX_FIELDS = ("CodigoPRTR", "Municipio", "Provincia", "CodPRTRDEI")
EMISSION_FIELDS = ("CodigoPRTR", "AnyoReferencia", "Contaminante", "CantidadTotalkgporaño", "MedioReceptor")
# Province texts of the register that the INE names do not resolve, as normalised key -> INE code.
PROVINCE_ALIASES = {"vizcaya": "48", "guipuzcoa": "20"}
# Municipality names of the register the name join cannot resolve, as (province code of the register, name) -> INE code,
# each checked by hand against gisco_lau on 21-12-2026. Two carry the wrong province in the register (Castellbisbal and
# Bellprat are in Barcelona); the rest are old or Spanish forms of the official name.
ALIASES = {
    ("07", "Santa Eulalia del Río"): "07054",  # Santa Eulària des Riu
    ("08", "Santa Maria de Corcó"): "08254",  # L'Esquirol
    ("12", "Benlloch"): "12029",  # Benlloc
    ("17", "Castell-Platja d'Aro"): "17048",  # Castell d'Aro, Platja d'Aro i s'Agaró
    ("18", "Otura"): "18149",  # Villa de Otura
    ("25", "Castellbisbal"): "08054",
    ("31", "Egüés"): "31086",  # Valle de Egüés / Eguesibar
    ("41", "Lantejuela, La"): "41052",  # Lantejuela
    ("43", "Bellprat"): "08021",
    ("46", "Algimia de Alfara"): "46030",  # Algímia d'Alfara
    ("46", "Benisanó"): "46067",  # Benissanó
    ("46", "Puig"): "46204",  # el Puig de Santa Maria
}
SECTORS = {str(n) for n in range(1, 10)}  # sectors 1-9 of the register (Annex I of Regulation 166/2006)
# Activity codes of sector 7 (intensive farming) -> kind; sows are pigs. Capacity from which a farm is in the register (Royal Decree 508/2007,
# annex I): 40,000 places for poultry, 2,000 for production pigs over 30 kg, 750 for sows; 1,000 t a year for aquaculture.
FARMS = {"7.a.i": "birds", "7.a.ii": "pigs", "7.a.iii": "pigs", "7.b": "fish"}
MEDIA = {"aire": "air", "suelo": "soil"}  # any other receiving medium is a kind of water (river basins, sea, sewers)
# Where a release to water goes. Only sea and river basins are direct; what a complex sends to a treatment plant or to the sewers (None) comes out again, or not, in the
# figures of that plant, so adding it would count the same water twice. A text that is not here is an error: the register has a new kind.
WATER_TO = {"Litoral": "sea", "Cuenca intercomunitaria de titularidad estatal": "river", "Cuenca intracomunitaria de titularidad estatal": "river",
            "Cuenca intracomunitaria de titularidad autonómica": "river", "cuenca intercomunitaria gestionada por comunidad autonoma": "river",
            "EDAR de titularidad pública (municipal o autonómica)": None, "Depuradora privada externa al complejo industrial": None,
            "Red de alcantarillado sin depuración (municipales o autonómicos)": None}
WATER_POLLUTANTS = ("Nitrógeno total", "Fósforo total")
MIN_COMPLEXES = 8000  # 9,430 on 21-12-2026
MIN_REPORTING = 5000  # 6,643 reported in 2024
MIN_MATCHED_SHARE = 0.97  # of the complexes with a municipality


def province(text: str) -> str | None:
    """INE province code from the register's province text ("Coruña (A)", "Balears (Illes)", "Vizcaya"), or None."""
    text = (text or "").strip()
    m = re.match(r"^(.*?)\s*\((.+)\)$", text)
    if m:
        text = f"{m.group(2)} {m.group(1)}"
    return PROVINCE_ALIASES.get(name_keys(text)[0]) or province_code(text)


def sector(code: str) -> str | None:
    """Sector 1-9 from the activity code of the register ("7.a.ii" -> "7"); None for an empty or template code."""
    head = (code or "").strip().split(".")[0]
    return head if head in SECTORS else None


def farm(code: str) -> str | None:
    """Kind of a sector 7 complex: "pigs", "birds", "fish", or "other" for a code this file does not know; None outside the sector."""
    code = (code or "").strip().rstrip(".")
    return FARMS.get(code, "other") if sector(code) == "7" else None


def medium(text: str) -> str:
    return MEDIA.get(name_keys(text)[0], "water")


def _records(xml_bytes, tag: str, fields: tuple[str, ...]):
    """The `fields` of each <tag> element, as a dict of stripped text; every other child is skipped unread."""
    for _, el in ET.iterparse(xml_bytes, events=("end",)):
        if el.tag == tag:
            yield {f: (el.findtext(f) or "").strip() for f in fields}
            el.clear()


def _xml(zip_bytes: bytes):
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".xml") and not n.startswith("[")]
        if len(names) != 1:
            raise ValueError(f"prtr: expected one XML in the zip, found {names}")
        return io.BytesIO(z.read(names[0]))


def parse_complexes(xml_bytes) -> dict:
    """code -> {"municipality", "province_code", "sector", "farm", "discharge"}: discharge is who releases to water, "edar" (5.f, urban waste water
    treatment plants of 100,000 population equivalents or more), "fish" (7.b, aquaculture of 1,000 t a year or more) or "rest"."""
    out = {}
    for r in _records(xml_bytes, "Complejo", COMPLEX_FIELDS):
        if not r["CodigoPRTR"]:
            continue
        out[r["CodigoPRTR"]] = {"municipality": r["Municipio"], "province_code": province(r["Provincia"]),
                                "sector": sector(r["CodPRTRDEI"]), "farm": farm(r["CodPRTRDEI"]),
                                "discharge": "edar" if r["CodPRTRDEI"].startswith("5.f") else "fish" if farm(r["CodPRTRDEI"]) == "fish" else "rest"}
    return out


def parse_emissions(xml_bytes, year: int) -> dict:
    """code -> {medium -> {pollutant -> kg}} for `year`; a quantity that is not a number, or is negative, is an error."""
    out: dict = {}
    for r in _records(xml_bytes, "Emision", EMISSION_FIELDS):
        if r["AnyoReferencia"] != str(year):
            raise ValueError(f"prtr: a {r['AnyoReferencia']!r} row in the file of {year}")
        try:
            kg = float(r["CantidadTotalkgporaño"])
        except ValueError:
            raise ValueError(f"prtr: quantity {r['CantidadTotalkgporaño']!r} of complex {r['CodigoPRTR']}") from None
        if kg < 0 or not r["Contaminante"]:
            raise ValueError(f"prtr: bad row of complex {r['CodigoPRTR']}: {r['Contaminante']!r} {kg}")
        bucket = out.setdefault(r["CodigoPRTR"], {}).setdefault(medium(r["MedioReceptor"]), {})
        bucket[r["Contaminante"]] = bucket.get(r["Contaminante"], 0.0) + kg
    return out


def direct_water(xml_bytes, complexes: dict) -> dict:
    """Spain: pollutant of WATER_POLLUTANTS -> {"complexes", "edar"|"fish"|"rest": {"sea"|"river": {"kg", "n"}}}, direct releases only (WATER_TO)."""
    to = {name_keys(k)[0]: v for k, v in WATER_TO.items()}
    kg: dict = {}
    for r in _records(xml_bytes, "Emision", EMISSION_FIELDS):
        if r["Contaminante"] not in WATER_POLLUTANTS or medium(r["MedioReceptor"]) != "water":
            continue
        key = name_keys(r["MedioReceptor"])[0]
        if key not in to:
            raise ValueError(f"prtr: unknown receiving water {r['MedioReceptor']!r} (add it to WATER_TO)")
        if to[key] and float(r["CantidadTotalkgporaño"]) > 0:
            cell = kg.setdefault(r["Contaminante"], {}).setdefault((complexes[r["CodigoPRTR"]]["discharge"], to[key]), {})
            cell[r["CodigoPRTR"]] = cell.get(r["CodigoPRTR"], 0.0) + float(r["CantidadTotalkgporaño"])
    out = {}
    for p, cells in sorted(kg.items()):
        out[p] = {"complexes": len({c for cell in cells.values() for c in cell})}
        for (who, where), cell in sorted(cells.items()):
            out[p].setdefault(who, {})[where] = {"kg": round(sum(cell.values()), 3), "n": len(cell)}
    return out


def _add(into: dict, releases: dict) -> None:
    """Add one complex's releases to a running total; each pollutant keeps [kg, complexes that reported it]."""
    for med, pols in releases.items():
        tgt = into.setdefault(med, {})
        for p, kg in pols.items():
            cell = tgt.setdefault(p, [0.0, 0])
            cell[0] += kg
            cell[1] += kg > 0  # a complex that reported 0 kg adds nothing: it does not count towards the 3


def _rounded(releases: dict) -> dict:
    return {m: {p: {"kg": round(c[0], 3), "n": c[1]} for p, c in sorted(pols.items())}
            for m, pols in sorted(releases.items())}


def _new_area() -> dict:
    return {"complexes": 0, "reporting": 0, "sectors": {}, "releases": {}}


def _count(area: dict, c: dict, rel: dict | None) -> None:
    area["complexes"] += 1
    if c["sector"]:
        area["sectors"][c["sector"]] = area["sectors"].get(c["sector"], 0) + 1
    if rel:
        area["reporting"] += 1
        _add(area["releases"], rel)


def past_year(complexes: dict, emissions: dict) -> dict:
    """province -> {pollutant of HISTORY -> {"kg", "n"}} of one earlier year, to air, over the complexes of today's register. The one or two
    a year that are no longer in it have no province and stay out (22-12-2026: 6 in five years, under 0.01 % of the CO2 and of the NOx)."""
    out: dict = {}
    for cid, rel in emissions.items():
        prov = (complexes.get(cid) or {}).get("province_code")
        air = {p: kg for p, kg in rel.get("air", {}).items() if p in HISTORY}
        if prov and air:
            _add(out.setdefault(prov, {}), {"air": air})
    return {p: _rounded(rel)["air"] for p, rel in sorted(out.items())}


def _close(area: dict) -> dict:
    area["sectors"] = dict(sorted(area["sectors"].items()))
    area["releases"] = _rounded(area["releases"])
    return area


def aggregate(complexes: dict, emissions: dict, municipalities: list[dict]) -> dict:
    """Totals per INE municipality, per province and for Spain, the join coverage and the unmatched place names.
    Every release carries "n", the number of complexes that reported it, so a builder can leave out a figure that comes
    from one or two complexes. A province counts every complex with a province, joined to a municipality or not."""
    unknown = sorted(set(emissions) - set(complexes))
    if unknown:
        raise ValueError(f"prtr: {len(unknown)} complexes report releases but are not in the register: {unknown[:5]}")
    pairs = sorted({(c["municipality"], c["province_code"]) for c in complexes.values() if c["municipality"]},
                   key=lambda p: (p[1] or "", p[0]))
    rows = [{"name": n, "province_code": p} for n, p in pairs]
    match_names(rows, municipalities)
    code_of = {(r["name"], r["province_code"]): r["code"] or ALIASES.get((r["province_code"], r["name"])) for r in rows}
    towns: dict = {}
    provinces: dict = {}
    nation = {"complexes": 0, "reporting": 0, "farms": {}, "releases": {}}
    unmatched_complexes = 0
    for cid in sorted(complexes):
        c = complexes[cid]
        rel = emissions.get(cid)
        nation["complexes"] += 1
        if c["farm"]:
            nation["farms"][c["farm"]] = nation["farms"].get(c["farm"], 0) + 1
        if rel:
            nation["reporting"] += 1
            _add(nation["releases"], rel)
        if c["province_code"]:
            _count(provinces.setdefault(c["province_code"], _new_area()), c, rel)
        ine = code_of.get((c["municipality"], c["province_code"])) if c["municipality"] else None
        if ine is None:
            unmatched_complexes += 1
            continue
        _count(towns.setdefault(ine, _new_area()), c, rel)
    for area in (*towns.values(), *provinces.values()):
        _close(area)
    nation["farms"] = dict(sorted(nation["farms"].items()))
    nation["releases"] = _rounded(nation["releases"])
    with_place = sum(1 for c in complexes.values() if c["municipality"])
    return {
        "municipalities": dict(sorted(towns.items())), "provinces": dict(sorted(provinces.items())), "nation": nation,
        "coverage": {"complexes": len(complexes), "with_municipality": with_place,
                     "matched": with_place - sum(1 for c in complexes.values() if c["municipality"]
                                                 and code_of.get((c["municipality"], c["province_code"])) is None),
                     "unmatched_complexes": unmatched_complexes},
        "unmatched": [{"municipality": n, "province_code": p} for n, p in pairs if code_of[(n, p)] is None],
    }


def verify(doc: dict) -> None:
    cov, nation = doc["coverage"], doc["nation"]
    if cov["complexes"] < MIN_COMPLEXES:
        raise ValueError(f"prtr: only {cov['complexes']} complexes in the register (expected about 9,400)")
    if nation["reporting"] < MIN_REPORTING:
        raise ValueError(f"prtr: only {nation['reporting']} complexes reported (expected about 6,600)")
    if cov["matched"] < MIN_MATCHED_SHARE * cov["with_municipality"]:
        raise ValueError(f"prtr: only {cov['matched']} of {cov['with_municipality']} complexes joined to a municipality")
    if "Dióxido de carbono (CO2)" not in nation["releases"].get("air", {}):
        raise ValueError("prtr: no CO2 to air in the national total (a renamed pollutant?)")


class Prtr(Source):
    info = SourceInfo(
        id="prtr",
        title="PRTR-España: Registro Estatal de Emisiones y Fuentes Contaminantes (complejos y emisiones)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico",
        homepage=PAGE,
        license="Reutilización en parte o en su integridad citando su origen, según el aviso legal de PRTR-España ("
        + LICENSE_URL + ", leído el 21-12-2026: lo protegido por propiedad intelectual es el diseño del portal, su código "
        "y sus logos, no la información).",
        description="Complejos industriales y ganaderos del registro y lo que cada uno emite al aire, al agua y al suelo "
        "en un año, por encima de los umbrales de notificación, sumados por municipio y provincia. Sin nombres de complejos ni de "
        "titulares (muchas granjas son de personas físicas). Contaminante ausente = no notificado, nunca 0.",
        used_for=["Ficha del municipio (Servicios y cuentas): complejos del registro y CO2 emitido al aire, con el total de la "
                  "provincia (emisiones.json); un municipio con 1 o 2 complejos no da cifras propias",
                  "Página Emisiones por provincia: CO2, metano, amoniaco y óxidos de nitrógeno emitidos al aire, y número de granjas, por provincia, evolución del CO2 y los óxidos de nitrógeno desde 2019, y nitrógeno y fósforo vertidos al agua en España (provincias.json)"],
    )

    def _emission_files(self):
        return sorted((p for p in self.raw_dir.glob("emisiones*.zip") if re.fullmatch(r"emisiones\d{4}\.zip", p.name)),
                      key=lambda p: p.name)

    def fetch(self, force: bool = False):
        self.download(COMPLEXES_URL, COMPLEXES_RAW, force=force, expect_binary=True)
        if self.offline and self._emission_files():
            return
        for year in range(datetime.date.today().year - 1, FIRST_YEAR - 1, -1):  # the newest year published
            url = EMISSIONS_URL.format(year=year)
            if fetch.url_exists(url, timeout=60):
                for y in range(year, HISTORY_FROM - 1, -1):
                    self.download(EMISSIONS_URL.format(year=y), f"emisiones{y}.zip", force=force, expect_binary=True)
                return
        raise RuntimeError(f"prtr: no emissions file from {FIRST_YEAR} on")

    def process(self) -> dict:
        cpath = self.raw_dir / COMPLEXES_RAW
        files = self._emission_files()
        if not cpath.exists() or not files:
            raise FileNotFoundError("no PRTR files in data/raw/prtr - run: uv run python -m pipeline fetch prtr")
        epath = files[-1]
        year = int(epath.stem.removeprefix("emisiones"))
        past = {y: self.raw_dir / f"emisiones{y}.zip" for y in range(HISTORY_FROM, year)}
        missing = [p.name for p in past.values() if not p.exists()]
        if missing:
            raise FileNotFoundError(f"prtr: {', '.join(missing)} not in data/raw/prtr - run: uv run python -m pipeline fetch prtr")
        complexes = parse_complexes(_xml(cpath.read_bytes()))
        emissions = parse_emissions(_xml(epath.read_bytes()), year)
        doc = aggregate(complexes, emissions, load_interim("gisco_lau")["municipalities"])
        verify(doc)
        water = direct_water(_xml(epath.read_bytes()), complexes)
        history = {}
        for y, p in past.items():
            em = parse_emissions(_xml(p.read_bytes()), y)
            history[str(y)] = past_year(complexes, em)
            if len(em) < MIN_REPORTING_PAST or not all(any(k in v for v in history[str(y)].values()) for k in HISTORY):
                raise ValueError(f"prtr: the file of {y} has {len(em)} complexes, or none with {' or '.join(HISTORY)}")
        cov = doc["coverage"]
        print(f"    {cov['complexes']} complexes, {doc['nation']['reporting']} reported in {year}; "
              f"{len(doc['municipalities'])} municipalities; {cov['unmatched_complexes']} complexes without a municipality "
              f"({len(doc['unmatched'])} names not joined)")
        got = (fetch.read_manifest(self.info.id).get(COMPLEXES_RAW) or {}).get("retrieved") or ""
        return {"vintage": f"PRTR-España, emisiones de {year}", "_files": [COMPLEXES_RAW, *(p.name for p in past.values()), epath.name], "year": year,
                "complexes_date": got[:10] or None, **doc, "history": history, "water_direct": water}
