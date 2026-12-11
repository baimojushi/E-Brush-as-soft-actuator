"""Far range + star layer: deterministic, grain-free, valid, and the old constellation is unchanged.

    python workbench/tests/test_art_range.py
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workbench import art  # noqa: E402

C = {"line": "#3F7F7A", "line_alpha": 0.12, "star": "#A9782E", "star_alpha": 0.42}
R = {"range_far": "#2A5C5B", "range_near": "#2F6B67", "range_alpha": 0.19}


class RangeTests(unittest.TestCase):
    def test_range_is_deterministic_and_small(self):
        a = art.far_range_svg(1440, 900, R, base_y=520, peak_x=1050, top_y=140)
        self.assertEqual(a, art.far_range_svg(1440, 900, R, base_y=520, peak_x=1050, top_y=140))
        self.assertLess(len(a), 20000)                       # two paths, not thousands of dots
        self.assertEqual(a.count("<path"), 2)
        self.assertNotIn("<circle", a)

    def test_ridge_stays_inside_and_is_smooth(self):
        pts = art.range_ridge(1440, 520, 140, 1050, 288, 0.34, 0.9)
        ys = [y for _x, y in pts]
        self.assertTrue(all(140 - 1 <= y <= 520 + 1e-6 for y in ys))
        steps = [abs(b - a) for a, b in zip(ys, ys[1:])]
        self.assertLess(max(steps), 8.0)                      # no spikes between 8 px samples

    def test_range_survives_other_sizes(self):
        for w, h in ((1100, 700), (2560, 1440), (800, 600)):
            svg = art.far_range_svg(w, h, R)
            self.assertIn(f'viewBox="0 0 {w}.0 {h}.0"', svg)

    def test_stars_only_option(self):
        svg = art.constellation_svg(1440, 900, C, lines=False, y_max=405, keep=0.45)
        self.assertNotIn("<g", svg)
        ys = [float(m) for m in re.findall(r'cy="([\d.]+)"', svg)]
        self.assertTrue(ys and max(ys) <= 405)
        full = art.constellation_svg(1440, 900, C)
        self.assertLess(svg.count("<circle") + svg.count("fill-opacity"), full.count("<circle") + full.count("fill-opacity"))

    def test_default_constellation_unchanged(self):
        self.assertEqual(art.constellation_svg(1440, 900, C), art.constellation_svg(1440, 900, C, lines=True, y_max=None, keep=1.0))


if __name__ == "__main__":
    unittest.main()
