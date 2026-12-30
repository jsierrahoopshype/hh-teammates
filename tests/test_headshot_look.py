"""Player pages keep the one HoopsMatic photo: face-fill-320 (shown at 72px) in a circle on #f0f0f2."""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HeadshotLook(unittest.TestCase):
    def test_player_pages(self):
        bad = []
        for p in glob.glob(os.path.join(ROOT, "p", "*.html")):
            with open(p, encoding="utf-8") as f:
                s = f.read()
            css = re.search(r"(?m)^\.hs\{([^}]*)\}", s)
            if css and ("background:#f0f0f2" not in css.group(1) or "border-radius:50%" not in css.group(1)):
                bad.append(p)
            if any("/headshots/face-fill-320/" not in src for src in re.findall(r'<img class="hs" src="([^"]*)"', s)):
                bad.append(p)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
