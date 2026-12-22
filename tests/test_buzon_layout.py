"""The suggestion button and its footer link keep the margin of the page text: both sit in a .wrap (22-12-2026: they were flush with the sidebar, and with the screen edge on a phone)."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "buzon" / "buzon.js").read_text(encoding="utf-8")
CSS = (WEB / "buzon" / "buzon.css").read_text(encoding="utf-8")


class BuzonLayoutTest(unittest.TestCase):
    def test_button_is_a_wrap_that_stays_centred(self):
        self.assertIn("el('div', 'buz-ctx wrap')", JS)
        self.assertRegex(CSS, r"\.buz-ctx\{margin:\S+ auto \S+\}")  # buzon.css loads after the page CSS: a 0 here would undo the centring of .wrap

    def test_footer_link_goes_inside_the_wrap_of_the_footer(self):
        self.assertIn("f.querySelector('.wrap:last-child') || f", JS)
        for page in sorted(WEB.glob("*.html")):
            html = page.read_text(encoding="utf-8")
            if 'data-pie="footer.foot"' not in html:
                continue
            foot = re.search(r'<footer class="[^"]*\bfoot\b[^"]*".*?</footer>', html, re.S)
            self.assertTrue(foot, page.name)
            self.assertRegex(foot.group(0), r'class="[^"]*\bwrap\b', page.name)


if __name__ == "__main__":
    unittest.main()
