"""The municipalities whose card has an address of its own, https://hispania.dev/municipio/<name> (trial of 23-12-2026: the 70 with 100,000 people or more).

The other cards live at municipio.html#m=<code>, which a search engine sees as one single page. The Worker of the web (site/src/index.js) answers these addresses with
municipio.html and the figures of that municipality; without it (the github.io copy) they do not exist, so the page links to them only on hispania.dev, and the list of the front page with the whole address.

    python tools/direcciones.py --min 100000   # writes the list again (web/simple/direcciones.js), its names for the Worker, the block of web/sitemap.xml and the list of the front page
    python tools/direcciones.py --check        # exit 1 if a name or the sitemap does not match the list

The list does not follow the census by itself: a town that grows or shrinks keeps its address until someone runs --min again.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
MODULE, SITEMAP = WEB / "simple" / "direcciones.js", WEB / "sitemap.xml"
NAMES = WEB.parent / "site" / "src" / "nombres.js"
BASE = "https://hispania.dev/municipio/"
HEAD = "// Written by tools/direcciones.py: INE code -> name in the address hispania.dev/municipio/<name>. Read by simple.js and by the Worker of the web (site/src).\n"
# The ones the front page shows; the rest are in its <details>. By hand, so that a new census never changes the page by itself.
TOP = ["28079", "08019", "46250", "50297", "41091", "29067", "30030", "07040", "35016", "03014"]
SHORT = {"20069": "San Sebastián"}  # the others go by the first of their two names
INDEX = WEB / "index.html"
HOME = ("  <!-- fichas:start -->\n", "  <!-- fichas:end -->\n")
MARK = ("  <!-- direcciones:start -->\n", "  <!-- direcciones:end -->\n")


def slug(name: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", name.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def towns() -> dict[str, tuple[str, int]]:
    rows = json.loads((WEB / "data" / "mapa_municipios.json").read_text(encoding="utf-8"))["munis"]["rows"]
    return {r[0]: (r[1], r[4] or 0) for r in rows}


def read_module() -> dict[str, str]:
    return dict(re.findall(r"'(\d{5})': '([a-z0-9-]+)'", MODULE.read_text(encoding="utf-8")))


def module_text(slugs: dict[str, str]) -> str:
    return HEAD + "export const DIR = {\n" + "".join(f"  '{c}': '{s}',\n" for c, s in sorted(slugs.items())) + "};\n"


def names_text(slugs: dict[str, str]) -> str:
    all_towns = towns()
    return ("// Written by tools/direcciones.py: the names of the municipalities of web/simple/direcciones.js, for the links between their pages.\nexport const NAMES = "
            + json.dumps({c: all_towns[c][0] for c in sorted(slugs)}, ensure_ascii=False, indent=2) + ";\n")


def sitemap_text(text: str, slugs: dict[str, str]) -> str:
    block = MARK[0] + "".join(f"  <url><loc>{BASE}{s}</loc></url>\n" for _, s in sorted(slugs.items())) + MARK[1]
    if MARK[0] in text:
        return re.sub(re.escape(MARK[0]) + r"[\s\S]*?" + re.escape(MARK[1]), lambda _: block, text)
    return text.replace("</urlset>", block + "</urlset>")


def home_block(slugs: dict[str, str]) -> str:
    """The section "La ficha de tu ciudad" of the front page (Daniel's choice of 23-12-2026, variant B: ten towns and the 70 folded, by region)."""
    if not slugs:
        return ""
    data = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
    region = {p["code"]: p["ccaa_name"] for p in data["provinces"]}
    all_towns = towns()
    name = {c: SHORT.get(c, all_towns[c][0].split(" / ")[0]) for c in slugs}
    link = lambda c: f'<a href="{BASE}{slugs[c]}">{html.escape(name[c])}</a>'
    by: dict[str, list[str]] = {}
    for c in sorted(slugs, key=lambda c: slug(name[c])):
        by.setdefault(region[c[:2]], []).append(c)
    groups = "".join(f'<div class="fl-g"><h3>{html.escape(k)}</h3><p>{", ".join(map(link, by[k]))}</p></div>' for k in sorted(by, key=slug))
    return f"""  <section class="blk fl" id="fichas" aria-labelledby="h-fichas">
    <div class="wrap">
      <p class="eyebrow">Fichas</p><h2 id="h-fichas">La ficha de tu ciudad</h2>
      <p class="cap">Renta, edad, paro, vivienda y servicios de cada municipio. Las más grandes:</p>
      <div class="fl-t">{"".join(link(c) for c in TOP if c in slugs)}</div>
      <details><summary>Ver las {len(slugs)} ciudades de 100.000 habitantes o más</summary><div class="fl-c">{groups}</div></details>
    </div>
  </section>
"""


def home_text(text: str, slugs: dict[str, str]) -> str:
    if text.count(HOME[0]) != 1 or text.count(HOME[1]) != 1:
        raise SystemExit("web/index.html has lost its marks fichas:start and fichas:end")
    return re.sub(re.escape(HOME[0]) + r"[\s\S]*?" + re.escape(HOME[1]), lambda _: HOME[0] + home_block(slugs) + HOME[1], text)


def problems() -> list[str]:
    slugs, all_towns = read_module(), towns()
    out = [f"{c}: {s!r} is not {slug(all_towns[c][0])!r}" if c in all_towns else f"{c}: not a municipality" for c, s in slugs.items() if c not in all_towns or slug(all_towns[c][0]) != s]
    if len(set(slugs.values())) != len(slugs):
        out.append("two municipalities share an address")
    if not out and NAMES.read_text(encoding="utf-8") != names_text(slugs):
        out.append("site/src/nombres.js does not match the module")
    text = SITEMAP.read_text(encoding="utf-8")
    if sitemap_text(text, slugs) != text:
        out.append("web/sitemap.xml does not list the addresses of the module")
    text = INDEX.read_text(encoding="utf-8")
    if not out and home_text(text, slugs) != text:
        out.append("web/index.html does not have the list of the module")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.min:
        slugs = {c: slug(n) for c, (n, people) in towns().items() if people >= a.min}
        MODULE.write_text(module_text(slugs), encoding="utf-8")
        NAMES.write_text(names_text(slugs), encoding="utf-8")
        SITEMAP.write_text(sitemap_text(SITEMAP.read_text(encoding="utf-8"), slugs), encoding="utf-8")
        INDEX.write_text(home_text(INDEX.read_text(encoding="utf-8"), slugs), encoding="utf-8")
        print(f"{len(slugs)} addresses")
    bad = problems()
    print("\n".join(bad) or "direcciones: OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
