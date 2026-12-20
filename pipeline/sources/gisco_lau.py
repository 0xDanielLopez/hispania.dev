"""Spanish municipalities from the Eurostat GISCO LAU 2024 boundaries (1:1 million)."""

import json
import re
import urllib.error
import urllib.request
from datetime import date

from ..core import fetch
from ..core.geo import geojson_rings
from ..core.source import Source, SourceInfo
from ._spain import CCAA, PROVINCE_TO_CCAA

URL = "https://gisco-services.ec.europa.eu/distribution/v2/lau/geojson/LAU_RG_01M_{year}_4326.geojson"
FILE = "LAU_RG_01M_{year}_4326.geojson"
FLOOR_YEAR = 2024  # newest edition known when this was written; never go below it
MIN_MUNICIPALITIES = 8100


def edition_served(url: str, timeout: int = 30) -> bool:
    """True if the publisher serves a data file at `url`; a text/html answer counts as missing."""
    if not fetch.url_exists(url, timeout):
        return False
    try:
        with urllib.request.urlopen(fetch._request(url, "GET", {"Range": "bytes=0-0"}), timeout=timeout) as r:
            return r.status in (200, 206) and "html" not in (r.headers.get("Content-Type") or "").lower()
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return False


def newest_year(offline: bool, cached: list[int], today: date | None = None) -> int:
    """Edition year to fetch. Never below FLOOR_YEAR nor below the newest cached edition. Offline: newest cached.
    Online: a newer year (up to next year) the publisher serves; a failed probe counts as "not served"."""
    newest = max([y for y in cached if y >= FLOOR_YEAR] or [FLOOR_YEAR])
    if offline:
        return newest
    for y in range((today or date.today()).year + 1, newest, -1):
        try:
            if edition_served(URL.format(year=y)):
                return y
        except Exception:  # noqa: BLE001 - a failed probe must never break the fetch
            continue
    return newest


def iter_features(text: str):
    """Yield the features of a GeoJSON FeatureCollection one by one, without parsing the whole text at once."""
    dec = json.JSONDecoder()
    key = text.index('"features"')
    pos = text.index("[", key) + 1
    n = len(text)
    while True:
        while pos < n and text[pos] in " \t\r\n,":
            pos += 1
        if pos >= n or text[pos] == "]":
            return
        feat, pos = dec.raw_decode(text, pos)
        yield feat


def parse_spanish_municipalities(text: str) -> list[dict]:
    """Keep only the features whose CNTR_CODE is ES, as municipality dicts sorted by INE code."""
    out = []
    for f in iter_features(text):
        p = f.get("properties") or {}
        if p.get("CNTR_CODE") != "ES":
            continue
        gid = str(p["GISCO_ID"])
        code = gid.split("_", 1)[1]
        province = code[:2]
        if province not in PROVINCE_TO_CCAA:
            raise ValueError(f"unknown province code {province!r} for municipality {gid}")
        out.append({
            "code": code,
            "name": p.get("LAU_NAME"),
            "province": province,
            "ccaa": PROVINCE_TO_CCAA[province],
            "area_km2": round(float(p.get("AREA_KM2") or 0), 2),
            "rings": geojson_rings(f["geometry"]),
        })
    out.sort(key=lambda m: m["code"])
    return out


class GiscoLau(Source):
    info = SourceInfo(
        id="gisco_lau",
        title="Unidades Administrativas Locales (LAU) 2024, 1:1 millón",
        publisher="Eurostat GISCO",
        homepage="https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/local-administrative-units",
        license="© EuroGeographics para los límites administrativos. Condiciones de GISCO: uso no comercial, con este aviso "
        "visible en el mapa; fuera de la licencia MIT de este proyecto.",
        description="Límites de los ~8.100 municipios españoles (el archivo de toda la UE se filtra a España). "
        "Su unión es la masa terrestre española; agruparlos por provincia da las 19 comunidades autónomas "
        "(el nivel superior del mapa) y los municipios son el segundo nivel.",
        used_for=["Mapa: tierra y agua", "Límites de las comunidades autónomas", "Búsqueda de municipios"],
    )

    def _cached_years(self) -> list[int]:
        pat = re.compile(FILE.format(year=r"(\d{4})") + "$")
        return sorted(int(m.group(1)) for p in self.raw_dir.glob("LAU_RG_01M_*_4326.geojson") if (m := pat.match(p.name)))

    def fetch(self, force=False):
        y = newest_year(self.offline, self._cached_years())
        self.download(URL.format(year=y), FILE.format(year=y), force=force)

    def process(self):
        year = max([y for y in self._cached_years() if y >= FLOOR_YEAR] or [FLOOR_YEAR])
        file = FILE.format(year=year)
        text = (self.raw_dir / file).read_text(encoding="utf-8")
        munis = parse_spanish_municipalities(text)
        del text
        if len(munis) < MIN_MUNICIPALITIES:
            raise ValueError(f"only {len(munis)} Spanish municipalities in LAU (expected at least {MIN_MUNICIPALITIES})")
        missing = sorted(set(PROVINCE_TO_CCAA) - {m["province"] for m in munis})
        if missing:
            raise ValueError(f"no municipalities for provinces {missing}")
        return {
            "vintage": f"GISCO LAU {year} (1:1 millón)",
            "_files": [file],
            "municipalities": munis,
            "ccaa": CCAA,
        }
