"""mapa.html shell: self-hosted Geist and Lucide with their licences, the dark theme layer with its no-flash script, and a sidebar that only links to pages that exist."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "mapa.html").read_text(encoding="utf-8")
CSS = (WEB / "home" / "home.css").read_text(encoding="utf-8")
JS = (WEB / "home" / "home.js").read_text(encoding="utf-8")


class MapaShellTest(unittest.TestCase):
    def test_font_and_icons_ship_with_their_licences(self):
        self.assertTrue((WEB / "fonts/geist/Geist-Variable.woff2").is_file())
        self.assertIn("SIL Open Font License", (WEB / "fonts/geist/OFL.txt").read_text(encoding="utf-8"))
        self.assertIn("ISC License", (WEB / "icons/LICENSE").read_text(encoding="utf-8"))
        self.assertIn("font-display:swap", CSS)

    def test_every_icon_used_is_in_the_sprite(self):
        sprite = (WEB / "icons/lucide-sprite.svg").read_text(encoding="utf-8")
        used = set(re.findall(r"lucide-sprite\.svg\?v=\d+#(i-[a-z0-9-]+)", HTML))
        self.assertTrue(used)
        for i in used:
            self.assertIn('id="%s"' % i, sprite)

    def test_theme_script_runs_before_the_stylesheet(self):
        a, b = HTML.index('localStorage.getItem("theme")'), HTML.index('rel="stylesheet"')
        self.assertLess(a, b)
        self.assertIn('html[data-theme="dark"]{', CSS)
        for tok in ("--bg:#101214", "--surface:#181b1e", "--accent:#2cc4b0", "--sea:#0c1416", "--nodata:#3a3f44", "--seq-1:#163a36", "--seq-5:#8fe0d2"):
            self.assertIn(tok, CSS)

    def test_sidebar_links_point_to_existing_pages(self):
        nav = HTML[HTML.index('<aside class="side"'):HTML.index('<div class="scrim"')]
        hrefs = re.findall(r'<a [^>]*href="([^"#]*)', nav)
        self.assertGreaterEqual(len(hrefs), 14)
        for h in hrefs:
            if h.startswith("http") or h in ("", "./"):
                continue
            self.assertTrue((WEB / h).is_file(), h)

    def test_canvas_colours_do_not_use_light_only_literals(self):
        body = JS.split("readTheme();\n", 1)[1]
        for lit in ("'rgba(255,255,255,.75)'", "'rgba(255,255,255,.5)'", "'#ece9e1'", "'#16211f'"):
            self.assertNotIn("= " + lit, body.replace("css('--ink', '#16211f')", ""))

    def test_no_em_dash_in_the_shell(self):
        for t in (HTML, CSS, JS):
            self.assertNotIn("\u2014", t)

    def test_icons_of_the_js_are_in_the_sprite_and_none_is_unused(self):
        sprite = (WEB / "icons/lucide-sprite.svg").read_text(encoding="utf-8")
        ids = set(re.findall(r'<symbol id="(i-[a-z0-9-]+)"', sprite))
        in_js = set("i-" + n for n in re.findall(r"svgI\('([a-z0-9-]+)'", JS)) | set("i-" + n for n in re.findall(r"\['([a-z0-9-]+)', '#[0-9a-f]{6}'\]", JS))
        in_html = set(re.findall(r"lucide-sprite\.svg\?v=\d+#(i-[a-z0-9-]+)", HTML))
        self.assertTrue(in_js)
        self.assertEqual(in_js - ids, set())
        self.assertEqual(ids - in_js - in_html, set(), "a symbol of the sprite nobody uses")
        # the JS builds its icon URLs with the same ?v= the page uses
        self.assertEqual(re.search(r"const ICONS = 'icons/lucide-sprite\.svg\?v=(\d+)#i-'", JS).group(1), re.search(r"lucide-sprite\.svg\?v=(\d+)", HTML).group(1))

    def test_capas_panel_replaces_the_old_menu(self):
        for el in ('id="lp"', 'id="lfab"', 'id="layers"', 'id="lpq"', 'id="lpall"', 'id="lpnone"', 'id="lplist"', 'id="lcard"', 'id="legend"', 'id="lcmed"', 'id="lcsrc"', 'id="hint"', 'id="dock"', 'id="bar"'):
            self.assertIn(el, HTML)
        self.assertNotIn('id="lmenu"', HTML)
        self.assertNotIn("lmenu", JS)
        self.assertNotIn("posHistBtn", JS)
        self.assertIn("pasa el cursor", HTML.lower())

    def test_layer_groups_cover_every_layer_once_and_live_ones_stay_opt_in(self):
        keys = re.search(r"const LAYER_KEYS = \[([^\]]*)\]", JS).group(1)
        keys = sorted(k.strip(" '") for k in keys.split(","))
        groups = re.search(r"const LAYER_GROUPS = (\[.*\]);", JS).group(1)
        grouped = sorted(re.findall(r"'([a-z]+)'", re.sub(r"\['[^'\[\]]*[ÁÉÍÓÚA-Za-zñ]+', \[", "[", groups)))
        self.assertEqual(grouped, keys)
        self.assertIn("const LAYER_LIVE = ['trains', 'planes']", JS)
        self.assertIn("!LAYER_LIVE.includes(k)", JS)  # Mostrar todo leaves the live layers off

    def test_versions_were_bumped(self):
        self.assertRegex(HTML, r"home/home\.css\?v=(5[2-9]|[6-9]\d)")
        self.assertRegex(HTML, r"home/home\.js\?v=(8[1-9]|9\d|[1-9]\d\d)")
        self.assertIn("lucide-sprite.svg?v=9#", HTML)


class IdleStartTest(unittest.TestCase):
    def test_plain_load_starts_idle(self):
        """A load without hash starts with p-idle (what home.js sets after load), so the panel does not move."""
        self.assertRegex(HTML, r'<body>\s*<a class="skip" href="#map">Saltar al mapa</a>\s*<script>[^<]*location\.hash[^<]*p-idle')


    def test_start_is_split_and_moves_nothing(self):
        """PageSpeed 93/93 (21-12): one long start on a slow phone (TBT 270 ms) and the legend card growing on a computer (CLS 0.047)."""
        boot = JS[JS.index("async function boot() {"):JS.index("/* Capas panel: groups")]
        self.assertIn("const tick = () =>", JS)
        self.assertEqual(boot.count("await tick();"), 3)
        self.assertIn("PATHS = paths; BBOX = bbox;", boot)  # set only when complete: code that waits for !PATHS still waits
        self.assertNotIn("PATHS = new Array(N)", boot)
        self.assertIn("lcState.el = undefined; lcState.sel = undefined;", boot)  # the early panel leaves the layers panel to the first real shellSync()
        self.assertIn("requestAnimationFrame(() => setTimeout(ok, 0)); setTimeout(ok, 100);", boot)  # one draw on a phone, not two
        self.assertLess(boot.index("setIndicator('income');"), boot.index("requestAnimationFrame"))
        self.assertLess(boot.index("requestAnimationFrame"), boot.index("resize();"))
        self.assertIn("if (booting || !PATHS) return -1;", JS)
        self.assertIn("function redraw() { if (!colors) return;", JS)
        self.assertIn("if (booting) return []; // the start", JS)
        self.assertIn("idleBody(body, `<div class=\"eyebrow\">", JS)
        # labels: all writes, then all widths (one layout), then the selected mark
        ul = JS[JS.index("function updateLabels() {"):JS.index("function bucketOf(")]
        self.assertNotIn("L.w = L.el.offsetWidth; L.el.classList", ul)
        self.assertLess(ul.index("L.el.style.display = '';"), ul.index("LABELS.forEach((L) => { L.w = L.el.offsetWidth; });"))
        self.assertLess(ul.index("L.w = L.el.offsetWidth"), ul.index("classList.toggle('on'"))
        # legend hidden on a computer only (on a phone it would be the late LCP), attribution hidden until written
        self.assertIn('<section class="lcard pre" id="lcard"', HTML)
        self.assertIn("@media (min-width:1100px){.lcard.pre{visibility:hidden}}", CSS)
        self.assertIn("$('lcard').classList.remove('pre');", JS)
        self.assertIn('<p class="attr" id="attr" hidden></p>', HTML)
        self.assertIn("$('attr').hidden = false;", JS)
        # review 21-12: nothing half-built is shown or clickable, and nothing done during the start is lost
        self.assertIn("ov.classList.add('boot'); buildLabels();", boot)  # the pills pile up unplaced until the first draw
        self.assertIn("ov.classList.remove('boot'); resize();", boot)
        self.assertIn("#ov.boot .pill{visibility:hidden}", CSS)
        self.assertIn("const tick = () => (document.hidden ? Promise.resolve()", JS)  # a background tab does not crawl
        self.assertIn("if (!document.hidden) await new Promise", boot)
        self.assertIn("input.addEventListener('input', () => { if (booting) return;", JS)
        self.assertIn("if (input.value.trim()) { results = search(input.value);", boot)  # typed during the start
        self.assertIn("if (D && colors) { renderLegend();", JS)  # theme before the first setIndicator
        self.assertIn("if (booting) { history.replaceState(history.state, '', a.getAttribute('href')); return; }", JS)


if __name__ == "__main__":
    unittest.main()
