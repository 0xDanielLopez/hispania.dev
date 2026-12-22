"""The Emisiones por provincia page (web/emisiones.html + web/emisiones/emisiones.js + .css): files, links, data file, listings, texts and the pure parts run in node."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from _analytics import is_analytics

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HTML = (WEB / "emisiones.html").read_text(encoding="utf-8")
JS_PATH = WEB / "emisiones" / "emisiones.js"
JS = JS_PATH.read_text(encoding="utf-8")
CSS = (WEB / "emisiones" / "emisiones.css").read_text(encoding="utf-8")
DATA = json.loads((WEB / "data" / "provincias.json").read_text(encoding="utf-8"))
URL = "https://hispania.dev/emisiones.html"
KEYS = ["co2", "ch4", "nh3", "nox"]


def _strip(url: str) -> str:
    return re.split(r"[?#]", url, maxsplit=1)[0]


def node(code: str):
    out = subprocess.run(["node", "--input-type=module", "-e", f"import * as E from {json.dumps(JS_PATH.as_uri())};\n{code}"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(out.stderr[-800:])
    return json.loads(out.stdout)


class EmisionesPageTest(unittest.TestCase):
    def test_links_and_assets_resolve(self):
        for r in re.findall(r'\b(?:href|src)="([^"]+)"', HTML):
            if r.startswith(("http:", "https:", "data:", "#", "mailto:")) or _strip(r) in ("", "./") or is_analytics(r):
                continue
            self.assertTrue((WEB / _strip(r)).is_file(), f"emisiones.html points to a missing file: {r}")
        nav = re.findall(r'class="tnav".*?</nav>', HTML, flags=re.S)[0]
        for a in re.findall(r'href="#([^"]+)"', nav):
            self.assertIn(f'id="{a}"', JS + HTML, f"nav anchor #{a} has no target")
        self.assertIn('class="skip" href="#mapas"', HTML)

    def test_head_metas_and_listings(self):
        self.assertIn(f'<link rel="canonical" href="{URL}">', HTML)
        self.assertIn(f'<meta property="og:url" content="{URL}">', HTML)
        self.assertNotIn("gasto", re.sub(r"<!-- shell:side:start -->.*?<!-- shell:side:end -->", "", HTML, flags=re.S))
        self.assertIn(f"<loc>{URL}</loc>", (WEB / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn("web/emisiones.html", (ROOT / "README.md").read_text(encoding="utf-8"))
        for page in ("index.html", "mapa.html", "municipio.html"):
            self.assertIn('href="emisiones.html"', (WEB / page).read_text(encoding="utf-8"), page)

    def test_reads_only_provincias_after_the_first_paint(self):
        self.assertEqual(set(re.findall(r"""['"`]((?:\.\./)?data/[A-Za-z0-9_/.-]+\.json)""", JS)), {"../data/provincias.json"})
        self.assertRegex(JS, r"skeleton\(\);\s*await afterPaint\(\);")
        self.assertNotIn('rel="preload" href="data/', HTML)
        self.assertIn('role="alert"', JS)

    def test_every_figure_says_what_it_is(self):
        for t in ("Cada cifra suma 3 o más complejos", "sin cifra no significa cero", "y menos de 3 dieron emisiones al aire", "provincias con cifra. ", "No están el tráfico", "con métodos distintos según la comunidad: compara con cuidado", "no damos su cifra",
                  "no sobre todas las emisiones de España", "el Ministerio no respalda esta página", "D.meta.attribution", "© EuroGeographics (uso no comercial)"):
            self.assertIn(t, JS)
        # the lines on where each pollutant comes from were measured on the files of 2024: measure again before a new year goes out (note above POLL)
        self.assertEqual(DATA["year"], 2024)
        self.assertIn("2024", re.search(r'<meta name="description" content="([^"]*)"', HTML).group(1))

    def test_texts(self):
        for name, t in (("html", HTML), ("js", JS), ("css", CSS)):
            self.assertNotIn("—", t, f"em dash in emisiones {name}")
        self.assertNotRegex((HTML + JS).lower(), r"maqueta|contaminador|culpable|\bpeor\b")
        self.assertNotIn("text-decoration:underline", CSS.replace(" ", ""))

    def test_cantabria_has_no_air_figure_though_more_than_three_complexes_reported(self):
        # the reason on the page is "fewer than 3 gave releases to air", not "few reported": 7 of its 74 complexes did (water)
        rows = {p["code"]: p for p in DATA["provinces"]}
        self.assertGreaterEqual(rows["39"]["r"], 3)
        self.assertNotIn("air", rows["39"])
        self.assertNotIn("solo declararon", JS)

    def test_farms_block(self):
        f = DATA["farms"]
        self.assertGreater(f["n"], f["c"] / 2)  # the heading of the block says "Más de la mitad"
        for t in ("En gris, con menos de 3 granjas", "más de 2.000 plazas para cerdos de cebo, 750 para cerdas o 40.000 para gallinas", "Real Decreto 508/2007", 'id="granjas"', "'menos de 3'"):
            self.assertIn(t, JS)
        self.assertIn('href="#granjas"', HTML)
        self.assertIn(".em-tb .g{display:none}", CSS)  # no room for a sixth column on a phone: the count is in the card of the province
        self.assertIn("de ellos granjas", JS)

    def test_years_only_for_co2_and_nox(self):
        self.assertEqual({tuple(p["h"]) for p in DATA["provinces"] if "h" in p}, {("co2", "nox")})
        for t in ("Sin evolución: las granjas han cambiado su forma de calcularlo.", "Un salto grande suele ser una sola planta", 'class="sh-sr">${c.y}: ${t}', "Falta el año en que declararon menos de 3."):
            self.assertIn(t, JS)
        self.assertRegex(CSS, r"\.em-yr li\.at")  # a finger has no hover

    def test_water_block(self):
        for w in DATA["water"].values():  # "La mayor parte sale de las ciudades, ya depurada"
            self.assertGreater(sum(w["edar"]), 0.5 * sum(sum(w[k]) for k in ("edar", "fish", "rest")))
        for t in ('id="agua"', "No está el abono que llega de los campos de cultivo", "de menos de 100.000 habitantes equivalentes", "para no sumarlo dos veces", "'Al mar'", "'A los ríos'"):
            self.assertIn(t, JS)
        self.assertIn('href="#agua"', HTML)
        self.assertNotIn("water", json.dumps(DATA["provinces"]))  # national only

    def test_keyboard_reaches_what_a_click_on_the_map_does(self):
        self.assertIn('<td><button type="button">', JS)  # every province, in the table
        self.assertIn("aria-pressed", JS)
        self.assertIn("aria-sort", JS)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PurePartsTest(unittest.TestCase):
    def test_model_over_the_real_file(self):
        got = node(f"const D = {json.dumps(DATA['provinces'])}; const M = E.model(D); process.stdout.write(JSON.stringify(Object.fromEntries(E.KEYS.map((k) => [k, {{ sum: M[k].sum, order: M[k].order.map((p) => p.code), bin: M[k].bin, rank: M[k].rank }}]))));")
        self.assertEqual(sorted(got), sorted(KEYS))
        for k in KEYS:
            vals = {p["code"]: p["air"][k] for p in DATA["provinces"] if k in (p.get("air") or {})}
            self.assertEqual(got[k]["sum"], sum(vals.values()))
            self.assertEqual([vals[c] for c in got[k]["order"]], sorted(vals.values(), reverse=True))
            self.assertEqual(got[k]["rank"][got[k]["order"][0]], 1)
            sizes = [sum(1 for b in got[k]["bin"].values() if b == n) for n in range(1, 6)]
            self.assertLessEqual(max(sizes) - min(sizes), 1)
            self.assertEqual(got[k]["bin"][got[k]["order"][0]], 5)
            self.assertEqual(got[k]["bin"][got[k]["order"][-1]], 1)

    def test_farm_model_over_the_real_file(self):
        got = node(f"const D = {json.dumps(DATA['provinces'])}; const F = E.farmModel(D); process.stdout.write(JSON.stringify({{ order: F.order.map((p) => p.code), bin: F.bin, rank: F.rank }}));")
        vals = {p["code"]: p["g"] for p in DATA["provinces"] if p.get("g")}
        self.assertEqual([vals[c] for c in got["order"]], sorted(vals.values(), reverse=True))
        self.assertEqual((got["order"][0], got["rank"][got["order"][0]], got["bin"][got["order"][0]], got["bin"][got["order"][-1]]), ("25", 1, 5, 1))
        self.assertFalse({"07", "33", "39", "51", "52"} & set(got["bin"]))

    def test_formats(self):
        got = node("process.stdout.write(JSON.stringify([E.fmt(10308527), E.fmt(957123), E.fmt(29), E.fmtPc(10081.4), E.fmtPc(83.9), E.fmtPc(2.34), E.fmtPc(0.154), E.fmtPc(0.0001), E.pct(13.32), E.pct(0.01), E.pct(0)]));")
        self.assertEqual(got, ["10,3 mill. t", "957.123 t", "29 t", "10,1 t", "84 kg", "2,3 kg", "154 g", "< 1 g", "13,3 %", "< 0,1 %", "0,0 %"])

    def test_water_model(self):
        got = node(f"process.stdout.write(JSON.stringify(E.waterModel({json.dumps(DATA['water']['n'])})));")
        self.assertEqual(got["t"], 57165)
        self.assertEqual([(k, round(x)) for k, x in got["from"] + got["to"]], [("edar", 81), ("fish", 11), ("rest", 7), ("sea", 67), ("riv", 33)])

    def test_yearly(self):
        got = node("const Y = [2019, 2020, 2021]; process.stdout.write(JSON.stringify([E.yearly([200, null, 50], Y), E.yearly([null, 10, 25], Y), E.yearly([5, 6, null], Y).change, E.yearly([null, null, 4], Y).change, E.yearly([1000, 0, 1], Y).cols[2].pc, E.signed(-42.8), E.signed(155.2), E.signed(0.2)]));")
        self.assertEqual(got[0], {"cols": [{"y": 2019, "v": 200, "pc": 100}, {"y": 2020, "v": None, "pc": 0}, {"y": 2021, "v": 50, "pc": 25}], "from": 2019, "change": -75})
        self.assertEqual((got[1]["from"], got[1]["change"]), (2020, 150))
        self.assertEqual(got[2:], [None, None, 2, "−43 %", "+155 %", "0 %"])

    def test_province_of_the_hash(self):
        got = node("const k = (c) => ['22', '41'].includes(c); process.stdout.write(JSON.stringify(['#p=22', '#m=41091', '#p=99', '#mapas', '', '#m=4109', '#p=41&m=22125'].map((h) => E.hashProvince(h, k))));")
        self.assertEqual(got, ["22", "41", None, None, None, None, "41"])


if __name__ == "__main__":
    unittest.main()
