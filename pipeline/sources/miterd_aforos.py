"""Gauging stations of Spain (MITECO, Anuario de aforos: Red Oficial de Estaciones de Aforo).

The raw file is the GeoJSON of the official MITECO GeoServer WFS layer `agua:Estaciones_Aforos` (WGS84 lon/lat, no captcha).
`process` keeps only the stations with `estado` ALTA (active, 1,478 of 2,191) inside the box of Spain with Canarias and only
the fields the layer shows: code, name, river, kind of station, first year of measures, basin authority, municipality, province.
Nothing else of the file (owner, photograph, sensors, UTM coordinates, ...) is kept.
"""

from __future__ import annotations

import json
import re

from ..core import fetch
from ..core.source import Source, SourceInfo
from .dgt_radares import title_case

RAW_FILE = "estaciones.geojson"
PAGE = "https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/anuario-de-aforos.html"
URL = ("https://gis.miteco.gob.es/geoserver/agua/Estaciones_Aforos/wfs?service=WFS&version=2.0.0&request=GetFeature"
       "&typeNames=agua:Estaciones_Aforos&outputFormat=application/json&srsName=EPSG:4326")
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"
BOX = (-18.5, 4.5, 27.5, 44.0)  # lon0, lon1, lat0, lat1: Spain with Canarias
KINDS = {"RÍO": "rio", "EMBALSE": "embalse", "CONDUCCION": "conduccion", "EVAPORIMETRICA": "evaporimetrica"}
KIND_LIST = ["rio", "embalse", "conduccion", "evaporimetrica"]


def clean(s) -> str | None:
    s = " ".join(str(s or "").split())
    # 'ASÓN EN RAMALES' -> 'Asón en Ramales': the joining words of a station name stay in lower case
    return re.sub(r" (En|De|Del|La|Las|El|Los|Y|Antes|Aguas) ", lambda m: m.group(0).lower(), title_case(s)) if s else None


def province(s) -> str | None:
    """'BADAJOZ / 6015' -> 'Badajoz', 'JAÉN, PROVINCIA / 23' -> 'Jaén'; a value that is not a name (a file path) -> None."""
    s = " ".join(str(s or "").split()).split(" / ")[0]
    for tail in (", PROVINCIA", ", COMUNIDAD FORAL", ", PRINCIPADO"):
        s = s.replace(tail, "")
    if not s or "\\" in s or "." in s or any(c.isdigit() for c in s):
        return None
    return title_case(s)


def basin(s) -> str | None:
    """'C.H. Segura' and 'C.H. SEGURA' -> 'C.H. SEGURA'; other authorities (Augas de Galicia) as given."""
    s = " ".join(str(s or "").split())
    return (s.upper() if s.upper().startswith("C.H.") else s) or None


def parse(features: list) -> tuple[list, dict]:
    """Items [code, name, lon, lat, kind, year, basin, municipality, province, river] sorted by code, name, and the counts of what was left out."""
    items, drop = [], {"source_rows": len(features), "baja": 0, "outside_spain": 0}
    for f in features:
        p = f["properties"]
        if p.get("estado") != "ALTA":
            drop["baja"] += 1
            continue
        c = (f.get("geometry") or {}).get("coordinates")
        if not c or not (BOX[0] <= c[0] <= BOX[1] and BOX[2] <= c[1] <= BOX[3]):
            drop["outside_spain"] += 1
            continue
        if p["situacion_estacion"] not in KINDS:
            raise ValueError(f"unknown kind of station {p['situacion_estacion']!r}")
        y = p.get("ano_inicio_medidas")
        items.append([p["cod_hidro"], clean(p["nom_anuario"]) or "", round(c[0], 4), round(c[1], 4), KIND_LIST.index(KINDS[p["situacion_estacion"]]),
                      y if isinstance(y, int) and not isinstance(y, bool) and 1800 <= y <= 2100 else None,
                      basin(p.get("organismo_cuenca_visor")), clean(p.get("termino_municipal")), province(p.get("provincia")), clean(p.get("rio"))])
    items.sort(key=lambda i: (i[0], i[1], i[2], i[3]))
    return items, drop


class MiterdAforos(Source):
    info = SourceInfo(
        id="miterd_aforos",
        title="MITECO: Anuario de aforos, Red Oficial de Estaciones de Aforo",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        homepage=PAGE,
        license="Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011): reutilización citando la fuente, sin sugerir respaldo y manteniendo la fecha de los datos; no es CC BY",
        description="Estaciones de aforo de España (ríos, embalses, conducciones y evaporímetros) del Anuario de aforos del MITECO: posición, nombre, río, "
        "organismo de cuenca, municipio y año de inicio de las medidas. Solo las estaciones en alta.",
        used_for=["Capa de estaciones de aforo"],
    )

    def fetch(self, force=False):
        self.download(URL, RAW_FILE, force=force, headers={"User-Agent": UA, "Accept": "application/json"}, expect_binary=True)

    def process(self):
        doc = json.loads((self.raw_dir / RAW_FILE).read_text(encoding="utf-8"))
        items, drop = parse(doc["features"])
        date = fetch.read_manifest(self.id)[RAW_FILE]["retrieved"][:10]
        print(f"    {len(items)} active stations of {drop['source_rows']} ({drop['baja']} not active, {drop['outside_spain']} outside Spain)")
        return {"vintage": "Anuario de aforos del MITECO (WFS), descargado el " + date, "_files": [RAW_FILE], "date": date, "dropped": drop, "items": items}
