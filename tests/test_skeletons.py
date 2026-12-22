"""The head of eight pages is in their HTML (first paint without waiting for the script) and must stay what the script writes.

Each of comparar, sueldos, terrorismo, servicios, personajes, gasto-espana, tarjeta and emisiones carries in main#app, from the
first paint, the markup that skeleton() of its script writes before the data arrives. The script skips skeleton() when that
markup is already there, so nothing is destroyed and rebuilt; page() writes the full page as before. This test runs
skeleton() of each script in node (the module with its imports stubbed, no data) and compares what it writes with the HTML,
so the two cannot drift. Run `python tests/test_skeletons.py --write` after changing a skeleton() to rewrite the HTML.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = ["comparar", "sueldos", "terrorismo", "servicios", "personajes", "gasto-espana", "tarjeta", "emisiones"]
INTRO = re.compile(r"<!-- seo:intro:start -->.*?<!-- seo:intro:end -->", re.S)
MAIN = re.compile(r'<main id="app">(.*?)</main>', re.S)

# Runs the module of a page with its imports and the browser stubbed, up to the first write into #app (skeleton()).
HARNESS = r"""
import fs from 'node:fs';
import vm from 'node:vm';
const file = process.argv.at(-1);
let src = fs.readFileSync(file, 'utf8');
src = src.replace(/^import\s+\{([^}]*)\}\s+from\s+'[^']*';?\s*$/gm, 'const {$1} = DEEP;').replace(/^export\s+/gm, '');
src = src.replace(/import\.meta\.url/g, "'https://x.test/web/p/p.js?v=1&d=1'");
const deep = () => new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => '' : deep()), apply: () => deep(), construct: () => deep() });
const writes = [];
const app = { querySelector: () => null, set innerHTML(v) { writes.push(v); }, get innerHTML() { return ''; } };
const document = new Proxy({ hidden: true, getElementById: (id) => (id === 'app' ? app : deep()) }, { get: (t, k) => (k in t ? t[k] : deep()) });
const ctx = { DEEP: deep(), document, window: deep(), location: { hash: '', search: '', href: 'https://x.test/' }, history: deep(), fetch: () => new Promise(() => {}),
  requestAnimationFrame: (f) => setTimeout(f, 0), setTimeout, clearTimeout, URL, URLSearchParams, Intl, console, addEventListener() {}, matchMedia: () => deep(), navigator: {}, localStorage: deep(), getComputedStyle: () => deep() };
vm.createContext(ctx);
try { vm.runInContext(src, ctx, { filename: file }); } catch (e) { console.error(String(e && e.stack || e)); process.exit(2); }
await new Promise((r) => setTimeout(r, 200));
process.stdout.write(JSON.stringify(writes));
"""


def skeleton_of(page: str) -> str:
    out = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(WEB / page / f"{page}.js")],
                         capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError(f"{page}: {out.stderr[-800:]}")
    writes = json.loads(out.stdout)
    if not writes:
        raise RuntimeError(f"{page}: skeleton() wrote nothing into #app")
    return writes[0]


def html_head(page: str) -> str:
    """What main#app holds in the HTML, without the no-JavaScript intro."""
    text = (WEB / f"{page}.html").read_text(encoding="utf-8")
    return INTRO.sub("", MAIN.search(text).group(1)).strip()


def with_intro(page: str, skeleton: str, intro: str) -> str:
    """The skeleton with the intro block after its first </section> (the band): the place tools/seo.py puts it."""
    i = skeleton.index("</section>") + len("</section>")
    return skeleton[:i] + intro + skeleton[i:]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SkeletonTest(unittest.TestCase):
    def test_html_head_is_what_skeleton_writes(self):
        for page in PAGES:
            with self.subTest(page=page):
                self.assertEqual(html_head(page), skeleton_of(page).strip())

    def test_script_skips_skeleton_when_the_html_has_it(self):
        for page in PAGES:
            js = (WEB / page / f"{page}.js").read_text(encoding="utf-8")
            with self.subTest(page=page):
                self.assertRegex(js, r"function skeleton\(\) \{\s*if \(\$\('app'\)\.querySelector\('\.band'\)\) return;")

    def test_single_h1_and_no_endless_loading_without_javascript(self):
        for page in PAGES:
            text = (WEB / f"{page}.html").read_text(encoding="utf-8")
            with self.subTest(page=page):
                self.assertEqual(len(re.findall(r"<h1[ >]", text)), 1)
                self.assertIn("Esta página necesita JavaScript para mostrar los datos.", text)
                # the intro sits after the band; without JS everything after it (and the empty KPIs) is hidden
                self.assertIn("html:not(.sh-js) .seo-intro~*", text)
                self.assertRegex(text, r'</section><!-- seo:intro:start -->')

    def test_height_is_reserved_only_while_the_skeleton_is_there(self):
        for page in PAGES:
            css = (WEB / page / f"{page}.css").read_text(encoding="utf-8")
            with self.subTest(page=page):
                self.assertIn("html.sh-js #app:has(p.loading){min-height:100vh}", css)
                js = (WEB / page / f"{page}.js").read_text(encoding="utf-8")
                # page() replaces all of #app, so the loading paragraph (and the reserved height) goes with it
                self.assertEqual(len(re.findall(r'class="loading"|class="wrap loading"', js)), 1, "only skeleton() writes a loading paragraph")


if __name__ == "__main__":
    if "--write" in sys.argv:
        for p in PAGES:
            f = WEB / f"{p}.html"
            t = f.read_text(encoding="utf-8")
            m = MAIN.search(t)
            intro = INTRO.search(m.group(1))
            body = "\n  " + with_intro(p, skeleton_of(p).strip(), intro.group(0) if intro else "") + "\n"
            f.write_text(t[: m.start(1)] + body + t[m.end(1):], encoding="utf-8")
            print("wrote", p)
    else:
        unittest.main()
