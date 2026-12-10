"""Qt-free checks of the motion tokens and the road draw-on geometry."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workbench import art, motion_tokens as mt  # noqa: E402


class MotionTokens(unittest.TestCase):
    def test_easing_matches_css_reference_points(self):
        ease = mt.cubic_bezier(*mt.EMPHASIZED_DECELERATE)
        self.assertEqual(ease(0), 0.0)
        self.assertEqual(ease(1), 1.0)
        self.assertGreater(ease(0.2), 0.75)            # emphasized decelerate: most travel early
        standard = mt.cubic_bezier(*mt.STANDARD)
        values = [standard(i / 20) for i in range(21)]
        self.assertEqual(values, sorted(values))       # monotone

    def test_ripple_reaches_the_farthest_corner(self):
        self.assertAlmostEqual(mt.ripple_radius(100, 50, 0, 0), (100 ** 2 + 50 ** 2) ** 0.5)
        self.assertAlmostEqual(mt.ripple_radius(100, 50, 100, 50), (100 ** 2 + 50 ** 2) ** 0.5)

    def test_state_layers_follow_material_levels(self):
        self.assertAlmostEqual(mt.state_alpha(hover=1), 0.08)
        self.assertAlmostEqual(mt.state_alpha(hover=1, pressed=1), 0.10)
        self.assertEqual(mt.state_alpha(), 0.0)

    def test_durations_stay_in_material_range(self):
        for name, (duration, curve) in mt.TIMING.items():
            self.assertTrue(100 <= duration <= 700, name)
            self.assertEqual(len(curve), 4, name)

    def test_count_and_reveal_helpers(self):
        self.assertEqual(mt.count_steps(3, 7, 0.5), 5)
        self.assertEqual(mt.count_steps(3, 7, 2), 7)
        self.assertEqual(mt.reveal_origin(800, 600, True)[0], 800.0)
        self.assertEqual(mt.reveal_origin(800, 600, False)[0], 0.0)

    def test_road_segments_lit_independently_and_points_follow_the_curve(self):
        layout = art.pipeline_layout(330, 400, 3)
        stages = [{"icon": "brush", "state": "done"}, {"icon": "reservoir", "state": "done"}, {"icon": "evaluate"}]
        held = art.pipeline_svg(layout, stages, {k: "#123456" for k in (
            "road", "dash", "lit", "node_fill", "ring", "ring_done", "icon", "icon_muted", "badge_ink")}, lit=[True, False])
        self.assertEqual(held.count('stroke-dasharray="7 8"'), 2)
        segment = layout["segments"][0]
        points = art.segment_points(segment, 0.5)
        self.assertEqual(points[0], segment[0])
        full = art.segment_points(segment, 1.0)
        self.assertAlmostEqual(full[-1][0], segment[3][0])
        self.assertAlmostEqual(full[-1][1], segment[3][1])


if __name__ == "__main__":
    unittest.main()
