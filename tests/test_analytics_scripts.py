"""Every web/*.html page carries the three analytics scripts exactly once, and tools/shell.py and web/mapa.html agree on the Umami id and the
Cloudflare beacon token, so the hand-written head of mapa.html cannot drift from the generated one."""
import importlib.util
import re
import unittest
from pathlib import Path

from _analytics import ANALYTICS_SRC

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
spec = importlib.util.spec_from_file_location("shell_tool", ROOT / "tools" / "shell.py")
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)

SCRIPT_TAG = re.compile(r"<script\b[^>]*\bsrc=\"([^\"]+)\"[^>]*>")


class AnalyticsScriptsTest(unittest.TestCase):
    def test_every_page_has_the_three_analytics_scripts_once_and_ids_do_not_drift(self):
        pages = sorted(WEB.glob("*.html"))
        self.assertTrue(pages)
        umami, beacon = shell.UMAMI_ID, shell.CF_BEACON
        mapa = (WEB / "mapa.html").read_text(encoding="utf-8")
        self.assertIn(f'data-website-id="{umami}"', mapa, "mapa.html Umami id differs from tools/shell.py")
        self.assertIn(f'"token": "{beacon}"', mapa, "mapa.html CF beacon token differs from tools/shell.py")
        for p in pages:
            html = p.read_text(encoding="utf-8")
            tags = SCRIPT_TAG.findall(html)
            for src in ANALYTICS_SRC:
                self.assertEqual(tags.count(src), 1, f"{p.name}: {src} must appear exactly once, found {tags.count(src)}")
            self.assertEqual(html.count(f'data-website-id="{umami}"'), 1, f"{p.name}: Umami id")
            self.assertEqual(len(re.findall(r'data-website-id="', html)), 1, f"{p.name}: one Umami tag only")
            self.assertEqual(html.count(f'"token": "{beacon}"'), 1, f"{p.name}: CF beacon token")
            self.assertEqual(len(re.findall(r'data-cf-beacon=', html)), 1, f"{p.name}: one CF beacon tag only")


if __name__ == "__main__":
    unittest.main()
