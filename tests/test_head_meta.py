"""Every public page has canonical, og:url, og:image and twitter:image, a description Google shows whole (<= 160),
its own title and max-image-preview:large; mapa.html has its own title and one h1."""
import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
BASE = "https://hispania.dev/"
EXCLUDED: set[str] = set()  # municipio.html carries its own share meta since 17-12-2026
PAGES = sorted(p for p in WEB.glob("*.html") if p.name not in EXCLUDED)


class HeadMetaTest(unittest.TestCase):
    def test_every_public_page_has_share_meta(self):
        self.assertGreaterEqual(len(PAGES), 13)
        for p in PAGES:
            html = p.read_text(encoding="utf-8")
            url = BASE if p.name == "index.html" else BASE + p.name
            with self.subTest(page=p.name):
                self.assertIn('<link rel="canonical" href="%s">' % url, html)
                self.assertIn('<meta property="og:url" content="%s">' % url, html)
                self.assertIn('<meta property="og:image" content="%sog.png">' % BASE, html)
                self.assertIn('<meta name="twitter:image" content="%sog.png">' % BASE, html)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', html)

    def test_og_image_exists(self):
        self.assertTrue((WEB / "og.png").is_file())

    def test_mapa_has_own_title_and_one_h1(self):
        html = (WEB / "mapa.html").read_text(encoding="utf-8")
        title = re.search(r"<title>(.*?)</title>", html).group(1)
        self.assertEqual(title, "Mapa de municipios | Hispania Live")
        index_title = re.search(r"<title>(.*?)</title>", (WEB / "index.html").read_text(encoding="utf-8")).group(1)
        self.assertNotEqual(title, index_title)
        self.assertEqual(len(re.findall(r"<h1[ >]", html)), 1)
        self.assertIn('<h1 class="sr-only">Mapa de España por municipios</h1>', html)

    def test_no_em_dash(self):
        for p in PAGES:
            self.assertNotIn("—", p.read_text(encoding="utf-8"), p.name)


if __name__ == "__main__":
    unittest.main()


class SearchSnippetTest(unittest.TestCase):
    def test_description_fits_and_titles_are_unique(self):
        titles = {}
        for p in PAGES:
            html = p.read_text(encoding="utf-8")
            d = re.search(r'<meta name="description" content="([^"]*)">', html)
            t = re.search(r"<title>(.*?)</title>", html)
            with self.subTest(page=p.name):
                self.assertIsNotNone(d)
                self.assertLessEqual(len(d.group(1)), 160, "Google cuts longer descriptions")
                self.assertIn('<meta name="robots" content="max-image-preview:large">', html)
                titles.setdefault(t.group(1), []).append(p.name)
        self.assertEqual([v for v in titles.values() if len(v) > 1], [])
