"""Explorer file: counties.json (municipality explorer), one column-oriented row per municipality, in world.json
`counties` order. null stays null.

Everything comes from the INE interim (municipal values, never from hex lenses). districts.json and citizens.json
(sector badges and resident mixes of the removed strategy map) are no longer built (13-12).
"""

from __future__ import annotations

from ..core.store import load_interim, write_web
from .lenses import merge_records

REQUIRES = ["_world", "gisco_lau", "ine", "ine_housing", "ine_migration", "interior_crime", "sepe_paro", "ine_age", "auf", "world.json", "_cities"]
PRODUCES = ["counties.json"]

ATTRIBUTION = [
    {"data": "población, renta, edad, nacionalidad y estudios",
     "source": "INE: Censo anual de población y Atlas de distribución de renta de los hogares",
     "license": "Reutilización con cita de la fuente (INE)."},
    {"data": "límites y superficie municipales",
     "source": "Eurostat GISCO, Unidades Administrativas Locales (LAU) 2024",
     "license": "© EuroGeographics para los límites administrativos. Solo uso no comercial, con este aviso visible; fuera de la licencia MIT."},
]
SEPE_ATTRIBUTION = {"data": "paro registrado",
                    "source": "Servicio Público de Empleo Estatal (SEPE), paro registrado por municipios",
                    "license": "Origen de los datos: Servicio Público de Empleo Estatal. Reutilización con cita de la fuente y de la fecha de actualización."}


# --- counties.json -------------------------------------------------------------------------------------------

COUNTY_FIELDS = [
    ("geoid", "Código INE", "text", "", "neutral", "gisco_lau", "Código INE del municipio (5 cifras: provincia y municipio)."),
    ("name", "Municipio", "text", "", "neutral", "gisco_lau", "Nombre del municipio."),
    ("state", "Comunidad", "text", "", "neutral", "gisco_lau", "Comunidad autónoma (abreviatura)."),
    ("province", "Provincia", "text", "", "neutral", "gisco_lau", "Código de provincia (2 cifras)."),
    ("population", "Población", "int", "personas", "neutral", "ine", "Habitantes según el Censo anual de población 2026 (INE)."),
    ("land_km2", "Superficie", "float", "km²", "neutral", "gisco_lau", "Superficie del municipio según Eurostat GISCO (LAU 2024)."),
    ("density", "Densidad", "int", "hab./km²", "neutral", "ine", "Población dividida por la superficie del municipio."),
    ("growth", "Crecimiento", "pct", "variación de la población", "neutral", "ine", "Variación de la población entre 2021 y 2026 (Censo anual de población, INE)."),
    ("age_mean", "Edad media", "float", "años", "neutral", "ine", "Edad media de los residentes (media, no mediana; INE 2024)."),
    ("elderly", "Mayores de 65", "pct", "% de la población", "neutral", "ine", "Porcentaje de residentes de 65 años o más (INE 2024)."),
    ("foreign", "Nacionalidad extranjera", "pct", "% de la población", "neutral", "ine", "Porcentaje de residentes con nacionalidad extranjera, no con país de nacimiento extranjero (Censo anual de población 2026, tabla 65032, INE)."),
    ("household", "Tamaño del hogar", "float", "personas", "neutral", "ine", "Personas por hogar (INE 2024)."),
    ("income", "Renta por persona", "eur", "€", "good", "ine", "Renta media por persona, media y no mediana (Atlas de distribución de renta de los hogares, INE 2024)."),
    ("poverty", "Bajo el umbral de pobreza", "pct", "% de la población", "bad", "ine", "Porcentaje de población con renta por debajo del 60 % de la mediana (INE 2024)."),
    ("higher_education", "Estudios superiores", "pct", "% de la población de 15 años o más", "good", "ine", "Residentes de 15 años o más con estudios superiores (INE 2024; solo municipios con dato)."),
    ("auf", "Área urbana", "text", "", "neutral", "auf", "Código del área urbana funcional (INE) a la que pertenece, si pertenece a alguna."),
    ("cell", "Hexágono", "int", "", "neutral", "gisco_lau", "Hexágono representativo del municipio en el mapa."),
    ("dwellings_total", "Viviendas", "int", "viviendas", "neutral", "ine_housing", "Viviendas familiares totales (Censo de población y viviendas 2021, INE)."),
    ("non_primary", "Viviendas no principales", "pct", "% de las viviendas", "neutral", "ine_housing", "Viviendas que no son residencia principal (segundas residencias y vacías; Censo 2021, INE)."),
    ("tourist", "Viviendas turísticas", "pct", "% de las viviendas", "neutral", "ine_housing", "Viviendas turísticas de mayo de 2026 (estadística experimental, INE) sobre las viviendas del Censo 2021."),
    ("born_abroad", "Nacidos en el extranjero", "pct", "% de la población", "neutral", "ine_migration", "Residentes nacidos en el extranjero, españoles incluidos (Censo anual de población 2026, tabla 65031, INE)."),
    ("immigration", "Llegadas desde el extranjero", "float", "por 1.000 hab. al año", "neutral", "ine_migration", "Llegadas desde el extranjero, media anual de 2022 a 2024 por 1.000 habitantes (INE); incluye a españoles que vuelven."),
    ("crime_rate", "Infracciones penales", "float", "por 1.000 hab.", "bad", "interior_crime", "Infracciones penales conocidas en 2025 por 1.000 habitantes (Ministerio del Interior; solo municipios de más de 20.000 habitantes; la población flotante sube la tasa en zonas turísticas)."),
    ("unemployment", "Paro registrado", "pct", "% de la población de 15 a 64 años", "bad", "sepe_paro", "Personas en paro registrado en el último mes publicado por el SEPE sobre los residentes de 15 a 64 años (Censo anual de población, INE). Sin dato donde el SEPE oculta la cifra (1 a 4 personas); es paro registrado, no la tasa de la EPA."),
]
COLUMNS = [f[0] for f in COUNTY_FIELDS]


def _r(x, nd=4):
    return None if x is None else round(x, nd)


def county_row(muni: dict, rec: dict | None, state: str, auf_id: str | None, cell: int) -> list:
    """One counties.json row. `rec` = the ine interim record of the municipality (None when absent)."""
    rec = rec or {}
    pop, pop21, area = rec.get("pop"), rec.get("pop_2021"), muni.get("area_km2")
    fo, tot26 = rec.get("foreign_2026"), rec.get("total_2026")
    dw, tourist = rec.get("dw_total"), rec.get("tourist_homes")
    imm, imm_pop, crime = rec.get("imm_sum"), rec.get("imm_pop_sum"), rec.get("crime_total")
    p15, hed = rec.get("pop15"), rec.get("higher_ed")
    paro, p1564 = rec.get("paro"), rec.get("pop_15_64")
    return [
        muni["code"], muni["name"], state, muni["province"], pop,
        _r(area, 1), round(pop / area) if pop is not None and area else None,
        _r(pop / pop21 - 1) if pop is not None and pop21 else None,
        rec.get("age_mean"), rec.get("pct65"), _r(fo / tot26) if fo is not None and tot26 else None, rec.get("hh_size"),
        rec.get("income_pp"), rec.get("below60"), _r(hed / p15) if hed is not None and p15 else None,
        auf_id, cell if cell >= 0 else None,
        dw, _r(rec["dw_non_primary"] / dw) if dw and rec.get("dw_non_primary") is not None else None,
        _r(tourist / dw) if dw and tourist is not None else None,
        _r(rec["born_abroad_2026"] / tot26) if tot26 and rec.get("born_abroad_2026") is not None else None,
        _r(1000 * imm / imm_pop, 2) if imm is not None and imm_pop else None,
        _r(1000 * crime / pop, 1) if crime is not None and pop else None,
        _r(paro / p1564) if paro is not None and p1564 else None,
    ]


def build_counties(codes, muni_by_code, ine_m, ccaa_abbr, auf_of, cells, vintage, crime_year: str = "2025") -> dict:
    rows = [county_row(muni_by_code[c], ine_m.get(c), ccaa_abbr[muni_by_code[c]["ccaa"]], auf_of.get(c), cells[i])
            for i, c in enumerate(codes)]
    return {
        "vintage": vintage, "attribution": ATTRIBUTION + [SEPE_ATTRIBUTION],
        "fields": [{"key": k, "label": lb, "format": fmt, "unit": u, "higher_is": h, "source": s,
                    "description": d.replace("en 2025", f"en {crime_year}") if s == "interior_crime" else d}
                   for k, lb, fmt, u, h, s, d in COUNTY_FIELDS],
        "columns": COLUMNS, "rows": rows,
    }


# --- build ---------------------------------------------------------------------------------------------------

def build() -> None:
    import json
    from ..core.paths import WEB_DATA
    from ..sources._spain import CCAA

    world = json.loads((WEB_DATA / "world.json").read_text())
    cities = load_interim("_cities")["cities"]
    lau = load_interim("gisco_lau")
    ine = load_interim("ine")
    codes = [c["geoid"] for c in world["counties"]]
    paro = load_interim("sepe_paro")
    crime = load_interim("interior_crime")
    crime_year = (crime.get("years") or ["2025"])[-1]
    ine_m = dict(zip(codes, merge_records(codes, ine["municipalities"], load_interim("ine_housing"),
                                          load_interim("ine_migration"), crime,
                                          paro=paro, age=load_interim("ine_age"))))
    muni_by_code = {m["code"]: m for m in lau["municipalities"]}
    abbr = {c["code"]: c["iso"] for c in CCAA}
    auf_of = {m: c["id"] for c in cities for m in c["counties"]}
    counties = build_counties(codes, muni_by_code, ine_m, abbr, auf_of, world["muni_cell"],
                              "INE: Censo anual de población 2026, renta y demografía 2024, Censo 2021 (viviendas); "
                              f"Ministerio del Interior: Balance de Criminalidad {crime_year}; "
                              f"SEPE: paro registrado de {paro['latest_label'].lower()}", crime_year=crime_year)
    write_web("counties.json", counties)
    print(f"    counties: {len(counties['rows'])} rows x {len(COLUMNS)} columns")
