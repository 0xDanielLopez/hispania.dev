"""Lens metadata and municipal records: the metadata (name, unit, format, colours, description...) of the lenses whose
values the city hex grids compute from census sections (city.py, which picks INE_LENSES, NEW_LENSES and LAND_LENSES),
and merge_records (explorer.py, counties.json). lenses.json and the national per-hex lenses of the removed strategy map
went on 13-12; their per-hex formulas (hex_pop, hex_density, hex_ratio) and municipal terms (_terms_*), the hospital
lenses, the colour domain helpers and the unused group list went on 16-12 (only tests used them).
"""

from __future__ import annotations

# INE lens id -> metadata.
INE_LENSES = {
    "growth": {
        "group": "people", "name": "Crecimiento de la población 2021-2026", "icon": "l-people", "emoji": "📈",
        "unit": "variación de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"], "digits": 4,
        "description": "Variación de la población entre el 1 de enero de 2021 y el 1 de enero de 2026 (Censo anual de población, INE), con los municipios que tienen ambos datos.",
    },
    "age": {
        "group": "people", "name": "Edad media", "icon": "l-age", "emoji": "🎂",
        "unit": "años", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"], "digits": 1,
        "description": "Edad media de la población (Atlas de distribución de renta de los hogares, INE), ponderada por habitantes.",
    },
    "elderly": {
        "group": "people", "name": "Mayores de 65 años", "icon": "l-age", "emoji": "👴",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"], "digits": 4,
        "description": "Porcentaje de población de 65 y más años (Atlas de distribución de renta de los hogares, INE).",
    },
    "foreign": {
        "group": "people", "name": "Nacionalidad extranjera", "icon": "l-foreign-born", "emoji": "🌍",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "description": "Porcentaje de población sin nacionalidad española a 1 de enero de 2026 (Censo anual de población, tabla 65032, INE).",
    },
    "household": {
        "group": "people", "name": "Tamaño medio del hogar", "icon": "l-home", "emoji": "🏠",
        "unit": "personas", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine",
        "ramp": ["#1c1a05", "#45410f", "#76701d", "#a8a033", "#d4ce62", "#f8f6c4"], "digits": 2,
        "description": "Personas por hogar (Atlas de distribución de renta de los hogares, INE). El promedio se pondera por hogares, no por personas.",
    },
    "income": {
        "group": "prosperity", "name": "Renta neta media por persona", "icon": "l-income-eur", "emoji": "💶",
        "unit": "€", "format": "eur", "scale": "linear", "higher_is": "good", "source": "ine",
        "ramp": ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"], "digits": 0,
        "note": "Atlas de renta del INE: renta de los hogares por persona, sin establecimientos colectivos.",
        "description": "Renta neta media por persona (Atlas de distribución de renta de los hogares, INE), ponderada por habitantes.",
    },
    "poverty": {
        "group": "prosperity", "name": "Población bajo el 60 % de la mediana", "icon": "l-poverty", "emoji": "🥣",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "bad", "source": "ine",
        "ramp": ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"], "digits": 4,
        "description": "Porcentaje de población con ingresos por unidad de consumo por debajo del 60 % de la mediana nacional (Atlas de distribución de renta de los hogares, INE).",
        "note": "Sin dato en muchos municipios pequeños: el INE lo oculta por secreto estadístico.",
    },
    "higher_education": {
        "group": "knowledge", "name": "Estudios superiores (15 años o más)", "icon": "l-degrees", "emoji": "🎓",
        "unit": "% de la población de 15 años o más", "format": "pct", "scale": "linear", "higher_is": "good", "source": "ine",
        "ramp": ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"], "digits": 4,
        "note": "El INE solo publica el nivel de estudios de municipios de 500 habitantes o más.",
        "description": "Población de 15 años o más con educación superior sobre el total de esa edad (Censo 2021-2024, INE).",
    },
}

NEW_LENSES = {
    "non_primary_homes": {
        "group": "housing", "name": "Viviendas no principales", "icon": "l-home", "emoji": "🏖️",
        "unit": "% de las viviendas", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#1c1a05", "#5a4a12", "#9a7a22", "#d1a64a", "#eccf8f", "#fff6d8"], "digits": 4,
        "note": "Mezcla segundas residencias y viviendas vacías: el censo no las separa.",
        "description": "Viviendas que no son residencia principal sobre el total de viviendas familiares (Censo de población y viviendas 2021, tabla 59525, INE).",
    },
    "tourist_homes": {
        "group": "housing", "name": "Viviendas turísticas", "icon": "l-home", "emoji": "🧳",
        "unit": "% de las viviendas", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#0a1f2e", "#12476b", "#2b79a6", "#5fb0c9", "#a9dbd4", "#f0fbe6"], "digits": 4,
        "note": "Estadística experimental del INE. Viviendas turísticas de mayo de 2026 sobre viviendas totales del Censo 2021: cociente de dos fechas distintas.",
        "description": "Viviendas turísticas (mayo de 2026, tabla 39363, estadística experimental del INE) sobre el total de viviendas del Censo 2021 (tabla 59525).",
    },
    "tourist_beds": {
        "group": "housing", "name": "Plazas turísticas", "icon": "l-home", "emoji": "🛏️",
        "unit": "plazas por 100 hab.", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine_housing",
        "ramp": ["#1a0b2a", "#4d1f6e", "#8a3a8f", "#c9689a", "#f0a18c", "#fff0c2"], "digits": 2,
        "note": "Estadística experimental del INE. Mide la presión sobre los residentes; no dice cuántas plazas se ocupan.",
        "description": "Plazas en viviendas turísticas (mayo de 2026, tabla 39363, estadística experimental del INE) por cada 100 habitantes (Censo anual de población, 1 de enero de 2026).",
    },
    "immigration": {
        "group": "people", "name": "Llegadas desde el extranjero", "icon": "l-foreign-born", "emoji": "🛬",
        "unit": "por 1.000 hab. al año", "format": "float", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#2f2a5a", "#3f5fa0", "#3fa0a9", "#7fd6a6", "#e9fadd"], "digits": 2,
        "note": "Incluye a españoles que vuelven del extranjero. Es una llegada, no una persona distinta, y no resta las salidas.",
        "description": "Llegadas desde el extranjero (Estadística de Migraciones y Cambios de Residencia, tabla 69696, INE) por cada 1.000 habitantes: media anual de 2022 a 2024 sobre la población media de esos años (Censo anual de población, INE).",
    },
    "foreign_change": {
        "group": "people", "name": "Variación de extranjeros 2021-2026", "icon": "l-foreign-born", "emoji": "📊",
        "unit": "variación de la población extranjera", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "note": "En municipios con pocos extranjeros una variación pequeña en personas da un porcentaje grande.",
        "description": "Variación de la población con nacionalidad extranjera entre el 1 de enero de 2021 y el 1 de enero de 2026 (Censo anual de población, tabla 65032, INE).",
    },
    "born_abroad": {
        "group": "people", "name": "Nacidos en el extranjero", "icon": "l-foreign-born", "emoji": "🌐",
        "unit": "% de la población", "format": "pct", "scale": "linear", "higher_is": "neutral", "source": "ine_migration",
        "ramp": ["#0b0405", "#382a54", "#395d9c", "#3497a9", "#60ceac", "#def5e5"], "digits": 4,
        "note": "Incluye a españoles nacidos fuera de España.",
        "description": "Población nacida en el extranjero a 1 de enero de 2026 (Censo anual de población, tabla 65031, INE).",
    },
    "crime": {
        "group": "safety", "name": "Infracciones penales", "icon": "l-people", "emoji": "🚨",
        "unit": "por 1.000 hab.", "format": "float", "scale": "linear", "higher_is": "bad", "source": "interior_crime",
        "ramp": ["#10060f", "#4a1342", "#8a2358", "#c7414a", "#ee8a4f", "#fcdc8a"], "digits": 1,
        "note": "Solo municipios de más de 20.000 habitantes; en zonas turísticas la población flotante sube la tasa. Son hechos conocidos, no condenas.",
        "description": "Infracciones penales conocidas en 2025 (Balance de Criminalidad, Ministerio del Interior) por cada 1.000 habitantes de los municipios con dato (Censo anual de población, 1 de enero de 2026).",
    },
    "burglary": {
        "group": "safety", "name": "Robos con fuerza en domicilios", "icon": "l-home", "emoji": "🚪",
        "unit": "por 1.000 hab.", "format": "float", "scale": "linear", "higher_is": "bad", "source": "interior_crime",
        "ramp": ["#10060f", "#4a1342", "#8a2358", "#c7414a", "#ee8a4f", "#fcdc8a"], "digits": 2,
        "note": "Solo municipios de más de 20.000 habitantes; en zonas turísticas la población flotante sube la tasa. Son hechos conocidos, no condenas.",
        "description": "Robos con fuerza en domicilios (tipología 7.1 del Balance de Criminalidad 2025, Ministerio del Interior) por cada 1.000 habitantes de los municipios con dato (Censo anual de población, 1 de enero de 2026).",
    },
    "unemployment": {
        "group": "prosperity", "name": "Paro registrado", "icon": "l-income", "emoji": "💼",
        "unit": "% de la población de 15 a 64 años", "format": "pct", "scale": "linear", "higher_is": "bad", "source": "sepe_paro",
        "ramp": ["#0d1b2a", "#2b3a67", "#6b4c9a", "#c1517a", "#f08a5d", "#ffd98e"], "digits": 4,
        "note": "Paro registrado en las oficinas de empleo, no la tasa de paro de la EPA: solo cuenta a quien está apuntado como demandante. "
        "Sin dato donde el SEPE oculta la cifra (1 a 4 personas): ahí no hay un 0.",
        "description": "Personas en paro registrado en {month} (SEPE) sobre los residentes de 15 a 64 años a 1 de enero de {pop_year} (Censo anual de población, tabla 68535, INE). "
        "El INE no publica edades año a año por municipio desde 2022, así que el denominador empieza a los 15. Origen de los datos: Servicio Público de Empleo Estatal.",
    },
}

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


def merge_records(codes: list, ine_m: dict, housing: dict, migration: dict, crime: dict,
                  paro: dict | None = None, age: dict | None = None, hospitals: dict | None = None) -> list[dict]:
    """One flat record per municipality code: the ine record plus the fields of the housing, migration and crime
    interims, and (when given) SEPE unemployment (`paro`: latest month,
    `paro_year_ago`), age (`pop_15_64`) and the hospital interim `_hospitales` (`hosp_beds`, `hosp_dist` in km). A missing value stays None (never 0). Used by counties.json (explorer.py)."""
    hm, mm, cm = housing["municipalities"], migration["municipalities"], crime["municipalities"]
    crime_previous, crime_latest = crime.get("years") or ["2024", "2025"]  # the two closings of the interim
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
        c = (cm.get(code) or {}).get(crime_latest) or {}
        c_prev = (cm.get(code) or {}).get(crime_previous) or {}
        r.update({"crime_total": c.get("total"), f"crime_total_{crime_previous}": c_prev.get("total"),
                  "burglary_dwellings": c.get("burglary_dwellings")})  # same key order as before
        pmo = ((paro or {}).get("municipalities") or {}).get(code) or {}
        months = pmo.get("months") or {}
        r.update(paro=months.get((paro or {}).get("latest")), paro_year_ago=months.get((paro or {}).get("year_ago")),
                 pop_15_64=(((age or {}).get("municipalities") or {}).get(code) or {}).get("pop_15_64"))
        if hospitals:  # a municipality with no hospital has 0 beds (a real 0); the distance exists for every municipality
            r.update(hosp_beds=hospitals["beds"].get(code, 0), hosp_dist=hospitals["nearest_km"].get(code))
        out.append(r)
    return out
