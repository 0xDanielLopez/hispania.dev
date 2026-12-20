"""satelite/cajas.json: the box the satellite page flies to for each municipality, computed here once instead of in the browser.

The page used to download municipios_geo.json (5 MB) on the main thread only to work out these boxes before handing the outlines
to MapLibre; now MapLibre's worker fetches the outlines itself and the page reads this small file (PageSpeed desktop: a 392 ms
task in satelite.js and the copy of the whole collection to the worker).
Each box is the one satelite.js computed (the same rule, on the same 4-decimal coordinates of municipios_geo.json): the box of the
largest part of the municipality (by box area), widened to every other part whose centre is within 42 km of it, so a far
exclave or island does not make the view zoom out to half a province.

Format: {"cajas": {INE code: [lon min, lat min, lon max, lat max]}}, one entry per feature of municipios_geo.json.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..core.store import WEB_DATA, write_web
from .municipios_geo import BOUNDS

REQUIRES = ["municipios_geo.json"]
PRODUCES = ["satelite/cajas.json"]

NEAR_KM = 42  # parts of a municipality closer than this to its largest part are inside its box


def box(geom: dict) -> list[float]:
    """[x0, y0, x1, y1] as satelite.js bbox() did: outer rings only, largest part, plus the parts within NEAR_KM of it."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    boxes = []
    for poly in polys:
        xs = [p[0] for p in poly[0]]
        ys = [p[1] for p in poly[0]]
        boxes.append([min(xs), min(ys), max(xs), max(ys)])

    def size(b):
        return (b[2] - b[0]) * (b[3] - b[1])

    main = boxes[0]
    for b in boxes[1:]:
        if size(b) > size(main):  # the first of the largest, as Array.reduce with '>' keeps it
            main = b
    kx, ky = 111 * math.cos(((main[1] + main[3]) / 2) * math.pi / 180), 111
    out = list(main)
    for b in boxes:
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        dx = max(main[0] - cx, 0, cx - main[2]) * kx
        dy = max(main[1] - cy, 0, cy - main[3]) * ky
        if math.hypot(dx, dy) <= NEAR_KM:
            out = [min(out[0], b[0]), min(out[1], b[1]), max(out[2], b[2]), max(out[3], b[3])]
    return out


def build_doc(geo: dict) -> dict:
    return {"cajas": {f["properties"]["c"]: box(f["geometry"]) for f in sorted(geo["features"], key=lambda f: f["properties"]["c"])}}


def build() -> None:
    geo = json.loads((WEB_DATA / "municipios_geo.json").read_text(encoding="utf-8"))
    doc = build_doc(geo)
    write_web("satelite/cajas.json", doc)
    print(f"    satelite_cajas: {len(doc['cajas'])} boxes")


def check(web_dir, today=None) -> list[tuple[str, str]]:
    path = Path(web_dir) / "satelite" / "cajas.json"
    if not path.exists():
        return [("NOTE", "satelite/cajas.json no construido (opcional)")]
    d = json.loads(path.read_text(encoding="utf-8")).get("cajas") or {}
    out: list[tuple[str, str]] = []
    lon0, lon1, lat0, lat1 = BOUNDS
    bad = [c for c, b in d.items() if not (len(b) == 4 and lon0 <= b[0] < b[2] <= lon1 and lat0 <= b[1] < b[3] <= lat1)]
    out.append(("FAIL", f"satelite/cajas.json: boxes empty or outside Spain {bad[:5]}") if bad else ("PASS", f"satelite/cajas.json: {len(d)} boxes inside Spain"))
    geo_path = Path(web_dir) / "municipios_geo.json"
    if geo_path.exists():
        want = build_doc(json.loads(geo_path.read_text(encoding="utf-8")))["cajas"]
        out.append(("PASS", "satelite/cajas.json: equal to the boxes of municipios_geo.json") if want == d else
                   ("FAIL", f"satelite/cajas.json: not the boxes of municipios_geo.json (rebuild satelite_cajas): {len(set(want) ^ set(d))} codes differ"))
    return out
