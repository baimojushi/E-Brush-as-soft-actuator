"""Motion tokens for the workbench (no Qt): Material 3 timing in the 墨青 / 宣纸 style.

Rules agreed with the existing E-Brush motion (see docs/WORKBENCH_MOTION_CN.md):

* ambient art (header journey, opening) keeps its 12 fps cut-paper steps; these
  tokens only drive motion that answers the user, which runs smoothly;
* one feedback per click: surfaces with an ink layer opt out of the paper snips;
* elevation is tonal (a state layer), never a drop shadow or a moving card;
* every value here collapses to an instant change when motion is off.
"""
from __future__ import annotations

import math

# Material 3 duration tokens (ms)
SHORT2, SHORT3, SHORT4 = 100, 150, 200
MEDIUM1, MEDIUM2, MEDIUM4 = 250, 300, 400
LONG2 = 500

# Material 3 easing tokens: cubic-bezier control points (x1, y1, x2, y2)
STANDARD = (0.2, 0.0, 0.0, 1.0)
EMPHASIZED_DECELERATE = (0.05, 0.7, 0.1, 1.0)
EMPHASIZED_ACCELERATE = (0.3, 0.0, 0.8, 0.15)

# State-layer opacities (Material 3): hover 8 %, focus and pressed 10 %
HOVER, FOCUS, PRESSED = 0.08, 0.10, 0.10
RIPPLE_PEAK = PRESSED       # the bloom IS the pressed layer (Material); never stacked on it
RIPPLE_EDGE = 0.55          # where the soft ink edge starts (fraction of the radius)

TIMING = {
    "hover": (SHORT3, STANDARD),
    "focus": (SHORT4, STANDARD),
    "ripple_grow": (MEDIUM4, EMPHASIZED_DECELERATE),
    "ripple_fade": (SHORT4, STANDARD),
    "chevron": (SHORT4, STANDARD),
    "section": (MEDIUM1, EMPHASIZED_DECELERATE),
    "panel": (MEDIUM1, EMPHASIZED_DECELERATE),
    "reveal": (MEDIUM4, STANDARD),      # full-page circle: decelerate would cover it in ~30 ms
    "reveal_fade": (SHORT3, STANDARD),
    "count": (MEDIUM4, EMPHASIZED_DECELERATE),
    "crossfade": (SHORT4, STANDARD),
    "toast_in": (MEDIUM1, EMPHASIZED_DECELERATE),
    "toast_out": (SHORT3, EMPHASIZED_ACCELERATE),
    "road_draw": (LONG2 + 200, EMPHASIZED_DECELERATE),
    "node_hover": (SHORT3, STANDARD),
}


def cubic_bezier(x1, y1, x2, y2):
    """CSS-style easing function t -> progress for control points (x1, y1, x2, y2)."""
    def coord(t, a, b):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3

    def ease(x):
        if x <= 0.0:
            return 0.0
        if x >= 1.0:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(40):                    # bisection on the monotone x(t)
            mid = (lo + hi) / 2
            if coord(mid, x1, x2) < x:
                lo = mid
            else:
                hi = mid
        return coord((lo + hi) / 2, y1, y2)
    return ease


def ripple_radius(width, height, x, y):
    """Radius that covers the whole surface from the press point (farthest corner)."""
    return max(math.hypot(x - cx, y - cy) for cx in (0.0, float(width)) for cy in (0.0, float(height)))


def state_alpha(hover=0.0, focus=0.0, pressed=0.0):
    """Combined state-layer opacity; layers do not add up beyond the pressed level."""
    return min(max(PRESSED, FOCUS), max(hover * HOVER, focus * FOCUS, pressed * PRESSED))


def reveal_origin(width, height, forward):
    """Origin of a page reveal without a click point: the side the new page comes from."""
    return (float(width) if forward else 0.0, float(height) * 0.45)


def count_steps(old, new, progress):
    """Integer shown at ``progress`` of a count from ``old`` to ``new``."""
    progress = min(1.0, max(0.0, progress))
    return int(round(old + (new - old) * progress))
