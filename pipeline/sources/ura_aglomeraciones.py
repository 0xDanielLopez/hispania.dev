"""Which urban agglomeration of the Basque Country the centre of each municipality falls in (Agencia Vasca del Agua, URA; layer "Aglomeraciones vigentes" of its WMS).

The layer cannot be downloaded: its WMS only answers which agglomerations are under a point. `fetch` asks once per municipality, at the coordinates of its town in Wikidata, and `process` keeps, per agglomeration
in force, the code (that of the questionnaire of Directive 91/271/EEC, so it joins with the plants of `miterd_edar`), the name, the description of its territory (the source cuts it at ~250 characters) and the
municipalities whose centre is inside. The builder (pipeline/build/depuradoras_municipios.py) completes them by hand with the ones that the description names.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date
from urllib.parse import quote, urlencode

from ..core.source import Source, SourceInfo

PAGE = "https://datos.gob.es/es/catalogo/a16003011-aglomeraciones-vigentes1"
WMS = "https://www.geo.euskadi.eus/WMS_URA"
LAYER = "snv_aglomeraciones_vigentes"
SPARQL = 'SELECT ?ine ?c WHERE { ?m wdt:P772 ?ine; wdt:P625 ?c. FILTER(REGEX(?ine,"^(01|20|48)[0-9]{3}$")) } ORDER BY ?ine ?c'
CENTRES = "centros.json"
HEAD = ["OBJECTID", "CODIGO", "NOMBRE", "ESTADO"]
D = 0.0025  # degrees around the point: the answer is about the pixel in the middle


def centres(doc: dict) -> dict:
    """{INE code: (longitude, latitude)} from the answer of Wikidata; the first point when there are several."""
    out: dict[str, tuple] = {}
    for b in doc["results"]["bindings"]:
        m = re.fullmatch(r"Point\((\S+) (\S+)\)", b["c"]["value"])
        out.setdefault(b["ine"]["value"], (float(m[1]), float(m[2])))
    return out


def point_url(lon: float, lat: float) -> str:
    return WMS + "?" + urlencode({"service": "WMS", "version": "1.1.1", "request": "GetFeatureInfo", "layers": LAYER, "query_layers": LAYER, "styles": "", "srs": "EPSG:4326",
                                  "bbox": f"{lon - D:.5f},{lat - D:.5f},{lon + D:.5f},{lat + D:.5f}", "width": 101, "height": 101, "x": 50, "y": 50, "format": "image/png",
                                  "info_format": "text/html", "feature_count": 20})


def parse(text: str) -> list:
    """[code, name, description] of the agglomerations in force in an answer of the WMS."""
    cell = lambda c: " ".join(html.unescape(re.sub(r"<[^>]+>", "", c)).split())
    head = [cell(c) for c in re.findall(r"(?is)<th[^>]*>(.*?)</th>", text)]
    if head and (head[:4] != HEAD or "DESCRIPCIO" not in head):
        raise ValueError(f"ura_aglomeraciones: unknown columns {head[:9]}")
    rows = [[cell(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", r)] for r in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", text)]
    return [[r[1], r[2], r[head.index("DESCRIPCIO")]] for r in rows if len(r) > 9 and r[3] == "Vigente"]


class UraAglomeraciones(Source):
    info = SourceInfo(
        id="ura_aglomeraciones",
        title="Agencia Vasca del Agua: aglomeraciones urbanas vigentes del País Vasco",
        publisher="Gobierno Vasco, Agencia Vasca del Agua (URA)",
        homepage=PAGE,
        license="Creative Commons Reconocimiento 4.0 (CC BY 4.0)",
        description="Aglomeración de saneamiento en la que cae el centro de cada municipio vasco (coordenadas de Wikidata, CC0), con la descripción de su ámbito.",
        used_for=["Ficha del municipio (Servicios y cuentas): qué depuradoras sirven a los municipios vascos (depuradoras_municipios.json)"],
    )

    def fetch(self, force=False):
        path = self.download("https://query.wikidata.org/sparql?format=json&query=" + quote(SPARQL), CENTRES, force=force, expect_binary=True)
        for c, (lon, lat) in centres(json.loads(path.read_text(encoding="utf-8"))).items():
            self.download(point_url(lon, lat), f"puntos/{c}.html", force=force)

    def process(self):
        towns = centres(json.loads((self.raw_dir / CENTRES).read_text(encoding="utf-8")))
        found: dict[str, list] = {}
        for c in towns:
            for code, name, text in parse((self.raw_dir / "puntos" / f"{c}.html").read_text(encoding="utf-8")):
                found.setdefault(code, [code, name, text, []])[3].append(c)
        if len(towns) < 251 or len(found) < 60:
            raise ValueError(f"ura_aglomeraciones: only {len(towns)} municipalities and {len(found)} agglomerations")
        day = date.fromtimestamp((self.raw_dir / CENTRES).stat().st_mtime).isoformat()
        print(f"    {len(towns)} municipalities, {sum(len(i[3]) for i in found.values())} inside one of {len(found)} agglomerations")
        return {"vintage": f"Capa consultada el {day}", "_files": [CENTRES], "date": day, "items": [found[c] for c in sorted(found)]}
