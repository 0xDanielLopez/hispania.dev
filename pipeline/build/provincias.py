"""provincias.json: the one data file of the page "Emisiones por provincia" (what industries and farms release to air, by province).

* `provinces`: 52 provinces ordered by code. `name`, `ccaa_name` and `population` as in mapa_municipios.json; `c`, `r` and `air` (CO2, CH4,
  NH3 and NOx only) copied from emisiones.json `provincias`, and absent where they are absent there (Cantabria has no air; Ceuta and Melilla
  are not in that file).
* `g`: farms among those complexes (sector 7 of the register: pigs, poultry, aquaculture), from the `prtr` interim; 0 or 3 or more. With 1 or 2 it
  is absent, and so is it when the rest of the complexes would be 1 or 2 (the subtraction would show them). `farms`: Spain, {n: farms, c: complexes,
  pigs, birds, fish}. Counts only, never what farms release: that would need its own suppression against the municipal figures.
* `h`: {co2, nox}, tonnes to air in each year of `years` (2019 to `year`), null when fewer than 3 complexes reported it (or they add up to under half a tonne). The last value is `air` itself, so a
  figure held back in emisiones.json is held back here too; the earlier years come from the `prtr` interim (`history`), where nothing else of those years is published.
* `water`: Spain, nitrogen (`n`) and phosphorus (`p`) released straight to the sea or to a river basin, from the `prtr` interim: `c` complexes, `t` tonnes and, for urban treatment
  plants (`edar`), fish farms (`fish`) and the rest, [tonnes to the sea, tonnes to rivers]. Every figure comes from 3 complexes or more. No provinces: one plant would decide most of them.
* `d`: the outline of the province, an SVG path in the SAME frame as `shapes` of mapa_municipios.json (`w` x `h`, Canarias in its inset).
  Built from the full-resolution rings of the GISCO LAU interim: the edges used by two municipalities of the same province go out, the rest
  chain into rings, those are projected and only then simplified. A border shared with another province is cut into arcs at the points where
  the neighbour changes, and each arc is simplified once in a fixed direction, so two neighbours keep exactly the same line. An interior ring
  stays only where another province lies in it (Treviño inside Araba/Álava) or where it is water (WATER: the Mar Menor); a hole nobody fills goes
  away with whatever the province has inside it. Outer rings run one way and holes the other, so the path fills right with either fill rule. Secondary rings under `MIN_PART_AREA` are dropped, the main one always stays.
* `x`, `y`: a point inside the largest ring, near its centre (label or circle).
Format: see docs/DATA_CONTRACTS.md "provincias.json".
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ..core.geo import MapProjection
from ..core.store import WEB_DATA, load_interim, write_web
from .simple import ring_area, simplify

REQUIRES = ["gisco_lau", "prtr", "projection.json", "mapa_municipios.json", "emisiones.json"]
PRODUCES = ["provincias.json"]

AIR_KEYS = ("co2", "ch4", "nh3", "nox")
PAST_KEYS = {"co2": "Dióxido de carbono (CO2)", "nox": "Óxidos de nitrógeno (NOx/NO2)"}  # sources/prtr.py HISTORY
PROVINCE_KEYS = ("code", "name", "ccaa_name", "population")
EPS = 0.45  # Douglas-Peucker tolerance in map units (the map is 1000 wide, 1 unit is about 1,1 km)
MIN_PART_AREA = 2.0  # secondary rings smaller than this (map units squared, about 2,5 km2) are dropped
HOLE_SHARED = 0.5  # a hole stays when at least this share of its edges belongs to another province
WATER = [(-0.79, 37.73)]  # lon, lat of a point of each lagoon that no municipality covers and that the map keeps as water: the Mar Menor (Murcia)
AREA_TOLERANCE = 0.04  # outline against its municipal shapes in mapa_municipios.json (worst 22-12-2026: Burgos 2.8 %, communal land of no municipality)
TINY = {"51", "52"}  # Ceuta and Melilla, 10 map units squared: whole-number coordinates move their area by 20 %
MAX_BYTES = 130_000
MIN_COMPLEXES = 3
FARM_KINDS = ("pigs", "birds", "fish")
N_PROVINCES = 52
WATER_WHO = ("edar", "fish", "rest")
NOTICE = ("Límites provinciales: Eurostat GISCO, LAU 2024 1:1 millón, © EuroGeographics (uso no comercial); "
          "fuera de la licencia MIT de este proyecto.")

Pt = tuple


# ---------------------------------------------------------------- geometry (plain lists of (x, y), standard library only)

def _open(ring: list) -> list:
    ring = [tuple(p) for p in ring]
    return ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring


def dissolve(rings_by_muni: list[list[list]]) -> list[list]:
    """Rings of the union of the municipalities: every edge used an even number of times (two municipalities share it) goes out, the
    rest chain into closed rings (open, last point not repeated). Shared borders must have the same vertices on both sides."""
    use: dict = defaultdict(int)
    for rings in rings_by_muni:
        for ring in rings:
            r = _open(ring)
            for a, b in zip(r, r[1:] + r[:1]):
                if a != b:
                    use[frozenset((a, b))] += 1
    nxt: dict = defaultdict(list)
    for e, n in use.items():
        if n % 2:
            a, b = tuple(e)
            nxt[a].append(b)
            nxt[b].append(a)
    out = []
    for start in sorted(nxt):
        while nxt[start]:
            ring, cur = [start], nxt[start].pop()
            nxt[cur].remove(start)
            while cur != start:
                ring.append(cur)
                opts = nxt[cur]
                if not opts:  # broken chain (cannot happen with closed input): drop it
                    ring = []
                    break
                # at a point where the border touches itself, take the edge that is not the way back, the first one
                nxt_pt = opts.pop(0)
                nxt[nxt_pt].remove(cur)
                cur = nxt_pt
            if len(ring) >= 3:
                out.append(ring)
    return out


def inside(pt: Pt, ring: list) -> bool:
    """Even-odd point in ring."""
    x, y = pt
    n, c = len(ring), False
    for i in range(n):
        (xa, ya), (xb, yb) = ring[i], ring[(i + 1) % n]
        if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
            c = not c
    return c


def _mid(ring: list) -> Pt:
    """Midpoint of the longest edge: a point of the ring that is not one of its vertices."""
    a, b = max(zip(ring, ring[1:] + ring[:1]), key=lambda e: (e[0][0] - e[1][0]) ** 2 + (e[0][1] - e[1][1]) ** 2)
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)


def hole_flags(rings: list[list]) -> list[bool]:
    """A ring is a hole when an odd number of the bigger rings of the province contain it (tested on the midpoint of its longest edge)."""
    flags = []
    for i, r in enumerate(rings):
        probe = _mid(r)
        flags.append(sum(inside(probe, o) for j, o in enumerate(rings) if j != i and ring_area(o) > ring_area(r)) % 2 == 1)
    return flags


def province_rings(provinces: dict[str, list[list[list]]]) -> dict[str, list[tuple[list, bool]]]:
    """{province: [(ring, is_hole)]}: the dissolved rings of each province, holes kept only where another province lies in them
    (at least HOLE_SHARED of the edges of the hole belong to another province) or where they are WATER. When a hole goes away, so do the
    pieces of the province inside it: they are already painted."""
    dissolved = {p: dissolve(ms) for p, ms in provinces.items()}
    owners: dict = defaultdict(set)
    for p, rings in dissolved.items():
        for r in rings:
            for a, b in zip(r, r[1:] + r[:1]):
                owners[frozenset((a, b))].add(p)
    out = {}
    for p, rings in dissolved.items():
        keep, gone = [], []
        for r, hole in zip(rings, hole_flags(rings)):
            if hole:
                edges = list(zip(r, r[1:] + r[:1]))
                shared = sum(len(owners[frozenset(e)]) > 1 for e in edges)
                if shared < HOLE_SHARED * len(edges) and not any(inside(w, r) for w in WATER):
                    gone.append(r)
                    continue
            keep.append((r, hole))
        out[p] = [(r, hole) for r, hole in keep if not any(ring_area(g) > ring_area(r) and inside(_mid(r), g) for g in gone)]
    return out


def edge_labels(provs: dict[str, list[tuple[list, bool]]]) -> dict:
    owners: dict = defaultdict(set)
    for p, rings in provs.items():
        for r, _ in rings:
            for a, b in zip(r, r[1:] + r[:1]):
                owners[frozenset((a, b))].add(p)
    return owners


def simplify_ring(raw: list, mapped: list, labels: list, eps: float) -> list:
    """Simplify one ring in map units without breaking shared borders. `raw` are the source points (the key that two neighbours
    have in common), `mapped` the same points in map units, `labels[i]` who else uses the edge raw[i] -> raw[i+1]. The ring is cut where the
    label changes; each arc is simplified once, always from its smaller end point, so the neighbour gets the same points."""
    n = len(raw)
    cuts = [i for i in range(n) if labels[i - 1] != labels[i]]
    if not cuts:  # one label all round: cut at the smallest point, direction by its neighbours
        cuts = [min(range(n), key=lambda i: raw[i])]
    arcs = []
    for k, s in enumerate(cuts):
        e = cuts[(k + 1) % len(cuts)]
        idx = [s]
        i = s
        while True:
            i = (i + 1) % n
            idx.append(i)
            if i == e:
                break
        arcs.append(idx)
    out: list = []
    for idx in arcs:
        key = [raw[i] for i in idx]
        flip = key[0] > key[-1] or (key[0] == key[-1] and len(key) > 2 and key[1] > key[-2])
        pts = [mapped[i] for i in (reversed(idx) if flip else idx)]
        s = simplify(pts, eps)
        if flip:
            s.reverse()
        out += s[:-1]
    return out


def to_path_points(pts: list) -> list[tuple[int, int]]:
    q = [(round(x), round(y)) for x, y in pts]
    d = [q[0]]
    for p in q[1:]:
        if p != d[-1]:
            d.append(p)
    if len(d) > 1 and d[-1] == d[0]:
        d.pop()
    return d


def signed_area(pts: list) -> float:
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2


def outlines(provinces: dict[str, list[list[list]]], to_map, eps: float = EPS, min_part: float = MIN_PART_AREA) -> dict:
    """{province: [(integer points, is_hole)]}, biggest ring first. `provinces` = {code: [rings of each municipality]} in source
    coordinates; `to_map(ring)` projects one source ring into map units, point for point."""
    provs = province_rings(provinces)
    owners = edge_labels(provs)
    out = {}
    for p, rings in provs.items():
        cand = []
        for r, hole in rings:
            labels = [frozenset(owners[frozenset((a, b))] - {p}) for a, b in zip(r, r[1:] + r[:1])]
            pts = to_path_points(simplify_ring(r, to_map(r), labels, eps))
            if len(pts) >= 3:
                cand.append((abs(signed_area(pts)), pts, hole))
            elif not hole:
                cand.append((0.0, pts, hole))
        cand.sort(key=lambda t: -t[0])
        keep = []
        for i, (area, pts, hole) in enumerate(cand):
            if i > 0 and area < min_part:
                continue
            if len(pts) < 3:  # the main ring collapsed: a 1-unit triangle keeps the province visible
                x, y = pts[0]
                pts = [(x, y), (x + 1, y), (x + 1, y + 1)]
            if (signed_area(pts) > 0) == hole:  # outer rings one way, holes the other
                pts = pts[::-1]
            keep.append((pts, hole))
        out[p] = keep
    return out


def path_d(rings: list[tuple[list, bool]]) -> str:
    return "".join("M" + " L".join(f"{x} {y}" for x, y in pts) + " Z" for pts, _ in rings)


def label_point(rings: list[tuple[list, bool]]) -> tuple[int, int]:
    """A point inside the largest outer ring and outside its holes, near its centre: the widest stretch of the row through the
    area centroid (rows around it when that one is too thin)."""
    main = next(pts for pts, hole in rings if not hole)
    holes = [pts for pts, hole in rings if hole and inside(pts[0], main)]
    a = cx = cy = 0.0
    n = len(main)
    for i in range(n):
        (xa, ya), (xb, yb) = main[i], main[(i + 1) % n]
        cr = xa * yb - xb * ya
        a += cr
        cx += (xa + xb) * cr
        cy += (ya + yb) * cr
    cx, cy = (cx / (3 * a), cy / (3 * a)) if abs(a) > 1e-9 else main[0]
    ys = [y for _, y in main]
    span = max(ys) - min(ys)
    best = None
    for k in range(0, 21):
        y = cy + (-1) ** k * ((k + 1) // 2) * span / 40
        xs = []
        for ring in [main] + holes:
            m = len(ring)
            for i in range(m):
                (xa, ya), (xb, yb) = ring[i], ring[(i + 1) % m]
                if (ya > y) != (yb > y):
                    xs.append(xa + (y - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        for u, v in zip(xs[0::2], xs[1::2]):
            mid = (u + v) / 2
            score = (v - u) - abs(mid - cx) * 0.25 - abs(y - cy) * 0.5
            pt = (round(mid), round(y))
            if (best is None or score > best[0]) and inside(pt, main) and not any(inside(pt, h) for h in holes):
                best = (score, pt)
    if best is None:  # a sliver: any vertex pulled to the inside is not possible, the first vertex is on the outline itself
        return main[0]
    return best[1]


# ---------------------------------------------------------------- the file

def farm_count(area: dict) -> int | None:
    """Farms of one area of the prtr interim; None when they, or the rest of its complexes, are 1 or 2."""
    n, rest = area["sectors"].get("7", 0), area["complexes"] - area["sectors"].get("7", 0)
    return None if 0 < n < MIN_COMPLEXES or 0 < rest < MIN_COMPLEXES else n


def farm_totals(nation: dict) -> dict:
    kinds = nation["farms"]
    unknown = set(kinds) - set(FARM_KINDS)
    if unknown:
        raise ValueError(f"provincias.json: farm activity codes the page has no name for ({sorted(unknown)}): see FARMS in sources/prtr.py")
    return {"n": sum(kinds.values()), "c": nation["complexes"], **{k: kinds.get(k, 0) for k in FARM_KINDS}}


def water_totals(direct: dict) -> dict:
    out = {}
    for key, name in (("n", "Nitrógeno total"), ("p", "Fósforo total")):
        w = direct[name]
        cells = {who: [w[who][to] for to in ("sea", "river")] for who in WATER_WHO}
        if any(c["n"] < MIN_COMPLEXES for pair in cells.values() for c in pair):
            raise ValueError(f"provincias.json: a figure of {name} to water comes from fewer than {MIN_COMPLEXES} complexes")
        total = sum(c["kg"] for pair in cells.values() for c in pair)
        out[key] = {"c": w["complexes"], "t": int(total / 1000 + 0.5), **{who: [int(c["kg"] / 1000 + 0.5) for c in pair] for who, pair in cells.items()}}
    return out


def series(code: str, air: dict, history: dict) -> dict:
    """{co2, nox} -> tonnes per year, the earlier years of the interim and then the figure of emisiones.json; {} when there is none at all."""
    out = {}
    for key, name in PAST_KEYS.items():
        cells = [(history[y].get(code) or {}).get(name) or {"kg": 0, "n": 0} for y in sorted(history)]
        out[key] = [int(c["kg"] / 1000 + 0.5) or None if c["n"] >= MIN_COMPLEXES else None for c in cells] + [air.get(key)]
    return out if any(v is not None for s in out.values() for v in s) else {}


def project(outl: dict, emisiones: dict, mapa: dict, prtr: dict) -> dict:
    """The document from the outlines (`outlines()` result), emisiones.json, mapa_municipios.json and the prtr interim."""
    prov = {p["code"]: p for p in mapa["provinces"]}
    emi = emisiones["provincias"]
    rows = []
    for code in sorted(prov):
        row = {k: prov[code].get(k) for k in PROVINCE_KEYS}
        rings = outl[code]
        x, y = label_point(rings)
        row.update(x=x, y=y, d=path_d(rings))
        e = emi.get(code)
        if e:
            for k in ("c", "r"):
                if k in e:
                    row[k] = e[k]
            air = {k: e["air"][k] for k in AIR_KEYS if k in (e.get("air") or {})}
            if air:
                row["air"] = air
            h = series(code, air, prtr["history"])
            if h:
                row["h"] = h
            g = farm_count(prtr["provinces"][code])
            if g is not None:
                row["g"] = g
        rows.append(row)
    return {"meta": {"attribution": emisiones["meta"]["attribution"], "boundaries": NOTICE,
                     "min_complexes": emisiones["meta"]["min_complexes"]},
            "year": emisiones["year"], "years": [*(int(y) for y in sorted(prtr["history"])), emisiones["year"]], "w": mapa["shapes"]["w"], "h": mapa["shapes"]["h"], "farms": farm_totals(prtr["nation"]),
            "water": water_totals(prtr["water_direct"]), "provinces": rows}


def build() -> None:
    web = WEB_DATA
    pj = json.loads((web / "projection.json").read_text(encoding="utf-8"))
    proj = MapProjection(pj["min_x"], pj["max_y"], pj["margin"])
    mapa = json.loads((web / "mapa_municipios.json").read_text(encoding="utf-8"))
    emisiones = json.loads((web / "emisiones.json").read_text(encoding="utf-8"))
    fw = mapa["shapes"]["from_world"]

    def to_map(ring):  # the very affine of the municipal shapes: x * s + dx
        return [(x * fw["s"] + fw["dx"], y * fw["s"] + fw["dy"]) for x, y in proj.project_ring(ring)]

    by_prov: dict[str, list] = defaultdict(list)
    for g in load_interim("gisco_lau")["municipalities"]:
        by_prov[g["province"]].append([[tuple(p) for p in r] for r in g["rings"]])
    outl = outlines(by_prov, to_map)
    doc = project(outl, emisiones, mapa, load_interim("prtr"))
    size = len(json.dumps(doc, separators=(",", ":")).encode())
    if size > MAX_BYTES:
        raise RuntimeError(f"provincias.json is {size / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
    write_web("provincias.json", doc)
    print(f"    provincias: {len(doc['provinces'])} provinces, {sum(len(v) for v in outl.values())} rings")


# ---------------------------------------------------------------- checks

def path_area(d: str) -> float:
    """Area of a path whose rings do not cross: outer rings minus holes."""
    rings = [_numbers(part) for part in d.split("Z") if part.strip()]
    rings = [r for r in rings if len(r) >= 3]
    return sum(-ring_area(r) if hole else ring_area(r) for r, hole in zip(rings, hole_flags(rings)))


def _numbers(d: str) -> list[tuple[int, int]]:
    import re
    n = list(map(int, re.findall(r"-?\d+", d)))
    return list(zip(n[0::2], n[1::2]))


def check(web_dir) -> list[tuple[str, str]]:
    web = Path(web_dir)
    path = web / "provincias.json"
    if not path.exists():
        return [("NOTE", "provincias.json not built")]
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        emisiones = json.loads((web / "emisiones.json").read_text(encoding="utf-8"))
        mapa = json.loads((web / "mapa_municipios.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [("FAIL", f"provincias.json cannot be checked: {e}")]
    return check_doc(doc, emisiones, mapa, size=path.stat().st_size)


def check_doc(doc: dict, emisiones: dict, mapa: dict, size: int | None = None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []

    def add(ok: bool, msg: str) -> None:
        out.append(("PASS" if ok else "FAIL", msg))

    rows = doc.get("provinces") or []
    codes = [r.get("code") for r in rows]
    add(len(rows) == N_PROVINCES and codes == sorted(codes) and len(set(codes)) == N_PROVINCES,
        f"provincias.json has {len(rows)} provinces, ordered by code")
    meta = doc.get("meta") or {}
    add(meta.get("attribution") == emisiones["meta"]["attribution"] and meta.get("min_complexes") == emisiones["meta"]["min_complexes"]
        and doc.get("year") == emisiones["year"], "provincias.json: attribution, min_complexes and year are those of emisiones.json")
    add("no comercial" in (meta.get("boundaries") or "") and "EuroGeographics" in (meta.get("boundaries") or ""),
        "provincias.json: the GISCO boundaries notice (EuroGeographics, non-commercial) is there")
    shapes = mapa["shapes"]
    add((doc.get("w"), doc.get("h")) == (shapes["w"], shapes["h"]), f"provincias.json frame {doc.get('w')}x{doc.get('h')} is that of mapa_municipios.json")
    prov = {p["code"]: p for p in mapa["provinces"]}
    bad = [r.get("code") for r in rows if any(r.get(k) != prov.get(r.get("code"), {}).get(k) for k in PROVINCE_KEYS)]
    add(not bad and set(codes) == set(prov), f"provincias.json: name, ccaa_name and population as in mapa_municipios.json (differ: {bad[:3]})")
    bad = []
    for r in rows:
        e = (emisiones["provincias"].get(r.get("code")) or {})
        want = {k: e[k] for k in ("c", "r") if k in e}
        air = {k: e["air"][k] for k in AIR_KEYS if k in (e.get("air") or {})}
        if air:
            want["air"] = air
        have = {k: r[k] for k in ("c", "r", "air") if k in r}
        if have != want:
            bad.append(r.get("code"))
    add(not bad, f"provincias.json: c, r and air equal emisiones.json (4 pollutants, absent where absent) (differ: {bad[:3]})")
    years = doc.get("years") or []
    bad = [r["code"] for r in rows if set(r.get("h") or PAST_KEYS) != set(PAST_KEYS) or any(
        len(s) != len(years) or s[-1] != (r.get("air") or {}).get(k) or any(v is not None and v <= 0 for v in s) for k, s in (r.get("h") or {}).items())]
    whole = sum(all(v is not None for v in r["h"]["co2"]) for r in rows if "h" in r and not bad)
    add(len(years) > 1 and years == list(range(years[0], doc.get("year", 0) + 1)) and not bad,
        f"provincias.json: CO2 and NOx of every year {years[:1]}-{years[-1:]}, the last one equal to air ({whole} provinces with CO2 every year; bad: {bad[:3]})")
    farms = doc.get("farms") or {}
    add(farms.get("n", 0) > 0 and farms["n"] == sum(farms.get(k, 0) for k in FARM_KINDS) and farms.get("c") == emisiones["nation"]["c"] and farms["n"] <= farms["c"],
        f"provincias.json: {farms.get('n')} farms of {farms.get('c')} complexes, the sum of their kinds")
    bad = [r["code"] for r in rows if "g" in r and not ("c" in r and all(n == 0 or n >= MIN_COMPLEXES for n in (r["g"], r["c"] - r["g"])))]
    left = farms.get("n", 0) - sum(r.get("g", 0) for r in rows)
    add(not bad and (left == 0 or left >= MIN_COMPLEXES), f"provincias.json: no farm count shows 1 or 2 complexes, nor a subtraction (bad: {bad[:3]}; farms outside the counts: {left})")
    water = doc.get("water") or {}
    ok = set(water) == {"n", "p"} and all(set(x) == {"c", "t", *WATER_WHO} and x["c"] >= MIN_COMPLEXES and abs(x["t"] - sum(sum(x[k]) for k in WATER_WHO)) <= 3 and all(len(x[k]) == 2 and min(x[k]) > 0 for k in WATER_WHO) for x in water.values())
    add(ok and all(sum(x["edar"]) > sum(x["fish"]) + sum(x["rest"]) for x in water.values()),
        "provincias.json: nitrogen and phosphorus to water, three origins to sea and rivers, most of it from urban treatment plants (the page says so)")
    w, h = doc.get("w") or 0, doc.get("h") or 0
    bad = []
    for r in rows:
        nums = _numbers(r.get("d") or "")
        ok = len(nums) >= 3 and all(0 <= x <= w and 0 <= y <= h for x, y in nums)
        ok = ok and isinstance(r.get("x"), int) and isinstance(r.get("y"), int) and 0 <= r["x"] <= w and 0 <= r["y"] <= h
        if not ok:
            bad.append(r.get("code"))
    add(not bad, f"provincias.json: every province has an outline and a point inside {w}x{h} (bad: {bad[:3]})")
    bad = []
    for r in rows:
        pts = _numbers(r.get("d") or "")
        first = (r.get("d") or "").split("Z")[0]
        if not first or not inside((r["x"], r["y"]), _numbers(first)):
            bad.append(r.get("code"))
    add(not bad, f"provincias.json: the point x, y lies in the first ring of its province (bad: {bad[:3]})")
    munis: dict = defaultdict(float)
    for m in mapa["munis"]["rows"]:
        munis[m[2]] += path_area(shapes["munis"].get(m[0]) or "")
    bad = [f"{r['code']} {path_area(r['d']) / munis[r['code']] - 1:+.1%}" for r in rows
           if r.get("code") not in TINY and munis.get(r.get("code")) and abs(path_area(r["d"]) / munis[r["code"]] - 1) > AREA_TOLERANCE]
    add(not bad, f"provincias.json: the area of each outline is that of its municipalities within {AREA_TOLERANCE:.0%} (off: {bad[:3]})")
    if size is not None:
        add(size <= MAX_BYTES, f"provincias.json is {size / 1e3:.0f} kB (limit {MAX_BYTES / 1e3:.0f} kB)")
    return out
