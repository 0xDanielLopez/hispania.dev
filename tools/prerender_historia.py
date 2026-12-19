"""Writes into web/historia.html the head of the page that comes from data/historia.json: the eyebrow, the lede and the five
KPI cards. With them in the HTML the head paints with the page; the map, the lineages and the milestones need three JSON files
(one of 1 MB) and appear below it when they arrive (PageSpeed mobile: LCP 7.7 s waited for all of them).

The markup is the one init() and kpisHtml() in web/historia/historia.js write, character for character: historia.js leaves it in
place when it is the same and rewrites it when the HTML is older than the data. Numbers as Intl.NumberFormat('es-ES') writes
them by default (no group separator under 10.000); tests/test_historia_page.py checks both against node.

Run by pipeline/build/historia.py after it writes historia.json, so a data rebuild cannot leave the page behind.

    python tools/prerender_historia.py          # write web/historia.html
    python tools/prerender_historia.py --check  # exit 1 if web/historia.html is not what this tool writes
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
PAGE = WEB / "historia.html"

EYEBROW = re.compile(r'(<p class="eyebrow" id="eyebrow">)(.*?)(</p>)', re.S)
LEDE = re.compile(r'(<p class="lede" id="lede">)(.*?)(</p>)', re.S)
KPIS = re.compile(r'(<ul class="kpis" id="kpis">)(.*?)(</ul>)', re.S)


def esc(s) -> str:
    return re.sub(r'[&<>"]', lambda m: {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[m.group(0)], "" if s is None else str(s))


def n0(v: int) -> str:
    """Intl.NumberFormat('es-ES').format for integers: grouping only from 10.000 (minimum grouping digits 2)."""
    s = str(abs(int(v)))
    if len(s) >= 5:
        s = f"{int(s):,}".replace(",", ".")
    return ("-" if v < 0 else "") + s


def eyebrow(h: dict) -> str:
    return f"Historia · {len(h['cortes'])} cortes"


def lede(h: dict) -> str:
    c = h["cortes"]
    return (f"La península a través de {len(c)} cortes, de {c[0]['label']} a hoy: qué reinos y territorios dibuja cada momento, "
            "qué cambió respecto al anterior y qué hitos lo explican. Los límites son aproximados.")


def kpis(h: dict) -> str:
    c = h["cortes"]
    ne = sum(len(x["entidades"]) for x in c)
    nl = len([k for k in h["linajes"] if k != "otros"])
    k = lambda l, v, s: f'<li><span class="k-l">{l}</span><span class="k-v">{esc(v)}</span><span class="k-s">{esc(s)}</span></li>'
    return (k("Cortes", len(c), "de " + c[0]["label"] + " a hoy") + k("Entidades dibujadas", n0(ne), "sumadas en todos los cortes")
            + k("Linajes", nl, "más «otros»") + k("Hitos", len(h["hitos"]), "fechas clave con su texto")
            + k("Primer corte", c[0]["label"], c[0]["titulo"]))


def render(page: str, h: dict) -> str:
    for rx, body in ((EYEBROW, esc(eyebrow(h))), (LEDE, esc(lede(h))), (KPIS, kpis(h))):
        if len(rx.findall(page)) != 1:
            raise RuntimeError(f"web/historia.html: expected one {rx.pattern[:40]}...")
        page = rx.sub(lambda m: m.group(1) + body + m.group(3), page)
    return page


def main(argv: list[str]) -> int:
    h = json.loads((WEB / "data" / "historia.json").read_text(encoding="utf-8"))
    page = PAGE.read_text(encoding="utf-8")
    out = render(page, h)
    if "--check" in argv:
        if out != page:
            print("web/historia.html: the head is not that of data/historia.json; run python tools/prerender_historia.py")
            return 1
        return 0
    if out != page:
        PAGE.write_text(out, encoding="utf-8")
        print("    → web/historia.html: eyebrow, lede and KPIs from historia.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
