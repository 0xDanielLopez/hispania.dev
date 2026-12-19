"""The report page (web/index.html + web/informe/informe.js): redirect block, links, map hash keys, no person names, canonical URL."""
import importlib.util
import json
import re
import shutil
import subprocess
import unittest

from _analytics import is_analytics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
INDEX = (WEB / "index.html").read_text(encoding="utf-8")
JS = (WEB / "informe" / "informe.js").read_text(encoding="utf-8")
SITE = "https://hispania.dev/"
BLOCK = re.compile(r"<!-- app-redirect:start -->.*?<!-- app-redirect:end -->", re.S)


def _redirect_keys() -> set:
    m = re.search(r"var KEYS = \[([^\]]*)\]", BLOCK.search(INDEX).group(0))
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


class InformePageTest(unittest.TestCase):
    def test_redirect_block_first_in_head(self):
        head = INDEX.split("<head>", 1)[1]
        self.assertTrue(re.match(r'\s*<meta charset="utf-8">\s*<!-- app-redirect:start -->', head), "redirect block must open the head")
        self.assertEqual(len(BLOCK.findall(INDEX)), 1)
        self.assertLess(INDEX.index("app-redirect:end"), INDEX.index("<title>"))

    def test_html_links_resolve(self):
        refs = re.findall(r'\b(?:href|src)="([^"]+)"', INDEX)
        self.assertTrue(refs)
        for r in refs:
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./") or is_analytics(r):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"index.html points to a missing file: {r}")

    def test_js_links_resolve(self):
        links = set(re.findall(r"""['"`]((?:\./)?[A-Za-z0-9_/.-]+\.(?:html|json|css|js|png|svg))(?:[?#][^'"`]*)?['"`]""", JS))
        links |= set(re.findall(r"(?<![\w/.])((?:mapa|ciudad|municipio)\.html)", JS))
        self.assertTrue(links)
        for l in links:
            self.assertTrue((WEB / l).is_file() or (WEB / "informe" / l).is_file(), f"informe.js points to a missing file: {l}")

    def test_map_hash_keys_are_redirect_keys(self):
        keys = _redirect_keys()
        found = re.findall(r"mapa\.html#([^'\"`\s>]*)", JS)
        self.assertTrue(found)
        for frag in found:
            frag = re.sub(r"\$\{[^}]*\}", "x", frag)
            for pair in frag.split("&"):
                self.assertIn(pair.split("=")[0], keys, f"mapa.html#{frag}: key not understood by the map")

    def test_no_hash_state_in_the_report(self):
        self.assertIsNone(re.search(r"location\.hash\s*=", JS))
        self.assertIsNone(re.search(r"location\.(?:replace|assign)\(", JS))
        self.assertIsNone(re.search(r"history\.(?:pushState|replaceState)\(", JS))
        self.assertIsNone(re.search(r"""['"`]#\w+=""", JS))

    def test_no_person_names(self):
        data = json.loads((WEB / "data" / "personajes.json").read_text(encoding="utf-8"))
        names = set()
        for rows in data["munis"].values():
            names.update(r[1] for r in rows)
        names = {n for n in names if len(n.split()) >= 2}
        self.assertGreater(len(names), 1000)
        text = INDEX + "\n" + JS
        hits = [n for n in names if re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text)]
        self.assertEqual(hits, [])

    def test_report_does_not_wait_for_simple_json(self):
        self.assertNotIn("Promise.all", JS)
        self.assertIn("Cargando mapa", INDEX)
        self.assertIn('id="map-loading"', INDEX)
        self.assertIn("No se ha podido cargar el mapa", JS)
        self.assertRegex(INDEX, r'<noscript>.*href="mapa\.html".*</noscript>')
        # simple.json (1 MB) is NOT preloaded and is requested only after the report has painted: in parallel it delayed the report (LCP 7.5 s on a phone); informe.json (6 kB) is the one preloaded.
        self.assertNotIn('rel="preload" href="data/simple.json', INDEX)
        self.assertIn('rel="preload" href="data/informe.json', INDEX)
        self.assertIn("afterPaint()", JS)
        self.assertLess(JS.index("afterPaint()"), JS.index("getJSON('../data/simple.json')"))
        self.assertNotIn("const pS", JS)

    def test_first_screen_does_not_move_when_the_report_paints(self):
        # CLS: the footer sat under the one-line loading note and was pushed down when the report appeared; src-mapa is filled in the HTML with the text the default indicator (income) gets, so LCP does not wait for simple.json
        css = (WEB / "informe" / "informe.css").read_text(encoding="utf-8")
        # the report is in the HTML from the first paint (it waited for the module and informe.json: LCP 2.4 s on a phone)
        self.assertIn('<div id="report">', INDEX)
        self.assertIn('<p class="wrap loading" id="loading" hidden>', INDEX)
        self.assertIn("html:not(.sh-js) #top>#report{display:none}", css)
        self.assertNotIn("min-height:100vh", css)
        simple = json.loads((WEB / "data" / "simple.json").read_text(encoding="utf-8"))
        src = next(i for i in simple["indicators"] if i["key"] == "income")["source"]
        self.assertIn('<p class="src" id="src-mapa">' + src + "; límites municipales de GISCO, © EuroGeographics (uso no comercial).</p>", INDEX)

    def test_map_block_holds_its_room_and_reports_failures(self):
        css = (WEB / "informe" / "informe.css").read_text(encoding="utf-8")
        self.assertRegex(INDEX, r'id="mapa" data-wait')
        for sel in ("#mapa[data-wait] #chips", "#mapa[data-wait] #card:empty", "#mapa[data-fail] #card"):
            self.assertIn(sel, css)
        self.assertRegex(css, r"#map-loading\{position:absolute")
        self.assertIn("delete $('mapa').dataset.wait", JS)
        self.assertIn("try { await initMap(s); } catch (e) { mapFail(e); throw e; }", JS)

    def test_phones_show_whole_kpi_subtitles_on_portada_and_sueldos(self):
        css = (WEB / "informe" / "informe.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width:760px){.kfull .kpis:not(.small) .k-s{display:block", css)
        for page in (INDEX, (WEB / "sueldos.html").read_text(encoding="utf-8")):
            self.assertRegex(page, r"<body class=\"kfull( sh)?\">")

    def test_canonical_and_og_url(self):
        self.assertIn(f'<link rel="canonical" href="{SITE}">', INDEX)
        self.assertIn(f'<meta property="og:url" content="{SITE}">', INDEX)


if __name__ == "__main__":
    unittest.main()


class PrerenderedKpisTest(unittest.TestCase):
    """tools/prerender_informe.py writes the eyebrow and the KPIs of web/index.html from data/informe.json."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("prerender_informe", ROOT / "tools" / "prerender_informe.py")
        cls.pre = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.pre)

    def test_index_holds_the_kpis_of_informe_json(self):
        informe = json.loads((WEB / "data" / "informe.json").read_text(encoding="utf-8"))
        self.assertEqual(self.pre.render(INDEX, informe), INDEX, "run python tools/prerender_informe.py")
        self.assertIn('<span class="k-v">' + self.pre.num(next(k["value"] for k in informe["kpis"] if k["key"] == "municipalities"), 0), INDEX)

    def test_kpis_markup_and_subtitles_are_those_of_informe_js(self):
        js = JS
        self.assertIn("if ($('kpis').innerHTML !== html) $('kpis').innerHTML = html;", js)
        self.assertIn("if ($('eyebrow').textContent !== eb) $('eyebrow').textContent = eb;", js)
        self.assertIn("""`<li><span class="k-l">${esc(k.key === 'unemployment' ? '""" + self.pre.UNEMPLOYMENT_LABEL + """' : k.label)}</span><span class="k-v">${esc(f(k))}</span><span class="k-s">${esc(KPI_SUB[k.key] || k.unit)}</span></li>`""", js)
        m = re.search(r"const KPI_SUB = (\{[^}]*\});", js)
        self.assertEqual(json.loads(re.sub(r"(\w+):", r'"\1":', m.group(1)).replace("'", '"')), self.pre.KPI_SUB)

    def test_build_writes_the_kpis(self):
        src = (ROOT / "pipeline" / "build" / "informe.py").read_text(encoding="utf-8")
        self.assertIn('"tools" / "prerender_informe.py"', src)
        self.assertIn("pre.main([])", src)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_numbers_match_intl_in_node(self):
        vals = [0, 0.05, 0.15, 0.25, 1.005, 2.5, 3.5, 44.03, 44.25, 44.35, 20.64, 7.4, 7.45, 15940, 15940.5, 8132, 1234567.5, 49618585 / 1e6, 49.65, 999.95]
        code = ("const f=(d)=>new Intl.NumberFormat('es-ES',{maximumFractionDigits:d,minimumFractionDigits:d,useGrouping:'always'});"
                f"console.log(JSON.stringify({json.dumps(vals)}.map((v)=>[f(0).format(v),f(1).format(v)])));")
        out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, [[self.pre.num(v, 0), self.pre.num(v, 1)] for v in vals])

