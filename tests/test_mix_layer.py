"""Electricity layer of mapa.html ("Electricidad ahora", relay /mix, variant A of the 12-12 mock-up): wiring in home.js,
the credit the ESIOS legal notice asks for, the shares (run in node on the relay's verbatim fixtures), the CSS and the versions."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "web" / "home" / "home.js").read_text(encoding="utf-8")
HTML = (ROOT / "web" / "mapa.html").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "home" / "home.css").read_text(encoding="utf-8")
BLOCK = JS.split("/* mix layer")[1].split("/* traffic layer")[0]


class MixLayerTest(unittest.TestCase):
    def test_layer_is_wired(self):
        for needle in ("mix: false } };", "'energy', 'nuclear', 'mix', 'hospitals',", "mix: ['⚡', 'Electricidad ahora (REE)', '']", "['Energía', ['mix', 'energy', 'nuclear', 'fuel', 'chargers']]",
                       "mix: ['zap', '#d99a00']", "function setMix", "function mixLegend", "function mixAttr", "layerFailed('mix')"):
            self.assertIn(needle, JS)
        self.assertNotIn("—", BLOCK)
        self.assertNotIn("CC BY", BLOCK)  # ESIOS data are not CC BY

    def test_call_sites(self):
        for needle in ("else if (k === 'mix') setMix(on);", "if (on !== st.layers.mix) setMix(on);", "k === 'trains' || k === 'planes' || k === 'mix' ? hasTrains()",
                       "aireAttr(), mixAttr(), trafficAttr()] : [", "st.layers.aire ? aireAttr() : '', mixAttr(),",
                       "function renderLegend() {\n  aireLegend(); mixLegend();", "function renderAttr() {\n  aireLegend(); mixLegend();",
                       "row.dataset.k === 'mix' && MX.at && MX.d ? `${mxHM(MX.d.at)}`"):
            self.assertIn(needle, JS)

    def test_fetched_only_on_turn_on_from_the_relay(self):
        self.assertIn("const MX_TTL = 15 * 60 * 1000", BLOCK)
        self.assertIn("Date.now() - MX.at > MX_TTL", BLOCK)
        self.assertEqual(JS.count("${liveUrl()}/mix`"), 1)
        self.assertNotIn("mix_snapshot", JS)  # the mock-up's file never ships
        self.assertNotRegex(JS, r"setInterval\(mx|setTimeout\(mxLoad")
        self.assertIn("const LAYER_LIVE = ['trains', 'planes'];", JS)

    def test_no_map_drawing_and_only_variant_a(self):
        for bad in ("MX_VAR", "MX.panel", "mxKpi", "mxcard", "mxDonut", "mxPanelHTML", "dataset.mq"):
            self.assertNotIn(bad, JS)

    def test_credit_and_texts(self):
        self.assertIn("Fuente: Red Eléctrica (ESIOS). Datos ${mxWhen(d.at, true)}${b ? `, actualizados ${b}` : ''}.", BLOCK)
        self.assertIn("`Electricidad: Red Eléctrica (ESIOS), datos ${mxWhen(MX.d.at, true)}`", BLOCK)
        # review 12-12: the date shows when the data are not from today (a stale copy can be up to 6 h old)
        self.assertIn("const mxWhen = (iso, de) => (gdDay(iso) === gdDay(Date.now()) ? (de ? 'de las ' : 'a las ') : `${de ? 'del' : 'el'} ${gdDay(iso)} a las `) + mxHM(iso);", BLOCK)
        self.assertIn("'Electricidad: los datos no llegan ahora.'", BLOCK)
        self.assertIn("España (península e islas)", BLOCK)
        self.assertIn("Cálculo propio: eólica, solar, hidráulica, biomasa y residuos renovables sobre el total generado.", BLOCK)
        self.assertIn("timeZone: 'Europe/Madrid'", BLOCK)
        self.assertNotRegex(BLOCK, r"(?i)logo")

    def test_css_both_themes_and_versions(self):
        self.assertEqual(len(re.findall(r"--mx-0:", CSS)), 2)
        for k in range(8):
            self.assertIn(f"--mx-{k}:", CSS)
        self.assertIn(".mx-a{max-height:38vh;overflow-y:auto", CSS)
        self.assertIn("home/home.css?v=66", HTML)
        self.assertIn(".lcard{max-height:max(160px,calc(100% - 300px));overflow-y:auto;overscroll-behavior:contain}", CSS)  # review 12-12: the side panel is not squeezed on 768 px screens
        self.assertIn("home/home.js?v=111&d=71", HTML)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_shares_on_the_relay_fixtures(self):
        """mxCalc / mxFlows / mxPct copied out of home.js and run on the relay's payload for the 12-12 13:44Z fixtures."""
        names = ["MX_GROUPS", "mxPct", "mxGW"]
        src = []
        for n in names:
            m = re.search(rf"^const {n} = .*$", BLOCK, re.M)
            self.assertIsNotNone(m, n)
            src.append(m.group(0))
        for fn in ("mxCalc", "mxFlows"):
            m = re.search(rf"^function {fn}\(d\) {{.*?^}}$", BLOCK, re.M | re.S)
            self.assertIsNotNone(m, fn)
            src.append(m.group(0))
        worker = ROOT / "live" / "worker"
        prog = "\n".join([
            "const isNum = (v) => typeof v === 'number' && Number.isFinite(v);",
            "const NF0 = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 }), NF1 = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 1, maximumFractionDigits: 1 });",
            *src,
            "const { readFileSync } = await import('node:fs');",
            f"const mix = await import({json.dumps((worker / 'src' / 'mix.js').as_uri())});",
            f"const fx = (n) => readFileSync({json.dumps(str(worker / 'test' / 'fixtures' / 'esios'))} + '/' + n + '.json', 'utf8');",
            "const parsed = mix.MIX_IDS.map(([, id]) => mix.parseMixIndicator(fx(String(id)), id));",
            "const d = mix.assembleMix(parsed, mix.parseMixIndicator(fx('curve'), 2037), new Date('2026-12-12T13:44:00Z'));",
            "const c = mxCalc(d);",
            "console.log(JSON.stringify({ total: c.total, ren: Math.round(c.renPct * 10) / 10, groups: c.groups.map((g) => [g.n, g.mw]), flows: mxFlows(d), small: mxPct(0.3), gw: mxGW(35318) }));",
        ])
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "t.mjs"
            f.write_text(prog, encoding="utf-8")
            out = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["total"], 46293)
        self.assertEqual(out["ren"], 72.9)
        names_out = [g[0] for g in out["groups"]]
        self.assertNotIn("Carbón", names_out)  # 0 MW at 13:35Z: not listed
        self.assertEqual(dict(out["groups"])["Solar"], 25840)
        self.assertEqual(dict(out["groups"])["Cogeneración y residuos"], 1969)
        self.assertEqual(out["flows"], ["Exporta 6,7 GW", "Bombeo: 4,2 GW subiendo agua a los embalses"])
        self.assertEqual(out["small"], "<1 %")
        self.assertEqual(out["gw"], "35,3 GW")


if __name__ == "__main__":
    unittest.main()
