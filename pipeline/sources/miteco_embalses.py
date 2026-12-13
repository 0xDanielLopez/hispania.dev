"""Reservoirs of peninsular Spain and how full they are this week (MITECO, Boletín Hidrológico semanal).

The raw file is the JSON of the official MITECO ArcGIS feature service `Embalses_Mapa` (organisation `miteco`, owner
`BolHidro_miteco`), the one behind the "Reserva hídrica" dashboard linked from the Boletín Hidrológico page: one point per
reservoir of the latest bulletin (375 on 8-12-2026), with its capacity and stored water in hm3, the change against the
previous week, the bulletin area (ámbito) and the use (consuntivo or hidroeléctrico). WGS84 lon/lat, no captcha, no key.
The same numbers are in the weekly BD-Embalses.mdb of the bulletin (checked 13-12: same 375 rows, 56,049 and 31,984 hm3).

`process` keeps only those fields: id, name, position, ámbito, use, capacity, stored water and the weekly change.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from ..core.source import Source, SourceInfo

RAW_FILE = "embalses_mapa.json"
PAGE = "https://www.miteco.gob.es/es/agua/temas/evaluacion-de-los-recursos-hidricos/boletin-hidrologico.html"
SERVICE = "https://services-eu1.arcgis.com/RvnYk1PBUJ9rrAuT/arcgis/rest/services/Embalses_Mapa/FeatureServer/0"
URL = SERVICE + "/query?where=1%3D1&outFields=*&outSR=4326&resultRecordCount=2000&f=json"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"
BOX = (-9.6, 3.5, 35.8, 43.95)  # lon0, lon1, lat0, lat1: the bulletin is peninsular (no Baleares, no Canarias)
USES = {"Consuntivo": "consuntivo", "Hidroeléctrico": "hidroelectrico"}
USE_LIST = ["consuntivo", "hidroelectrico"]
# 'Grado, El' -> 'El Grado', 'Agavanzal, Nª Sª de' -> 'Nª Sª de Agavanzal': the bulletin writes the article after a comma
_TAIL = re.compile(r"^(.+?),\s*((?:El|La|Los|Las|O|A|Os|As|Es|Sa|Nª Sª de|N\.ª S\.ª de))$")


_TAIL_PAREN = re.compile(r"^(.+?)\s*\((El|La|Los|Las|O|A|Os|As)\)$")  # 'Loteta (La)' -> 'La Loteta'; '(Estanca)', '(San Agustín)' stay
_TAIL_ALIAS = re.compile(r"^(.+?),\s*(El|La|Los|Las)-\((.+)\)$")  # 'Vellón,El-(Pedrezuela)' -> 'El Vellón (Pedrezuela)'


def display_name(s) -> str:
    s = " ".join(str(s or "").split())
    m = _TAIL_ALIAS.match(s)
    if m:
        return f"{m.group(2)} {m.group(1)} ({m.group(3)})"
    m = _TAIL.match(s) or _TAIL_PAREN.match(s)
    return f"{m.group(2)} {m.group(1)}" if m else s


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def parse(doc: dict) -> dict:
    """Items [id, name, lon, lat, ambito, use, capacity_hm3, stored_hm3, change_hm3] sorted by id, plus the bulletin date and totals.

    Raises ValueError when the service answers something else (an error object, a cut list, mixed weeks, an unknown use)."""
    if "error" in doc:
        raise ValueError(f"service error: {doc['error']}")
    if doc.get("exceededTransferLimit"):
        raise ValueError("the service cut the list (exceededTransferLimit): raise resultRecordCount")
    feats = doc.get("features") or []
    items, weeks, drop = [], set(), {"source_rows": len(feats), "outside_box": 0, "no_capacity": 0}
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        lon, lat = _num(g.get("x")), _num(g.get("y"))
        if lon is None or lat is None or not (BOX[0] <= lon <= BOX[1] and BOX[2] <= lat <= BOX[3]):
            drop["outside_box"] += 1
            continue
        cap, cur = _num(a.get("agua_total")), _num(a.get("agua_actual"))
        if not cap or cap <= 0 or cur is None or cur < 0:
            drop["no_capacity"] += 1
            continue
        use = a.get("Uso")
        if use not in USES:
            raise ValueError(f"unknown use {use!r}")
        weeks.add(a.get("fecha"))
        chg = _num(a.get("Variacion_Reserva"))
        items.append([int(a["EMBALSE_ID"]), display_name(a.get("embalse_nombre")), round(lon, 4), round(lat, 4),
                      " ".join(str(a.get("ambito_nombre") or "").split()) or None, USE_LIST.index(USES[use]),
                      round(cap, 2), round(cur, 2), round(chg, 2) if chg is not None else None])
    if len(weeks) != 1 or not isinstance(next(iter(weeks)), (int, float)):
        raise ValueError(f"expected one bulletin week, got {sorted(map(str, weeks))}")
    week = datetime.fromtimestamp(next(iter(weeks)) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    items.sort(key=lambda i: i[0])
    return {"week": week, "items": items, "dropped": drop}


class MitecoEmbalses(Source):
    info = SourceInfo(
        id="miteco_embalses",
        title="MITECO: Boletín Hidrológico semanal, reserva de los embalses (servicio Embalses_Mapa)",
        publisher="Ministerio para la Transición Ecológica y el Reto Demográfico (MITECO)",
        homepage=PAGE,
        license="Aviso legal del MITECO (Ley 37/2007 y RD 1495/2011): reutilización citando la fuente, sin sugerir respaldo y manteniendo la fecha de los datos; no es CC BY",
        description="Embalses de la España peninsular del Boletín Hidrológico semanal del MITECO (datos provisionales): posición, nombre, ámbito, "
        "uso, capacidad, agua embalsada y cambio respecto a la semana anterior, en hm³.",
        used_for=["Capa de embalses (llenado semanal)"],
    )

    def fetch(self, force=False):
        # one file per week of the bulletin: refresh with `fetch miteco_embalses --force` (the cached file is never re-downloaded otherwise)
        self.download(URL, RAW_FILE, force=force, headers={"User-Agent": UA, "Accept": "application/json"}, expect_binary=True)

    def process(self):
        out = parse(json.loads((self.raw_dir / RAW_FILE).read_text(encoding="utf-8")))
        print(f"    {len(out['items'])} reservoirs of {out['dropped']['source_rows']} in the bulletin of {out['week']}")
        return {"vintage": "Boletín Hidrológico del MITECO, semana del " + out["week"], "_files": [RAW_FILE], **out}
