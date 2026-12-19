"""Writes into web/index.html the part of the report's first screen that comes from data/informe.json: the eyebrow
(how many municipalities) and the six KPI cards. With them in the HTML the report paints with the page, not after the
module and informe.json (PageSpeed mobile: LCP 2.4 s waited for that). The rest of the report (views, credits,
comunidades, the map) is below the first screen and stays in informe.js.

The markup is the one kpis() in web/informe/informe.js writes, character for character: informe.js compares and leaves
it in place when it is the same, and rewrites it when the HTML is older than the data. The numbers are formatted as
Intl.NumberFormat('es-ES') does (grouping always, round half away from zero on the shortest decimal of the double);
tests/test_informe_page.py checks both against node.

Run by pipeline/build/informe.py after it writes informe.json, so a data rebuild cannot leave the page behind.

    python tools/prerender_informe.py          # write web/index.html
    python tools/prerender_informe.py --check  # exit 1 if web/index.html is not what this tool writes
"""

from __future__ import annotations

import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
INDEX = WEB / "index.html"

# A copy of KPI_SUB in web/informe/informe.js (the test compares them).
KPI_SUB = {"population": "Censo anual, 2026", "municipalities": "17 comunidades, Ceuta y Melilla",
           "income": "neta por persona, 2024", "age_mean": "Atlas de renta, 2024", "elderly": "de la población, 2024",
           "unemployment": "de 15 a 64 años, octubre de 2026"}
UNEMPLOYMENT_LABEL = "Paro registrado (SEPE, no la tasa de la EPA)"

EYEBROW = re.compile(r'(<p class="eyebrow" id="eyebrow">)(.*?)(</p>)', re.S)
KPIS = re.compile(r'(<ul class="kpis" id="kpis">)(.*?)(</ul>)', re.S)


def num(v: float, d: int) -> str:
    """Intl.NumberFormat('es-ES', {minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: 'always'})."""
    q = Decimal(repr(v)).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)  # Intl rounds the shortest decimal of the double (49.65 -> 49,7), as repr() writes it
    s = f"{abs(q):,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return ("-" if q < 0 else "") + s


def esc(s: str) -> str:
    return re.sub(r'[&<>"]', lambda m: {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[m.group(0)], str(s))


def kpi_value(k: dict) -> str:
    v, unit = k["value"], k.get("unit") or ""
    if k["key"] == "population":
        return num(v / 1e6, 1) + " M"
    if k["key"] == "municipalities":
        return num(v, 0)
    if unit == "€":
        return num(v, 0) + " €"
    if unit == "años":
        return num(v, 1) + " años"
    if unit.startswith("%"):
        return num(v, 1) + " %"
    return num(v, 1)


def eyebrow(informe: dict) -> str:
    n = next(k["value"] for k in informe["kpis"] if k["key"] == "municipalities")
    return f"Informe de España · {num(n, 0)} municipios"


def kpis(informe: dict) -> str:
    return "".join(
        f'<li><span class="k-l">{esc(UNEMPLOYMENT_LABEL if k["key"] == "unemployment" else k["label"])}</span>'
        f'<span class="k-v">{esc(kpi_value(k))}</span><span class="k-s">{esc(KPI_SUB.get(k["key"]) or k.get("unit") or "")}</span></li>'
        for k in informe["kpis"])


def render(page: str, informe: dict) -> str:
    for rx, body in ((EYEBROW, esc(eyebrow(informe))), (KPIS, kpis(informe))):
        if len(rx.findall(page)) != 1:
            raise RuntimeError(f"web/index.html: expected one {rx.pattern[:40]}...")
        page = rx.sub(lambda m: m.group(1) + body + m.group(3), page)
    return page


def main(argv: list[str]) -> int:
    informe = json.loads((WEB / "data" / "informe.json").read_text(encoding="utf-8"))
    page = INDEX.read_text(encoding="utf-8")
    out = render(page, informe)
    if "--check" in argv:
        if out != page:
            print("web/index.html: the KPIs are not those of data/informe.json; run python tools/prerender_informe.py")
            return 1
        return 0
    if out != page:
        INDEX.write_text(out, encoding="utf-8")
        print("    → web/index.html: eyebrow and KPIs from informe.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
