"""Index-or-prune and the kept pages' text. Checks the committed files, so run it after a build.
Run:  python -m unittest discover -s tests -v"""
import glob, json, os, re, sys, unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
import seo_pages as sp

def read(p):
    with open(p, encoding="utf-8") as f: return f.read()

KEEP = {r["url"]: r for r in json.load(open(os.path.join(ROOT, "data", "index_keep.json"), encoding="utf-8"))}
SITE = "https://hoopsmatic.com/teammates"

class Franchise(unittest.TestCase):
    def test_season_names(self):
        self.assertEqual(sp.team_name("OKC", 2008), "Seattle SuperSonics")
        self.assertEqual(sp.team_name("OKC", 2009), "Oklahoma City Thunder")
        self.assertEqual(sp.team_name("BKN", 2005), "New Jersey Nets")
        self.assertEqual(sp.team_name("CHA", 2010), "Charlotte Bobcats")
        self.assertEqual(sp.team_name("NOP", 2010), "New Orleans Hornets")
        self.assertEqual(sp.team_name("LAL", 1959), "Minneapolis Lakers")
        self.assertEqual(sp.team_name("WAS", 1990), "Washington Bullets")
        self.assertIn('href="https://hoopsmatic.com/standings/thunder"', sp.team_link("OKC", 1996))
        self.assertNotIn("<a", sp.team_link("CHS", 1948))          # defunct: no team page
        self.assertEqual(sp.season(1997), "1996-97")

class Keep(unittest.TestCase):
    def test_every_page_decided(self):
        pages = {f"{SITE}/p/{os.path.basename(p)}" for p in glob.glob(os.path.join(ROOT, "p", "*.html"))}
        self.assertEqual(pages, set(KEEP))
        for r in KEEP.values():
            self.assertIsInstance(r["kept"], bool); self.assertTrue(r["reason"])

    def test_robots_tag(self):
        for url, r in KEEP.items():
            s = read(os.path.join(ROOT, "p", url.rsplit("/", 1)[1])); head = s.split("</head>")[0]
            if r["kept"]:
                self.assertNotIn("noindex", s, url)
                self.assertIn(f'<link rel="canonical" href="{url}">', head, url)
            else:
                self.assertEqual(head.count('<meta name="robots" content="noindex, follow">'), 1, url)
                self.assertEqual(s.count('name="robots"'), 1, url)

    def test_sitemap_is_kept_pages_plus_hub(self):
        locs = re.findall(r"<loc>([^<]+)</loc>", read(os.path.join(ROOT, "sitemap.xml")))
        self.assertEqual(locs[0], SITE + "/")
        self.assertEqual(set(locs[1:]), {u for u, r in KEEP.items() if r["kept"]})
        self.assertEqual(len(locs), len(set(locs)))

    def test_kept_pages_have_text(self):
        for url, r in list(KEEP.items())[::25]:
            if not r["kept"]: continue
            s = read(os.path.join(ROOT, "p", url.rsplit("/", 1)[1]))
            self.assertIn('<p class="summary">', s, url)
            # past seasons carry that season's franchise name: no Thunder link in a Seattle season
            self.assertIsNone(re.search(r"(19\d\d|200[0-7])-\d\d, <a [^>]+>Oklahoma City Thunder", s), url)

if __name__ == "__main__":
    unittest.main()
