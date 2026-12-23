"""The municipalities with an address of their own, hispania.dev/municipio/<name> (tools/direcciones.py, site/src/, web/simple/simple.js)."""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import direcciones  # noqa: E402

SIMPLE = (ROOT / "web" / "simple" / "simple.js").read_text(encoding="utf-8")
WORKER = (ROOT / "site" / "src" / "index.js").read_text(encoding="utf-8")
PAGE = (ROOT / "web" / "municipio.html").read_text(encoding="utf-8")


def node(body: str):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "t.mjs"
        f.write_text(body, encoding="utf-8")
        return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


class ListTest(unittest.TestCase):
    def test_module_names_and_sitemap_agree(self):
        self.assertEqual(direcciones.problems(), [])

    def test_the_trial_is_70_and_holds_the_big_ones(self):
        slugs = direcciones.read_module()
        self.assertEqual(len(slugs), 70)
        self.assertEqual((slugs["41091"], slugs["28079"], slugs["15030"], slugs["08101"]), ("sevilla", "madrid", "a-coruna", "l-hospitalet-de-llobregat"))

    def test_slug(self):
        self.assertEqual([direcciones.slug(n) for n in ("Donostia / San Sebastián", "L'Hospitalet de Llobregat", "Logroño")], ["donostia-san-sebastian", "l-hospitalet-de-llobregat", "logrono"])


class HomeTest(unittest.TestCase):
    HOME = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    def test_the_front_page_links_to_the_70_and_shows_ten(self):
        block = self.HOME.split("<!-- fichas:start -->")[1].split("<!-- fichas:end -->")[0]
        shown, folded = block.split("<details>")
        slugs = direcciones.read_module()
        self.assertEqual(len(re.findall('<a href="https://hispania.dev/municipio/', shown)), 10)
        self.assertEqual(sorted(re.findall('<a href="https://hispania.dev/municipio/([a-z0-9-]+)">', folded)), sorted(slugs.values()))
        self.assertEqual(folded.count("<h3>"), 17)  # every region but Ceuta and Melilla
        self.assertIn(">San Sebastián</a>", folded)

    def test_the_ten_are_the_biggest(self):
        people = {c: p for c, (_, p) in direcciones.towns().items()}
        self.assertGreater(min(people[c] for c in direcciones.TOP), 0.8 * sorted(people.values())[-10])  # by hand: a small change of order does not matter

    def test_an_empty_list_leaves_no_trace(self):
        self.assertNotIn("municipio/", direcciones.home_text(self.HOME, {}).split("<!-- fichas:start -->")[1].split("<!-- fichas:end -->")[0])
        self.assertNotIn("/municipio/", direcciones.sitemap_text((ROOT / "web" / "sitemap.xml").read_text(encoding="utf-8"), {}))


class WiringTest(unittest.TestCase):
    def test_the_worker_only_runs_for_these_addresses(self):
        conf = json.loads(re.sub(r"^\s*//.*$", "", (ROOT / "site" / "wrangler.jsonc").read_text(encoding="utf-8"), flags=re.M))
        self.assertEqual(conf["assets"]["run_worker_first"], ["/municipio/*"])
        self.assertEqual((conf["main"], conf["assets"]["binding"], conf["assets"]["html_handling"]), ("src/index.js", "ASSETS", "none"))

    def test_every_tag_the_worker_rewrites_is_in_the_page_once(self):
        for tag in ('<html lang="es">', "<head>", "<title>", '<meta name="description"', '<meta property="og:description"', '<meta name="twitter:description"', '<meta property="og:title"',
                    '<meta name="twitter:title"', '<meta property="og:url"', '<link rel="canonical"', '<script type="application/ld+json">', '<a class="skip"', '<div class="wrap seo-intro">'):
            self.assertEqual(PAGE.count(tag), 1, tag)
        self.assertNotIn("<base", PAGE)

    def test_the_page_has_no_bare_hash_link_that_base_would_send_to_the_front_page(self):
        self.assertEqual(re.findall(r'href="(#[^"]*)"', PAGE), ["#app"])  # the Worker rewrites that one
        self.assertNotIn('href="#', SIMPLE)

    def test_the_script_reads_the_municipality_of_the_page(self):
        self.assertIn("m: p.get('m') || PAGE_M", SIMPLE)
        self.assertIn("location.hostname === 'hispania.dev'", SIMPLE)  # the github.io copy has no Worker: it never links to these addresses
        self.assertIn('getAttribute("data-m")', PAGE)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = node(f"""import {{ readFileSync }} from 'node:fs';
import {{ pageOf }} from {json.dumps((ROOT / 'site/src/ficha.js').as_uri())};
import {{ DIR }} from {json.dumps((ROOT / 'web/simple/direcciones.js').as_uri())};
const out = {{}};
for (const c of Object.keys(DIR)) out[c] = pageOf(c, JSON.parse(readFileSync({json.dumps(str(ROOT / 'web/data/ficha'))} + '/' + c.slice(0, 2) + '.json', 'utf8')));
console.log(JSON.stringify(out));""")

    def test_every_page_is_its_own(self):
        self.assertEqual(len(self.got), 70)
        for key in ("url", "title", "description"):
            self.assertEqual(len({p[key] for p in self.got.values()}), 70, key)
        for code, p in self.got.items():
            self.assertNotRegex(p["title"] + p["description"] + p["html"], r"undefined|NaN|null|—", code)
            self.assertLessEqual(len(p["description"]), 260, code)
            self.assertGreaterEqual(p["html"].count("<tr>"), 23, code)  # heading and 24 figures, less those a town lacks (Donostia: rents and pensions)
            self.assertEqual(p["html"].count("<h1>"), 1)
            self.assertEqual(p["html"].count('href="/municipio/'), 69)

    def test_sevilla_says_what_its_data_says(self):
        shard = json.loads((ROOT / "web/data/ficha/41.json").read_text(encoding="utf-8"))
        row = dict(zip(shard["cols"], next(r for r in shard["rows"] if r[0] == "41091")))
        es = lambda n: f"{n:,}".replace(",", ".")
        p = self.got["41091"]
        self.assertEqual(p["url"], "https://hispania.dev/municipio/sevilla")
        self.assertIn(f"{es(row['population'])} habitantes, renta neta media de {es(row['income'])} € por persona", p["description"])
        self.assertIn(f"<td>{es(row['income'])} €</td><td>{es(shard['province']['values']['income'])} €</td><td>INE, Atlas", p["html"])
        ld = json.loads(p["ld"].replace("<\\/", "</"))["@graph"][0]
        self.assertEqual((ld["url"], ld["about"]["name"], ld["about"]["identifier"]["value"]), (p["url"], "Sevilla", "41091"))

    def test_the_mean_of_the_province_follows_the_rule_of_the_card(self):
        data = json.loads((ROOT / "web/data/simple.json").read_text(encoding="utf-8"))
        cols, rows = data["munis"]["cols"], data["munis"]["rows"]
        people = lambda rs: sum(r[cols.index("population")] or 0 for r in rs)
        few = {i["key"] for i in data["indicators"] if people(r for r in rows if r[cols.index(i["key"])] is not None) < 0.9 * people(rows)}
        got = node(f"import {{ NO_PROVINCE }} from {json.dumps((ROOT / 'site/src/ficha.js').as_uri())}; console.log(JSON.stringify([...NO_PROVINCE]));")
        self.assertEqual(set(got), few)
        self.assertRegex(self.got["41091"]["html"], r"Gini\).*?<td>[\d,]+</td><td>[\d,]+ \(mediana\)</td>")

    def test_the_pay_of_the_mayor_stays_in_the_card(self):
        self.assertFalse([c for c, p in self.got.items() if "alcalde" in html.unescape(p["html"]).lower()])

    def test_the_formats_are_those_of_the_card(self):
        fmt = re.search(r"function fmt\(v, key, f\) \{[\s\S]*?\n\}\n", SIMPLE).group(0)
        cases = [[1234.5, "eur", "income"], [43.94, "years", "age_mean"], [2.29, "pct", "growth"], [-2.7, "dec1", "interior_balance"], [3.1, "dec1", "interior_balance"], [4932, "int", "density"], [2.5, "dec1", "household"], [None, "pct", "rent_change"]]
        got = node(f"""import {{ fmt as worker }} from {json.dumps((ROOT / 'site/src/ficha.js').as_uri())};
const NA = 'sin dato', isNum = (v) => v != null && !Number.isNaN(v), IND_BY = {{}};
const NF0 = new Intl.NumberFormat('es-ES', {{ maximumFractionDigits: 0, useGrouping: 'always' }}), NF1 = new Intl.NumberFormat('es-ES', {{ minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' }});
{fmt}
console.log(JSON.stringify({json.dumps(cases)}.map(([v, f, key]) => [worker(v, {{ key, format: f }}), fmt(v, key, f)])));""")
        for w, card in got:
            self.assertEqual(w, card)


if __name__ == "__main__":
    unittest.main()
