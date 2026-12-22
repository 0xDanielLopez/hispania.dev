"""Writes what a reader without JavaScript (AI search crawlers, curl, text extractors) gets from each page.

Two marked blocks, generated from what the page already says (its <title>, meta description and canonical), so they
never drift from it and carry no new wording:
  <!-- seo:ld:start --> ... <!-- seo:ld:end -->        JSON-LD in <head>: WebPage on every page (part of the WebSite
                                                       hispania.dev, declared on the home page) and, on gasto-espana.html,
                                                       the Dataset it shows (from the meta of data/gasto_municipios.json)
  <!-- seo:intro:start --> ... <!-- seo:intro:end -->  in the pages whose <main> only said "Cargando…" (INTRO): the page
                                                       name and its description as plain HTML. The theme script of the
                                                       shell adds class "sh-js" to <html> before the first paint and the
                                                       rule in the ld block hides the intro then, so with JavaScript the
                                                       page looks as before; without it the intro shows and "Cargando…"
                                                       is hidden. The page script replaces all of <main> as before.
                                                       SKELETON pages carry in <main> the head of the page itself (see
                                                       tests/test_skeletons.py): their intro is only the description and
                                                       the no-JavaScript line, placed right after that head (the one h1),
                                                       and without JavaScript the rest of <main> is hidden.
Not <noscript>: text extractors (Mozilla Readability, the one behind WebFetch) drop it; a class rule they do not apply.
Never people or attack detail here: the text is the page's own title and description (tests/test_seo.py).

    python tools/seo.py          # write the blocks (insert the first time, replace after)
    python tools/seo.py --check  # exit 1 if a page is not what this tool writes
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
BASE = "https://hispania.dev/"
SITE_ID = BASE + "#website"
SUFFIX = " | hispania.dev"
MARK = "<!-- seo:%s:%s -->"
# Pages whose <main> had no text but "Cargando…" (18-12-2026); the others already carry static text.
INTRO = [
    "comparar.html", "emisiones.html", "flota.html", "gasto-espana.html", "gasto.html", "municipio.html", "personajes.html",
    "servicios.html", "sueldos.html", "tarjeta.html", "terrorismo.html", "vista3d.html",
]
NOJS = "Esta página necesita JavaScript para mostrar los datos."
OWN_NOSCRIPT = {"flota.html"}  # already says it in its own <noscript> (tests/test_flota_page.py), so no second line
# Pages whose HTML already holds the head of the page (h1, lede, KPI labels) before the script runs: no h1 in their intro
SKELETON = {"comparar.html", "emisiones.html", "gasto-espana.html", "personajes.html", "servicios.html", "sueldos.html", "tarjeta.html", "terrorismo.html"}
SKELETON_CSS = "<style>html.sh-js .seo-intro{display:none}html:not(.sh-js) .seo-intro~*,html:not(.sh-js) #app .kpis{display:none}</style>"
INTRO_CSS = "<style>html.sh-js .seo-intro{display:none}html:not(.sh-js) .seo-intro~.loading{display:none}</style>"


def pages() -> list[str]:
    return sorted(p.name for p in WEB.glob("*.html"))


def head_meta(text: str) -> tuple[str, str, str]:
    """(title, description, canonical) of a page, unescaped."""
    t = re.search(r"<title>(.*?)</title>", text, re.S)
    d = re.search(r'<meta name="description" content="([^"]*)">', text)
    c = re.search(r'<link rel="canonical" href="([^"]*)">', text)
    if not (t and d and c):
        raise SystemExit("page without title, meta description or canonical")
    return html.unescape(t.group(1).strip()), html.unescape(d.group(1)), c.group(1)


def page_name(title: str) -> str:
    return title[: -len(SUFFIX)] if title.endswith(SUFFIX) else title


def dataset_gasto_espana() -> dict:
    """The Dataset behind gasto-espana.html, from the meta of its data file (license and credit of the source)."""
    m = json.loads((WEB / "data" / "gasto_municipios.json").read_text(encoding="utf-8"))["meta"]
    lic = re.search(r"https://\S+", m["license"]).group(0).rstrip(".")
    year = str(m["year"])
    n = "{:,}".format(m["counts"]["municipios"]).replace(",", ".")
    desc = (f"Gasto de {n} ayuntamientos de España en {year}, por municipio y política de gasto: "
            f"{m['magnitud'][0].lower() + m['magnitud'][1:]}; {m['base'][0].lower() + m['base'][1:]}. {m['attribution']}.")
    return {
        "@type": "Dataset",
        "@id": BASE + "gasto-espana.html#dataset",
        "name": f"Gasto de los ayuntamientos de España por política de gasto, {year}",
        "description": desc,
        "url": BASE + "gasto-espana.html",
        "inLanguage": "es",
        "spatialCoverage": {"@type": "Place", "name": "España"},
        "temporalCoverage": year,
        "isBasedOn": m["url"],
        "license": lic,
        "creditText": m["attribution"],
        "isAccessibleForFree": True,
        "distribution": {"@type": "DataDownload", "contentUrl": BASE + "data/gasto_municipios.json",
                         "encodingFormat": "application/json"},
    }


def ld(page: str, text: str) -> dict:
    title, desc, url = head_meta(text)
    webpage = {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": page_name(title),
               "description": desc, "inLanguage": "es", "isPartOf": {"@id": SITE_ID}}
    if page == "gasto-espana.html":
        webpage["mainEntity"] = dataset_gasto_espana()
    graph = [webpage]
    if page == "index.html":
        graph.insert(0, {"@type": "WebSite", "@id": SITE_ID, "name": "hispania.dev", "url": BASE, "inLanguage": "es"})
    else:
        webpage["isPartOf"] = {"@type": "WebSite", "@id": SITE_ID, "name": "hispania.dev", "url": BASE}
    return {"@context": "https://schema.org", "@graph": graph}


def ld_block(page: str, text: str) -> str:
    data = json.dumps(ld(page, text), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    css = (SKELETON_CSS if page in SKELETON else INTRO_CSS) if page in INTRO else ""
    return MARK % ("ld", "start") + '<script type="application/ld+json">' + data + "</script>" + css + MARK % ("ld", "end")


def intro_block(page: str, text: str) -> str:
    title, desc, _ = head_meta(text)
    nojs = "" if page in OWN_NOSCRIPT else "<p>" + NOJS + "</p>"
    h1 = "" if page in SKELETON else "<h1>" + html.escape(page_name(title), quote=False) + "</h1>"
    return (MARK % ("intro", "start") + '<div class="wrap seo-intro">' + h1
            + "<p>" + html.escape(desc, quote=False) + "</p>" + nojs + "</div>" + MARK % ("intro", "end"))


def _replace(text: str, name: str, block: str) -> str | None:
    pat = re.compile(re.escape(MARK % (name, "start")) + r".*?" + re.escape(MARK % (name, "end")), re.S)
    return pat.sub(lambda _m: block, text, count=1) if pat.search(text) else None


def render(page: str, text: str) -> str:
    """The page with its blocks written (inserted the first time, replaced after)."""
    # ld: before the shell head block (or </head> in mapa.html); the old hand-written WebSite line of index.html goes
    t = _replace(text, "ld", ld_block(page, text))
    if t is None:
        text = re.sub(r'\n\s*<script type="application/ld\+json">.*?</script>', "", text, flags=re.S)
        shell_head = "<!-- shell:head:start -->"
        if shell_head in text:
            text = text.replace(shell_head, ld_block(page, text) + "\n  " + shell_head, 1)
        else:
            text = text.replace("</head>", "  " + ld_block(page, text) + "\n</head>", 1)
    else:
        text = t
    if page in INTRO:
        t = _replace(text, "intro", intro_block(page, text))
        if t is None and page in SKELETON:
            m = re.search(r'(<main id="app"[^>]*>.*?</section>)', text, re.S)
            if not m:
                raise SystemExit(f"{page}: <main id=\"app\"> does not start with the head of the page")
            text = text[: m.end(1)] + intro_block(page, text) + text[m.end(1):]
        elif t is None:
            m = re.search(r'(<main id="app"[^>]*>)(\n\s*)?(<p class="[^"]*\bloading\b[^"]*"[^>]*>)', text)
            if not m:
                raise SystemExit(f"{page}: <main id=\"app\"> does not start with the loading line")
            sep = m.group(2) or ""
            text = text[: m.end(1)] + sep + intro_block(page, text) + (sep or "") + text[m.start(3):]
        else:
            text = t
    return text


def main(argv: list[str]) -> int:
    check = "--check" in argv
    bad = []
    for page in pages():
        p = WEB / page
        old = p.read_text(encoding="utf-8")
        new = render(page, old)
        if new != old:
            if check:
                bad.append(page)
            else:
                p.write_text(new, encoding="utf-8")
                print("wrote", page)
    if bad:
        print("seo blocks out of date (run python tools/seo.py):", ", ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
