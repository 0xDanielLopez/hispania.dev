"""What a reader without JavaScript gets (tools/seo.py): valid JSON-LD on every page that matches its own title,
description and canonical; the Dataset of gasto-espana.html with Google's required fields and a real download; and, on the
pages whose <main> only said "Cargando…", an intro that survives text extraction (no <noscript>) and hides with JavaScript."""
import html
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
BASE = "https://hispania.dev/"
spec = importlib.util.spec_from_file_location("seo_tool", ROOT / "tools" / "seo.py")
seo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seo)
PAGES = sorted(p.name for p in WEB.glob("*.html"))


def read(page: str) -> str:
    return (WEB / page).read_text(encoding="utf-8")


def blocks(text: str) -> list[dict]:
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)]


def nodes(data: dict) -> list[dict]:
    return data.get("@graph", [data])


def extract(text: str) -> str:
    """Body text the way a text extractor sees it: no script, style, noscript or markup."""
    body = re.search(r"<main[^>]*>(.*?)</main>", text, re.S).group(1)
    body = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", body, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))).strip()


class SeoBlocksTest(unittest.TestCase):
    def test_blocks_in_step_with_the_tool(self):
        self.assertGreaterEqual(len(PAGES), 18)
        for page in PAGES:
            with self.subTest(page=page):
                self.assertEqual(seo.render(page, read(page)), read(page), "run python tools/seo.py")

    def test_every_page_has_one_webpage_matching_its_head(self):
        for page in PAGES:
            text = read(page)
            title, desc, canonical = seo.head_meta(text)
            with self.subTest(page=page):
                data = blocks(text)
                self.assertEqual(len(data), 1)
                self.assertEqual(data[0]["@context"], "https://schema.org")
                pages = [n for n in nodes(data[0]) if n["@type"] == "WebPage"]
                self.assertEqual(len(pages), 1)
                wp = pages[0]
                self.assertEqual(wp["url"], canonical)
                self.assertEqual(wp["@id"], canonical + "#webpage")
                self.assertEqual(wp["name"], title.removesuffix(" | hispania.dev"))
                self.assertEqual(wp["description"], desc)
                self.assertEqual(wp["inLanguage"], "es")
                self.assertEqual(wp["isPartOf"]["@id"], BASE + "#website")

    def test_home_declares_the_website(self):
        site = [n for n in nodes(blocks(read("index.html"))[0]) if n["@type"] == "WebSite"]
        self.assertEqual(len(site), 1)
        self.assertEqual(site[0], {"@type": "WebSite", "@id": BASE + "#website", "name": "hispania.dev", "url": BASE, "inLanguage": "es"})

    def test_dataset_only_on_gasto_espana_with_required_fields(self):
        for page in PAGES:
            ds = [n["mainEntity"] for n in nodes(blocks(read(page))[0]) if "mainEntity" in n]
            with self.subTest(page=page):
                self.assertEqual(len(ds), 1 if page == "gasto-espana.html" else 0)
        ds = [n["mainEntity"] for n in nodes(blocks(read("gasto-espana.html"))[0]) if "mainEntity" in n][0]
        meta = json.loads((WEB / "data" / "gasto_municipios.json").read_text(encoding="utf-8"))["meta"]
        self.assertEqual(ds["@type"], "Dataset")
        self.assertTrue(ds["name"])
        self.assertTrue(50 <= len(ds["description"]) <= 5000, "Google: description of 50 to 5000 characters")
        self.assertEqual(ds["temporalCoverage"], str(meta["year"]))
        self.assertIn(ds["license"], meta["license"])
        self.assertTrue(ds["license"].startswith("https://www.hacienda.gob.es/"), "the source's own terms, never the repo's MIT")
        self.assertEqual(ds["isBasedOn"], meta["url"])
        self.assertEqual(ds["creditText"], meta["attribution"])
        url = ds["distribution"]["contentUrl"]
        self.assertTrue(url.startswith(BASE))
        self.assertTrue((WEB / url[len(BASE):]).is_file())
        self.assertNotIn("creator", ds)  # no author attributed to the Ministry for our transformation

    def test_json_never_closes_the_script(self):
        for page in PAGES:
            m = re.search(r'<script type="application/ld\+json">(.*?)</script>', read(page), re.S)
            self.assertNotIn("</", m.group(1), page)


class IntroTest(unittest.TestCase):
    def test_pages_without_static_text_carry_the_intro(self):
        for page in PAGES:
            text = read(page)
            without = re.sub(r"<!-- seo:intro:start -->.*?<!-- seo:intro:end -->", "", text, flags=re.S)
            only_loading = len(extract(without)) < 60
            with self.subTest(page=page):
                # the seven SKELETON pages carry the head of the page in their HTML (tests/test_skeletons.py) and still the intro
                self.assertEqual(page in seo.INTRO, only_loading or page in seo.SKELETON)
                self.assertEqual("<!-- seo:intro:start -->" in text, page in seo.INTRO)

    def test_intro_survives_extraction_and_is_the_page_own_text(self):
        for page in seo.INTRO:
            text = read(page)
            title, desc, _ = seo.head_meta(text)
            got = extract(text)
            with self.subTest(page=page):
                if page not in seo.SKELETON:  # there the h1 is the page head's own, not the <title>
                    self.assertIn(title.removesuffix(" | hispania.dev"), got)
                self.assertIn(desc, got)
                intro = re.search(r"<!-- seo:intro:start -->(.*?)<!-- seo:intro:end -->", text, re.S).group(1)
                self.assertNotIn("<noscript", intro)
                self.assertIn('class="wrap seo-intro"', intro)
                # one h1 for a reader without JavaScript: the intro's, or the page head's on SKELETON pages (never both)
                self.assertEqual(len(re.findall(r"<h1[ >]", text)), 1)
                self.assertEqual("<h1>" in intro, page not in seo.SKELETON)
                self.assertEqual(seo.NOJS in got, page not in seo.OWN_NOSCRIPT)

    def test_intro_hides_with_javascript_before_first_paint(self):
        for page in seo.INTRO:
            text = read(page)
            head = text.split("</head>")[0]
            with self.subTest(page=page):
                self.assertIn(seo.SKELETON_CSS if page in seo.SKELETON else seo.INTRO_CSS, head)
                self.assertIn('classList.add("sh-js")', head)  # the shell theme script, before the body


if __name__ == "__main__":
    unittest.main()
