"""ficha/<pp>.json (pipeline/build/ficha.py): the first screen of the municipality page, one file per province, so the head and the
strip paint before simple.json. The strip drawn from a shard must be the same HTML as the strip drawn from the full files."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pipeline.build import ficha as F

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
JS = (WEB / "simple" / "simple.js").read_text(encoding="utf-8")
HTML = (WEB / "municipio.html").read_text(encoding="utf-8")


def simple_doc():
    cols = ["code", "name", "province", "ccaa", "population", "income"]
    return {"meta": {"unemployment_month": "2026-10"}, "indicators": [{"key": "income", "label": "Renta", "format": "eur"}],
            "munis": {"cols": cols, "rows": [["41091", "Sevilla", "41", "01", 686741, 15000], ["41001", "Aguadulce", "41", "01", 2000, 12000],
                                            ["08019", "Barcelona", "08", "09", 1700000, 21000]]},
            "provinces": [{"code": "41", "name": "Sevilla", "ccaa_name": "Andalucía"}, {"code": "08", "name": "Barcelona", "ccaa_name": "Cataluña"}],
            "series": {"years": [2015, 2024], "munis": {"41091": [11000, 15000], "08019": [17000, 21000]}}}


def series_doc():
    return {"keys": ["age_mean"], "years": [2015, 2024], "munis": {"41091": [[40.1, 42.5]], "41001": [[41.0, 43.0]], "08019": [[43.0, 44.1]]}}


class Build(unittest.TestCase):
    def test_docs(self):
        docs = F.build_docs(simple_doc(), series_doc())
        self.assertEqual(sorted(docs), ["08", "41"])
        s = docs["41"]
        self.assertEqual([r[0] for r in s["rows"]], ["41091", "41001"])
        self.assertEqual(s["province"]["name"], "Sevilla")
        self.assertEqual(s["series"], {"years": [2015, 2024], "munis": {"41091": [11000, 15000]}})  # no income series: not invented
        self.assertEqual(s["ser"]["munis"], {"41091": [[40.1, 42.5]], "41001": [[41.0, 43.0]]})
        self.assertEqual(s["cols"], simple_doc()["munis"]["cols"])
        bad = simple_doc()
        bad["munis"]["rows"][0][2] = "08"
        with self.assertRaises(ValueError):
            F.build_docs(bad, series_doc())

    def test_check_finds_stale_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "simple.json").write_text(json.dumps(simple_doc()), encoding="utf-8")
            (t / "simple_series.json").write_text(json.dumps(series_doc()), encoding="utf-8")
            (t / "ficha").mkdir()
            for p, d in F.build_docs(simple_doc(), series_doc()).items():
                (t / "ficha" / f"{p}.json").write_text(json.dumps(d), encoding="utf-8")
            res = F.check(t)
            self.assertTrue([1 for lvl, m in res if lvl == "PASS" and "equal to simple.json" in m], res)
            self.assertTrue([1 for lvl, m in res if lvl == "FAIL" and "province files" in m])  # 2 of the 52
            s = simple_doc(); s["munis"]["rows"][0][5] = 15001
            (t / "simple.json").write_text(json.dumps(s), encoding="utf-8")
            self.assertTrue([1 for lvl, m in F.check(t) if lvl == "FAIL" and "rebuild ficha" in m])

    def test_real_files(self):
        res = F.check(WEB / "data")
        self.assertFalse([m for lvl, m in res if lvl == "FAIL"], res)
        self.assertEqual(len(F.PRODUCES), 52)


SCRIPT = """
import fs from 'node:fs';
import { changesHTML } from %s;
const [, simpleF, seriesF, moreF, dir] = process.argv;
const D = JSON.parse(fs.readFileSync(simpleF, 'utf8')), SER = JSON.parse(fs.readFileSync(seriesF, 'utf8')), MORE = JSON.parse(fs.readFileSync(moreF, 'utf8'));
const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0, useGrouping: 'always' });
const NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const mk = (indicators, cols) => { const IND_BY = {}, COL = {}; indicators.forEach((i) => (IND_BY[i.key] = i)); cols.forEach((c, i) => (COL[c] = i));
  return { IND_BY, COL, fmt: (v, k) => (v == null ? 'sin dato' : NF1.format(v) + (IND_BY[k] ? IND_BY[k].format : '')) }; };
const out = {};
for (const code of ['41091', '28079', '08019', '03068', '50275', '09001', '52001']) {
  const full = mk(D.indicators, D.munis.cols), row = D.munis.rows.find((r) => r[0] === code);
  const sh = JSON.parse(fs.readFileSync(dir + '/' + code.slice(0, 2) + '.json', 'utf8')), srow = sh.rows.find((r) => r[0] === code);
  const early = mk(sh.indicators, sh.cols);
  for (const M of [{}, MORE]) {
    const a = changesHTML({ D, IND_BY: full.IND_BY, COL: full.COL, SER, MORE: M, fmt: full.fmt, NF0, NF1, esc }, code, row, row[1]);
    const b = changesHTML({ D: { meta: sh.meta, series: sh.series }, IND_BY: early.IND_BY, COL: early.COL, SER: sh.ser, MORE: M, fmt: early.fmt, NF0, NF1, esc }, code, srow, srow[1]);
    out[code + (M === MORE ? '+more' : '')] = { same: a === b, n: (a.match(/<li>/g) || []).length };
  }
}
console.log(JSON.stringify(out));
""" % json.dumps((WEB / "simple" / "cambios.js").as_uri())


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Strip(unittest.TestCase):
    def test_strip_from_shard_equals_strip_from_full_files(self):
        r = subprocess.run(["node", "--input-type=module", "-e", SCRIPT, str(WEB / "data" / "simple.json"), str(WEB / "data" / "simple_series.json"),
                            str(WEB / "data" / "simple_more.json"), str(WEB / "data" / "ficha")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(len(out), 14)
        for k, v in out.items():
            self.assertTrue(v["same"], k)
        self.assertGreaterEqual(out["41091"]["n"], 5)  # the five changes, at once (no "Cargando" line)


class Wiring(unittest.TestCase):
    def test_preload_matches_the_data_version(self):
        d = re.search(r'simple/simple\.js\?v=\d+&d=(\d+)"', HTML).group(1)
        m = re.search(r'l\.href = "data/ficha/" \+ m\[1\]\.slice\(0, 2\) \+ "\.json\?v=(\d+)"', HTML)
        self.assertIsNotNone(m, "municipio.html preloads data/ficha/<pp>.json from the hash")
        self.assertEqual(m.group(1), d, "the preload must be the same URL simple.js fetches (dataURL adds v=d)")
        self.assertLess(HTML.index('data/ficha/'), HTML.index('simple/simple.js?v='))
        self.assertIn("simple/simple.js?v=51&d=65", HTML)

    def test_modulepreload_matches_the_imports(self):
        imports = set()
        for f in ("simple/simple.js", "shell/shell.js"):
            base = f.split("/")[0]
            for spec in re.findall(r"^import .* from '([^']+)';", (WEB / f).read_text(encoding="utf-8"), re.M):
                parts = (base + "/" + spec).split("/")
                out = []
                for x in parts:
                    if x == "..":
                        out.pop()
                    elif x != ".":
                        out.append(x)
                imports.add("/".join(out))
        pre = re.findall(r'<link rel="modulepreload" href="([^"]+)">', HTML)
        self.assertEqual(len(pre), 3)
        for href in pre:
            self.assertIn(href, imports, "a modulepreload that no import asks for is a second download")

    def test_card_work_is_spread_and_simple_json_waits_for_the_early_paint(self):
        # PageSpeed mobile 92-95: the LCP simulation chained simple.json (asked for before the early paint) and the card was one long task
        self.assertLess(JS.index("await Promise.race([early, new Promise((ok) => setTimeout(ok, 2000))]);"),
                        JS.index("const res = await fetch(dataURL('../data/simple.json'));"))
        self.assertIn("return painted();", JS)
        self.assertIn("document.fonts.load('400 1em Geist')", JS)  # the early head is painted with the text font, not swapped after
        self.assertIn("po.observe({ type: 'largest-contentful-paint' });", JS)  # after the frame is shown, not in requestAnimationFrame
        # later fills of the strip keep the lines that do not change (a repaint of the same lines was a new, later LCP)
        self.assertIn("morph(el, changesInner(changesCtx(code), code, row, name));", JS)
        self.assertIn("if (!n.isEqualNode(old[i])) old[i].replaceWith(n);", JS)
        self.assertLess(JS.index("await warm(); buildSearchIndex();"), JS.index("  route();\n  // simple_more.json"))
        self.assertNotIn("  prepareGeometry(); buildSearchIndex();", JS)
        # the map of "Dónde está" is made when its block nears the screen, in a box that already has the map's proportions
        self.assertIn("l.style.height = Math.round(l.clientWidth * SH / SW) + 'px';", JS)  # the height resize() gives the map
        self.assertIn("wrap.style.height = h + 'px';", JS)
        self.assertIn("const h = Math.round(w * SH / SW)", JS)
        # files that came during warm() fill the card right after route()
        self.assertIn("if (current) { if (moreLoaded && current.fillMore) current.fillMore(); else if (SER !== undefined && current.fillSeries) current.fillSeries(); }", JS)
        self.assertNotIn("const map = createMap($('loc')", JS)
        self.assertIn("io.disconnect(); askFacts(); drawMap();", JS)
        self.assertIn("if (map) map.destroy();", JS)

    def test_simple_js(self):
        self.assertIn("fetch(dataURL('../data/ficha/' + pp + '.json'))", JS)
        self.assertLess(JS.index("earlyCard(app);"), JS.index("const res = await fetch(dataURL('../data/simple.json'));"))
        self.assertIn("if (D || bootFailed || code !== h.m || j.idx[code] == null) return;", JS)  # never over a card, nor over the error
        self.assertLess(JS.index("bootFailed = true;"), JS.index("No se han podido cargar los datos. Recarga la página."))
        # simple_series.json failed (SER null) or is on its way (undefined): a card with its shard keeps the shard's series
        self.assertIn("const s = (!D || SER == null) ? shardOf(code) : null;", JS)
        self.assertIn("SER: SER == null && s ? s.ser : SER", JS)
        self.assertIn("if (!h.m || root.dataset.early !== h.m)", JS)  # route() keeps the early head of the same municipality
        self.assertIn("else root.innerHTML = headHTML(code, row, p) + rest;", JS)
        self.assertEqual(JS.count("headHTML("), 3)  # defined once, used by showCard and earlyCard


if __name__ == "__main__":
    unittest.main()
