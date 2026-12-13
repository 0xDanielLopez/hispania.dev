"""Hex lens helpers: per-hex values from INE municipal data (and land cover), used by the city hex grids (city.py) and
merge_records (explorer.py, counties.json). lenses.json (the national lenses of the removed strategy map) and the
town-hall procurement lenses (PLACSP) are no longer built (13-12).


Every municipality is spread over the hexes by AREA (world.py `muni_weights`: the share of its 1 km lattice points that
fall in each Spanish land hex), so each municipality's people are counted exactly once. For a hex h:

    hex_pop(h) = sum over municipalities m of f[m][h] * P[m]

Density = hex_pop / land km2 of the hex. Every other INE lens is a weighted mean (or a ratio of weighted sums) of the
municipal values in the hex, weighted by the people (or households, or population 15+) the municipality puts there.
A hex shows a value only when the municipalities that have it hold at least COVERAGE_MIN of the hex population.
Gini is not mapped: a mean of Ginis is not a Gini.
"""

from __future__ import annotations

import math

COVERAGE_MIN = 0.9

GROUPS = [
    {"id": "people", "name": "Población"},
    {"id": "housing", "name": "Vivienda"},
    {"id": "prosperity", "name": "Prosperidad"},
    {"id": "knowledge", "name": "Conocimiento"},
    {"id": "safety", "name": "Seguridad"},
    {"id": "land", "name": "Territorio"},
]

DOMAIN_NOTE = " Los colores cubren del percentil 2 al 98 de los hexágonos; los valores fuera de ese rango se dibujan con los colores de los extremos."

# INE lens id -> (terms(rec) -> (numerator, denominator) or None, metadata). The hex value is sum(f*num) / sum(f*den)
# over the municipalities of the hex where terms() is not None (growth: minus 1). Population P is always rec["pop"].


def _pw(field):
    return lambda r: None if r.get("pop") is None or r.get(field) is None else (r["pop"] * r[field], r["pop"])


def _terms_growth(r):
    return None if r.get("pop") is None or not r.get("pop_2021") else (r["pop"], r["pop_2021"])


def _ratio(num_key, den_key, scale=1.0, den_min=0):
    """Terms for sum(f*num) / sum(f*den) of two municipal fields; None when either is missing or den <= den_min."""
    def terms(r):
        n, d = r.get(num_key), r.get(den_key)
        return None if r.get("pop") is None or n is None or d is None or d <= den_min else (n * scale, d)
    return terms


# Censo anual (65032): foreign / total, both from the same table and year.
_terms_foreign = _ratio("foreign_2026", "total_2026")
_terms_foreign_change = _ratio("foreign_2026", "foreign_2021")
_terms_born_abroad = _ratio("born_abroad_2026", "total_2026")
_terms_non_primary = _ratio("dw_non_primary", "dw_total")
_terms_tourist_homes = _ratio("tourist_homes", "dw_total")
_terms_tourist_beds = _ratio("tourist_beds", "pop", 100.0)
_terms_immigration = _ratio("imm_sum", "imm_pop_sum", 1000.0)  # sum / sum = mean / mean over the same 3 years
_terms_crime = _ratio("crime_total", "pop", 1000.0)
_terms_burglary = _ratio("burglary_dwellings", "pop", 1000.0)
_terms_hospital_beds = _ratio("hosp_beds", "pop", 1000.0)  # beds of the municipality's hospitals per 1,000 residents: 0 beds is a real 0
_terms_unemployment = _ratio("paro", "pop_15_64")  # registered unemployed / residents aged 15-64: 0 is a real 0, "<5" is None


def _terms_household(r):
    hh = r.get("hh_size")
    return None if r.get("pop") is None or not hh or hh <= 0 else (r["pop"], r["pop"] / hh)  # households, not people


def _terms_higher_ed(r):
    return None if r.get("higher_ed") is None or not r.get("pop15") or r.get("pop") is None else (r["higher_ed"], r["pop15"])


INE_LENSES = {
    "growth": (_terms_growth, {
        "group": "people", "name": "Crecimiento de la población 2021-2026", "icon": "l-people", "emoji": "📈",
        "unit": "variación de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"], "digits": 4,
        "description": "Variación de la población entre el 1 de enero de 2021 y el 1 de enero de 2026 (Censo anual de población, INE), con los municipios que tienen ambos datos.",
    }),
    "age": (_pw("age_mean"), {
        "group": "people", "name": "Edad media", "icon": "l-age", "emoji": "🎂",
        "unit": "años", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"], "digits": 1,
        "description": "Edad media de la población (Atlas de distribución de renta de los hogares, INE), ponderada por habitantes.",
    }),
    "elderly": (_pw("pct65"), {
        "group": "people", "name": "Mayores de 65 años", "icon": "l-age", "emoji": "👴",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"], "digits": 4,
        "description": "Porcentaje de población de 65 y más años (Atlas de distribución de renta de los hogares, INE).",
    }),
    "foreign": (_terms_foreign, {
        "group": "people", "name": "Nacionalidad extranjera", "icon": "l-foreign-born", "emoji": "🌍",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "description": "Porcentaje de población sin nacionalidad española a 1 de enero de 2026 (Censo anual de población, tabla 65032, INE).",
    }),
    "household": (_terms_household, {
        "group": "people", "name": "Tamaño medio del hogar", "icon": "l-home", "emoji": "🏠",
        "unit": "personas", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#1c1a05", "#45410f", "#76701d", "#a8a033", "#d4ce62", "#f8f6c4"], "digits": 2,
        "description": "Personas por hogar (Atlas de distribución de renta de los hogares, INE). El promedio se pondera por hogares, no por personas.",
    }),
    "income": (_pw("income_pp"), {
        "group": "prosperity", "name": "Renta neta media por persona", "icon": "l-income-eur", "emoji": "💶",
        "unit": "€", "format": "eur", "scale": "linear", "higher_is": "good", "source": "ine",
        "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"], "digits": 0,
        "note": "Atlas de renta del INE: renta de los hogares por persona, sin establecimientos colectivos.",
        "description": "Renta neta media por persona (Atlas de distribución de renta de los hogares, INE), ponderada por habitantes.",
    }),
    "poverty": (_pw("below60"), {
        "group": "prosperity", "name": "Población bajo el 60 % de la mediana", "icon": "l-poverty", "emoji": "🥣",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "bad", "source": "ine",
        "ramp": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"], "digits": 4,
        "description": "Porcentaje de población con ingresos por unidad de consumo por debajo del 60 % de la mediana nacional (Atlas de distribución de renta de los hogares, INE).",
        "note": "Sin dato en muchos municipios pequeños: el INE lo oculta por secreto estadístico.",
    }),
    "higher_education": (_terms_higher_ed, {
        "group": "knowledge", "name": "Estudios superiores (15 años o más)", "icon": "l-degrees", "emoji": "🎓",
        "unit": "% de la población de 15 años o más", "format": "pct", "scale": "linear", "higher_is": "good", "source": "ine",
        "ramp": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"], "digits": 4,
        "note": "El INE solo publica el nivel de estudios de municipios de 500 habitantes o más.",
        "description": "Población de 15 años o más con educación superior sobre el total de esa edad (Censo 2021-2024, INE).",
    }),
}

NEW_LENSES = {
    "non_primary_homes": (_terms_non_primary, {
        "group": "housing", "name": "Viviendas no principales", "icon": "l-home", "emoji": "🏖️",
        "unit": "% de las viviendas", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#1c1a05", "#5a4a12", "#9a7a22", "#d1a64a", "#eccf8f", "#fff6d8"], "digits": 4,
        "note": "Mezcla segundas residencias y viviendas vacías: el censo no las separa.",
        "description": "Viviendas que no son residencia principal sobre el total de viviendas familiares (Censo de población y viviendas 2021, tabla 59525, INE).",
    }),
    "tourist_homes": (_terms_tourist_homes, {
        "group": "housing", "name": "Viviendas turísticas", "icon": "l-home", "emoji": "🧳",
        "unit": "% de las viviendas", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#0a1f2e", "#12476b", "#2b79a6", "#5fb0c9", "#a9dbd4", "#f0fbe6"], "digits": 4,
        "note": "Estadística experimental del INE. Viviendas turísticas de mayo de 2026 sobre viviendas totales del Censo 2021: cociente de dos fechas distintas.",
        "description": "Viviendas turísticas (mayo de 2026, tabla 39363, estadística experimental del INE) sobre el total de viviendas del Censo 2021 (tabla 59525).",
    }),
    "tourist_beds": (_terms_tourist_beds, {
        "group": "housing", "name": "Plazas turísticas", "icon": "l-home", "emoji": "🛏️",
        "unit": "plazas por 100 hab.", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#1a0b2a", "#4d1f6e", "#8a3a8f", "#c9689a", "#f0a18c", "#fff0c2"], "digits": 2,
        "note": "Estadística experimental del INE. Mide la presión sobre los residentes; no dice cuántas plazas se ocupan.",
        "description": "Plazas en viviendas turísticas (mayo de 2026, tabla 39363, estadística experimental del INE) por cada 100 habitantes (Censo anual de población, 1 de enero de 2026).",
    }),
    "immigration": (_terms_immigration, {
        "group": "people", "name": "Llegadas desde el extranjero", "icon": "l-foreign-born", "emoji": "🛬",
        "unit": "por 1.000 hab. al año", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#2f2a5a", "#3f5fa0", "#3fa0a9", "#7fd6a6", "#e9fadd"], "digits": 2,
        "note": "Incluye a españoles que vuelven del extranjero. Es una llegada, no una persona distinta, y no resta las salidas.",
        "description": "Llegadas desde el extranjero (Estadística de Migraciones y Cambios de Residencia, tabla 69696, INE) por cada 1.000 habitantes: media anual de 2022 a 2024 sobre la población media de esos años (Censo anual de población, INE).",
    }),
    "foreign_change": (_terms_foreign_change, {
        "group": "people", "name": "Variación de extranjeros 2021-2026", "icon": "l-foreign-born", "emoji": "📊",
        "unit": "variación de la población extranjera", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "note": "En municipios con pocos extranjeros una variación pequeña en personas da un porcentaje grande.",
        "description": "Variación de la población con nacionalidad extranjera entre el 1 de enero de 2021 y el 1 de enero de 2026 (Censo anual de población, tabla 65032, INE).",
    }),
    "born_abroad": (_terms_born_abroad, {
        "group": "people", "name": "Nacidos en el extranjero", "icon": "l-foreign-born", "emoji": "🌐",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "note": "Incluye a españoles nacidos fuera de España.",
        "description": "Población nacida en el extranjero a 1 de enero de 2026 (Censo anual de población, tabla 65031, INE).",
    }),
    "crime": (_terms_crime, {
        "group": "safety", "name": "Infracciones penales", "icon": "l-people", "emoji": "🚨",
        "unit": "por 1.000 hab.", "format": "float", "scale": "linear", "higher_is": "bad", "source": "interior_crime",
        "ramp": ["#10060f", "#4a1342", "#8a2358", "#c7414a", "#ee8a4f", "#fcdc8a"], "digits": 1,
        "note": "Solo municipios de más de 20.000 habitantes; en zonas turísticas la población flotante sube la tasa. Son hechos conocidos, no condenas.",
        "description": "Infracciones penales conocidas en 2025 (Balance de Criminalidad, Ministerio del Interior) por cada 1.000 habitantes de los municipios con dato (Censo anual de población, 1 de enero de 2026).",
    }),
    "burglary": (_terms_burglary, {
        "group": "safety", "name": "Robos con fuerza en domicilios", "icon": "l-home", "emoji": "🚪",
        "unit": "por 1.000 hab.", "format": "float", "scale": "linear", "higher_is": "bad", "source": "interior_crime",
        "ramp": ["#10060f", "#4a1342", "#8a2358", "#c7414a", "#ee8a4f", "#fcdc8a"], "digits": 2,
        "note": "Solo municipios de más de 20.000 habitantes; en zonas turísticas la población flotante sube la tasa. Son hechos conocidos, no condenas.",
        "description": "Robos con fuerza en domicilios (tipología 7.1 del Balance de Criminalidad 2025, Ministerio del Interior) por cada 1.000 habitantes de los municipios con dato (Censo anual de población, 1 de enero de 2026).",
    }),
    "unemployment": (_terms_unemployment, {
        "group": "prosperity", "name": "Paro registrado", "icon": "l-income", "emoji": "💼",
        "unit": "% de la población de 15 a 64 años", "format": "pct", "scale": "linear", "higher_is": "bad", "source": "sepe_paro",
        "ramp": ["#0d1b2a", "#2b3a67", "#6b4c9a", "#c1517a", "#f08a5d", "#ffd98e"], "digits": 4,
        "note": "Paro registrado en las oficinas de empleo, no la tasa de paro de la EPA: solo cuenta a quien está apuntado como demandante. "
        "Sin dato donde el SEPE oculta la cifra (1 a 4 personas): ahí no hay un 0.",
        "description": "Personas en paro registrado en {month} (SEPE) sobre los residentes de 15 a 64 años a 1 de enero de {pop_year} (Censo anual de población, tabla 68535, INE). "
        "El INE no publica edades año a año por municipio desde 2022, así que el denominador empieza a los 15. Origen de los datos: Servicio Público de Empleo Estatal.",
    }),
}
# Hospitals (Catálogo Nacional de Hospitales, Sanidad). Group "people" (there is no "life" group). The catalogue has no
# coordinates: beds are those of the hospitals of each municipality, spread over its hexes by area like any municipal sum, and
# the distance is the straight line between municipality centroids (`_hospitales` interim, see hospitales.py).
HOSPITAL_LENSES = {
    "hospital_beds": (_terms_hospital_beds, {
        "group": "people", "name": "Camas de hospital por 1.000 habitantes", "icon": "l-uninsured", "emoji": "🏥",
        "unit": "camas por 1.000 hab.", "format": "float", "scale": "linear", "higher_is": "good", "source": "sanidad_cnh",
        "ramp": ["#2a0a14", "#6b1a3a", "#a8325a", "#d9607a", "#f2a08f", "#fde3c6"], "digits": 2,
        "note": "Un municipio sin hospital cuenta 0 camas aunque tenga uno al lado: los hospitales atienden a toda su comarca. "
        "Incluye hospitales privados y de larga estancia.",
        "description": "Camas de los hospitales de los municipios del hexágono ({catalogue}, hospitales en funcionamiento a {as_of}, Ministerio de Sanidad) por cada 1.000 habitantes (Censo anual de población, 1 de enero de 2026, INE). "
        "Todos los hospitales con camas, públicos y privados, también los de larga estancia y salud mental. El catálogo no trae coordenadas de hospitales: cada uno cuenta en el centro de su municipio.",
    }),
    "hospital_distance": (_pw("hosp_dist"), {
        "group": "people", "name": "Distancia al hospital más cercano", "icon": "l-commute", "emoji": "🚑",
        "unit": "km en línea recta", "format": "float", "scale": "linear", "higher_is": "bad", "source": "sanidad_cnh",
        "ramp": ["#fdf3d0", "#f6c971", "#e8894a", "#c4476a", "#7a2670", "#2a0f45"], "digits": 1,
        "note": "Línea recta entre centros de municipio: no cuenta el mar, las carreteras ni el tiempo de viaje. Una isla sin hospital se mide hasta el más cercano, aunque esté en otra isla. Solo cuentan los hospitales generales: no los de salud mental, larga estancia u otros especializados.",
        "description": "Distancia media, ponderada por habitantes, desde el centro de cada municipio del hexágono hasta el centro del municipio del hospital general con camas más cercano ({catalogue}, hospitales en funcionamiento a {as_of}, Ministerio de Sanidad); 0 si el municipio tiene uno. "
        "El catálogo no trae coordenadas de hospitales: se usa el centro del municipio. Cuentan los hospitales generales con camas, públicos y privados; los de salud mental, larga estancia y otros centros especializados no.",
    }),
}
INE_SOURCES = {"ine", "ine_housing", "ine_migration", "sepe_paro", "sanidad_cnh"}  # municipal data spread over the hexes by area

LAND_LENSES = {
    "forest": ("forest", {
        "name": "Arbolado", "icon": "l-forest", "emoji": "🌲",
        "ramp": ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"],
        "description": "Porcentaje de la tierra del hexágono cubierto de arbolado (clase 10 de ESA WorldCover).",
        "note": "Los olivares y otros cultivos leñosos pueden salir como arbolado.",
    }),
    "farmland": ("crop", {
        "name": "Cultivos", "icon": "l-farmland", "emoji": "🚜",
        "ramp": ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"],
        "description": "Porcentaje de la tierra del hexágono dedicado a cultivos (clase 40 de ESA WorldCover).",
        "note": "Los olivares pueden salir como arbolado y los invernaderos como construido, no como cultivo.",
    }),
    "developed": ("developed", {
        "name": "Construido", "icon": "l-developed", "emoji": "🏙️",
        "ramp": ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"],
        "description": "Porcentaje de la tierra del hexágono que es suelo construido (clase 50 de ESA WorldCover).",
        "note": "Los invernaderos pueden salir como construido.",
    }),
}


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def hex_pop(parts: list, recs: list) -> float:
    return sum(f * recs[k]["pop"] for k, f in parts if recs[k].get("pop") is not None)


def hex_density(parts: list, recs: list, land_km2: float, field: str = "pop") -> float | None:
    """`field` (people or dwellings) per km2 of land; null without land area or when municipalities without the
    field hold > 10 % of the hex (by area share)."""
    if land_km2 <= 0:
        return None
    have = sum(f for k, f in parts if recs[k].get(field) is not None)
    if not parts or have < COVERAGE_MIN * sum(f for _, f in parts):
        return None
    return sum(f * recs[k][field] for k, f in parts if recs[k].get(field) is not None) / land_km2


def merge_records(codes: list, ine_m: dict, housing: dict, migration: dict, crime: dict,
                  paro: dict | None = None, age: dict | None = None, hospitals: dict | None = None) -> list[dict]:
    """One flat record per municipality code: the ine record plus the fields of the housing, migration and crime
    interims, and (when given) SEPE unemployment (`paro`: latest month,
    `paro_year_ago`), age (`pop_15_64`) and the hospital interim `_hospitales` (`hosp_beds`, `hosp_dist` in km). A missing value stays None (never 0). Shared by the city hex grids and counties.json."""
    hm, mm, cm = housing["municipalities"], migration["municipalities"], crime["municipalities"]
    out = []
    for code in codes:
        r = dict(ine_m.get(code) or {})
        h = hm.get(code) or {}
        r.update(dw_total=h.get("dwellings_total"), dw_primary=h.get("dwellings_primary"),
                 dw_non_primary=h.get("dwellings_non_primary"), tourist_homes=h.get("tourist_homes"),
                 tourist_beds=h.get("tourist_beds"))
        m = mm.get(code) or {}
        tot, foreign, born, imm = (m.get(k) or {} for k in ("total", "foreign", "born_abroad", "immigrations_abroad"))
        r.update(total_2026=tot.get("2026"), foreign_2026=foreign.get("2026"), foreign_2021=foreign.get("2021"),
                 born_abroad_2026=born.get("2026"), imm_sum=None, imm_pop_sum=None)
        yrs = ("2022", "2023", "2024")
        if all(imm.get(y) is not None and tot.get(y) is not None for y in yrs):
            r["imm_sum"] = sum(imm[y] for y in yrs)
            r["imm_pop_sum"] = sum(tot[y] for y in yrs)
        c = (cm.get(code) or {}).get("2025") or {}
        c24 = (cm.get(code) or {}).get("2024") or {}
        r.update(crime_total=c.get("total"), crime_total_2024=c24.get("total"), burglary_dwellings=c.get("burglary_dwellings"))
        pmo = ((paro or {}).get("municipalities") or {}).get(code) or {}
        months = pmo.get("months") or {}
        r.update(paro=months.get((paro or {}).get("latest")), paro_year_ago=months.get((paro or {}).get("year_ago")),
                 pop_15_64=(((age or {}).get("municipalities") or {}).get(code) or {}).get("pop_15_64"))
        if hospitals:  # a municipality with no hospital has 0 beds (a real 0); the distance exists for every municipality
            r.update(hosp_beds=hospitals["beds"].get(code, 0), hosp_dist=hospitals["nearest_km"].get(code))
        out.append(r)
    return out


def hex_ratio(parts: list, recs: list, terms, min_den: float = 0.0) -> float | None:
    """sum(f*num) / sum(f*den) over the municipalities with a value, or None when they hold < COVERAGE_MIN of hex_pop,
    or when the weighted denominator is below `min_den`."""
    total = hex_pop(parts, recs)
    if total <= 0:
        return None
    num = den = covered = 0.0
    for k, f in parts:
        t = terms(recs[k])
        if t is None:
            continue
        num += f * t[0]
        den += f * t[1]
        covered += f * recs[k]["pop"]
    if den <= 0 or den < min_den or covered < COVERAGE_MIN * total:
        return None
    return num / den
