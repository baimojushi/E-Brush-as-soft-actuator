"""Pictures for the workbench home, as SVG source (no Qt needed).

* ``pipeline_layout`` / ``pipeline_svg``: the winding road that links the stages
  of the work (采集 -> 训练 -> 预测评估) on the hero card.  A segment lights up in
  泥金 once the stage before it has produced something the next one can use.
* ``constellation_svg``: the faint star net behind the home page.  It echoes the
  ring of stars round the emblem and the network lines of the reference design.
* ``far_range_svg``: one soft ink-wash mountain range behind the home page.  It
  has no grain and no tiling: two low-frequency ridges fade into mist.
* ``device_svg``: the glyph above the device panel, one picture per link state.

Everything stays inside the SVG Tiny 1.2 subset rendered by QtSvg, and the same
strings are used by the browser preview (tools/render_workbench_preview.py).
"""
from __future__ import annotations

import math
import random

from . import icons

_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" version="1.2" baseProfile="tiny"'


def _n(value):
    return f"{value:.1f}"


def _doc(width, height, parts):
    return (f'{_HEAD} width="{_n(width)}" height="{_n(height)}" viewBox="0 0 {_n(width)} {_n(height)}">'
            + "".join(parts) + "</svg>")


# ---------------------------------------------------------------------------
# Pipeline road
# ---------------------------------------------------------------------------
def pipeline_layout(width, height, count=3):
    """Node centres, radius, label boxes and road segments inside width x height."""
    w, h = max(80.0, float(width)), max(80.0, float(height))
    count = max(1, int(count))
    r = max(20.0, min(34.0, w * 0.105, h * 0.09))
    if count == 3:
        anchors = [(0.75, 0.12), (0.25, 0.50), (0.42, 0.87)]
    elif count == 1:
        anchors = [(0.5, 0.5)]
    else:
        anchors = [(0.75 if i % 2 == 0 else 0.25, 0.12 + 0.75 * i / (count - 1)) for i in range(count)]
    nodes = []
    for fx, fy in anchors:
        cx = min(max(fx * w, r + 10.0), w - r - 10.0)
        cy = min(max(fy * h, r + 6.0), h - r - 6.0)
        side = "left" if cx > w * 0.5 else "right"
        if side == "left":
            lx, lw = 10.0, cx - r - 20.0 - 10.0
        else:
            lx = cx + r + 20.0
            lw = w - lx - 10.0
        nodes.append({"x": cx, "y": cy, "r": r, "side": side,
                      "label": (lx, cy - r * 0.95, max(40.0, lw), r * 2.6 + 34.0)})
    segments = []
    for a, b in zip(nodes, nodes[1:]):
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        segments.append(((a["x"], a["y"]), (a["x"], a["y"] + dy * 0.62),
                         (b["x"] - dx * 0.42, b["y"]), (b["x"], b["y"])))
    return {"width": w, "height": h, "radius": r, "nodes": nodes, "segments": segments}


def _curve(segment):
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = segment
    return f"M{_n(x0)} {_n(y0)}C{_n(x1)} {_n(y1)} {_n(x2)} {_n(y2)} {_n(x3)} {_n(y3)}"


def segment_points(segment, upto=1.0, steps=40):
    """Points along a road segment's Bezier from its start to fraction ``upto``."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = segment
    count = max(2, int(steps * max(0.0, min(1.0, upto))) + 1)
    points = []
    for i in range(count):
        t = upto * i / (count - 1)
        u = 1 - t
        points.append((u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3,
                       u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3))
    return points


def pipeline_svg(layout, stages, colors, lit=None):
    """Road, dashes and stage nodes; text is drawn by the host widget.

    ``stages`` items need ``icon`` and ``state`` (idle / active / done / blocked).
    ``colors`` needs road, dash, lit, node_fill, ring, ring_done, icon,
    icon_muted and badge_ink; road_alpha and dash_alpha are optional.
    """
    w, h, r = layout["width"], layout["height"], layout["radius"]
    parts = []
    road_w = r * 0.66
    for i, segment in enumerate(layout["segments"]):
        d = _curve(segment)
        if lit is not None:
            on = i < len(lit) and bool(lit[i])
        else:
            on = i < len(stages) and stages[i].get("state") == "done"
        parts.append(f'<path d="{d}" fill="none" stroke="{colors["road"]}" '
                     f'stroke-opacity="{colors.get("road_alpha", 0.08):.3f}" stroke-width="{_n(road_w)}" '
                     'stroke-linecap="round"/>')
        dash_color = colors["lit"] if on else colors["dash"]
        dash_alpha = 1.0 if on else colors.get("dash_alpha", 0.5)
        parts.append(f'<path d="{d}" fill="none" stroke="{dash_color}" stroke-opacity="{dash_alpha:.3f}" '
                     'stroke-width="2.2" stroke-linecap="round" stroke-dasharray="7 8"/>')
    for i, node in enumerate(layout["nodes"]):
        stage = stages[i] if i < len(stages) else {}
        state = stage.get("state", "idle")
        x, y = node["x"], node["y"]
        ring = colors["ring_done"] if state in ("done", "active") else colors["ring"]
        if state == "active":
            parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r + 6.5)}" fill="none" stroke="{ring}" '
                         'stroke-opacity="0.38" stroke-width="2"/>')
        dash = ' stroke-dasharray="4 4"' if state == "blocked" else ""
        parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{colors["node_fill"]}" '
                     f'stroke="{ring}" stroke-width="2.4"{dash}/>')
        glyph = colors["icon_muted"] if state == "blocked" else colors["icon"]
        size = r * 1.05
        parts.append(icons.group(stage.get("icon", "dot"), glyph, x - size / 2, y - size / 2, size,
                                 stroke_width=1.6))
        if state == "done":
            bx, by, br = x + r * 0.72, y - r * 0.72, r * 0.30
            parts.append(f'<circle cx="{_n(bx)}" cy="{_n(by)}" r="{_n(br)}" fill="{colors["ring_done"]}"/>')
            bs = br * 1.5
            parts.append(icons.group("check", colors["badge_ink"], bx - bs / 2, by - bs / 2, bs, stroke_width=3.2))
    return _doc(w, h, parts)


# ---------------------------------------------------------------------------
# Constellation ground
# ---------------------------------------------------------------------------
def _star(x, y, s):
    k = s * 0.18
    return (f"M{_n(x)} {_n(y - s)}Q{_n(x + k)} {_n(y - k)} {_n(x + s)} {_n(y)}"
            f"Q{_n(x + k)} {_n(y + k)} {_n(x)} {_n(y + s)}Q{_n(x - k)} {_n(y + k)} {_n(x - s)} {_n(y)}"
            f"Q{_n(x - k)} {_n(y - k)} {_n(x)} {_n(y - s)}Z")


def constellation_points(width, height, seed=11, spacing=150.0):
    rng = random.Random(seed)
    cols, rows = int(width / spacing) + 2, int(height / (spacing * 0.86)) + 2
    points = []
    for j in range(rows):
        for i in range(cols):
            x = (i + rng.uniform(-0.38, 0.38)) * spacing + (spacing * 0.5 if j % 2 else 0.0)
            y = (j + rng.uniform(-0.38, 0.38)) * spacing * 0.86
            if -30 <= x <= width + 30 and -30 <= y <= height + 30:
                points.append((x, y))
    return points


def constellation_svg(width, height, colors, seed=11, spacing=150.0, lines=True, y_max=None, keep=1.0):
    """Hairline net of near neighbours with a few four-point stars (deterministic).

    ``lines=False`` leaves only the stars; ``y_max`` keeps stars above that y and
    fades them out over its last third; ``keep`` (0..1) thins the stars.  The
    defaults reproduce the original picture.
    """
    rng = random.Random(seed * 7 + 3)
    thin = random.Random(seed * 13 + 5)
    points = constellation_points(width, height, seed, spacing)
    parts = []
    if lines:
        edges = set()
        for a, p in enumerate(points):
            near = sorted((math.hypot(p[0] - q[0], p[1] - q[1]), b) for b, q in enumerate(points) if b != a)
            for dist, b in near[:rng.choice((1, 2, 2, 3))]:
                if dist < spacing * 1.35:
                    edges.add((min(a, b), max(a, b)))
        parts.append(f'<g fill="none" stroke="{colors["line"]}" stroke-opacity="{colors.get("line_alpha", 0.12):.3f}" '
                     'stroke-width="1">')
        for a, b in sorted(edges):
            (x0, y0), (x1, y1) = points[a], points[b]
            parts.append(f'<path d="M{_n(x0)} {_n(y0)}L{_n(x1)} {_n(y1)}"/>')
        parts.append("</g>")
    star_alpha = colors.get("star_alpha", 0.5)
    for x, y in points:
        four = rng.random() < 0.28                 # draw order of rng is kept whatever is filtered
        size = rng.uniform(3.0, 6.5) if four else rng.uniform(1.4, 2.3)
        if keep < 1.0 and thin.random() > keep:
            continue
        fade = 1.0
        if y_max is not None:
            if y > y_max:
                continue
            fade = min(1.0, (y_max - y) / (y_max * 0.34))
        if four:
            parts.append(f'<path d="{_star(x, y, size)}" fill="{colors["star"]}" '
                         f'fill-opacity="{star_alpha * fade:.3f}" stroke="none"/>')
        else:
            parts.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{size:.2f}" '
                         f'fill="{colors["star"]}" fill-opacity="{star_alpha * 0.7 * fade:.3f}" stroke="none"/>')
    return _doc(width, height, parts)


# ---------------------------------------------------------------------------
# Far range: one soft ink-wash mountain range
# ---------------------------------------------------------------------------
def _smooth(x):
    return x * x * (3 - 2 * x)


def range_ridge(width, base_y, top_y, peak_x, spread, undulation, phase, step=8.0):
    """Ridge line as (x, y) samples: one main peak, a gentle swell and a slow ripple.

    All periods are fractions of ``width`` so nothing tiles or repeats, and no term
    has a wavelength under ~0.3 of the width (no jagged edge, however large the window).
    """
    rise = max(8.0, base_y - top_y)
    pts = []
    n = max(2, int(math.ceil(width / step)))
    for i in range(n + 1):
        x = width * i / n
        u = (x - peak_x) / max(1.0, spread)
        peak = math.exp(-u * u) * (1.0 + 0.10 * math.tanh(u))                # slightly steeper on one side
        swell = 0.5 + 0.5 * math.sin(2 * math.pi * x / (width * 1.15) + phase)
        ripple = math.sin(2 * math.pi * x / (width * 0.43) + phase * 1.7)
        h = rise * (0.86 * peak + undulation * (0.55 * swell + 0.12 * ripple) * (0.45 + 0.55 * _smooth(min(1.0, abs(u) / 3.0))))
        pts.append((x, base_y - max(0.0, h)))
    return pts


def _ridge_fill(pts, width, base_y, gid, color, alpha, top_y):
    d = "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in pts) + f"L{_n(width)} {_n(base_y)}L0 {_n(base_y)}Z"
    stops = ((0.0, 1.0), (0.45, 0.55), (1.0, 0.0))                           # dense crest, melts into mist
    grad = (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="{_n(top_y)}" x2="0" y2="{_n(base_y)}">'
            + "".join(f'<stop offset="{o:.2f}" stop-color="{color}" stop-opacity="{alpha * k:.3f}"/>' for o, k in stops)
            + "</linearGradient>")
    return grad, f'<path d="{d}" fill="url(#{gid})" stroke="none"/>'


def far_range_svg(width, height, colors, base_y=None, peak_x=None, top_y=None):
    """Two overlapping ridges, darkest at the crest and fading to mist at ``base_y``.

    colors: range_far, range_near, range_alpha.  ``base_y`` is where the mist ends
    (default 58% of the height), ``peak_x`` the main summit (default 76% of the width),
    ``top_y`` the summit's y (default 12% of the height).  No texture, no hard edge.
    """
    w, h = float(width), float(height)
    base = float(base_y) if base_y is not None else h * 0.58
    top = float(top_y) if top_y is not None else h * 0.12
    top = min(top, base - 40.0)
    peak = float(peak_x) if peak_x is not None else w * 0.76
    alpha = float(colors.get("range_alpha", 0.2))
    far = range_ridge(w, base, top, peak, w * 0.20, 0.34, 0.9)
    near = range_ridge(w, base, top + (base - top) * 0.34, peak - w * 0.30, w * 0.26, 0.40, 2.6)
    defs, body = [], []
    for gid, pts, key, a, t in (("rf", far, "range_far", alpha, top),
                                ("rn", near, "range_near", alpha * 0.9, top + (base - top) * 0.34)):
        g, shape = _ridge_fill(pts, w, base, gid, colors[key], a, min(y for _x, y in pts))
        defs.append(g)
        body.append(shape)
    return _doc(w, h, ["<defs>" + "".join(defs) + "</defs>"] + body)


# ---------------------------------------------------------------------------
# Device glyph
# ---------------------------------------------------------------------------
DEVICE_STATES = ("idle", "off", "scanning", "connected", "streaming", "error")


def _arcs(cx, cy, count, color, alpha):
    out = []
    for k in range(1, count + 1):
        rad = 7.0 + 7.0 * k
        a0, a1 = math.radians(-78), math.radians(-12)
        x0, y0 = cx + rad * math.cos(a0), cy + rad * math.sin(a0)
        x1, y1 = cx + rad * math.cos(a1), cy + rad * math.sin(a1)
        out.append(f'<path d="M{_n(x0)} {_n(y0)}A{_n(rad)} {_n(rad)} 0 0 1 {_n(x1)} {_n(y1)}" fill="none" '
                   f'stroke="{color}" stroke-opacity="{alpha:.2f}" stroke-width="2.4" stroke-linecap="round"/>')
    return out


def device_svg(state, colors, size=132):
    """Disc, brush and a state accent.  colors: disc, ring, glyph, accent, good, bad."""
    c = size / 2.0
    radius = size * 0.40
    parts = [f'<circle cx="{_n(c)}" cy="{_n(c)}" r="{_n(radius)}" fill="{colors["disc"]}"/>',
             f'<circle cx="{_n(c)}" cy="{_n(c)}" r="{_n(radius)}" fill="none" stroke="{colors["ring"]}" '
             'stroke-opacity="0.35" stroke-width="1.2"/>']
    glyph = size * 0.42
    faded = 0.55 if state in ("off", "error") else 1.0
    parts.append(icons.group("brush", colors["glyph"], c - glyph / 2 - size * 0.02, c - glyph / 2 + size * 0.02,
                             glyph, stroke_width=1.45, opacity=faded))
    ax, ay = c + size * 0.10, c - size * 0.08
    if state == "streaming":
        parts += _arcs(ax, ay, 3, colors["good"], 0.95)
    elif state == "connected":
        parts += _arcs(ax, ay, 2, colors["accent"], 0.85)
    elif state == "scanning":
        parts += _arcs(ax, ay, 3, colors["accent"], 0.45)
    badge = {"off": ("power", colors["ring"]), "error": ("alert", colors["bad"])}.get(state)
    if badge:
        bx, by, br = c + radius * 0.68, c + radius * 0.68, size * 0.11
        parts.append(f'<circle cx="{_n(bx)}" cy="{_n(by)}" r="{_n(br)}" fill="{colors["disc"]}" '
                     f'stroke="{badge[1]}" stroke-width="1.6"/>')
        parts.append(icons.group(badge[0], badge[1], bx - br * 0.75, by - br * 0.75, br * 1.5, stroke_width=2.2))
    return _doc(size, size, parts)
