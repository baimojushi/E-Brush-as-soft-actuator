"""The brush (毛笔) for the ink-wash characters: pure numpy, no Qt.

``brush`` turns a centre line and a width profile into polygons that look like
one stroke of a loaded brush: a blunt, slightly rounded touch-down (起笔), a
wet solid body, and a tail where the bristles separate and run out one by one
(飞白).  ``dab`` is a single press (an eye, a nose).  The Qt layer only fills
the polygons, so strokes can be tested and previewed without a display.

Every stroke takes a ``seed``; the characters keep three seeds per stroke and
switch every second film frame, so the ink edge "breathes" like hand-inked
animation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

VARIANTS = 3

# Roles the renderer maps to palette colours: ink line, white body wash (the
# paper left white), ochre wash (淡赭), the marten's yellow throat, an eye.
INK, BODY, OCHRE, THROAT, EYE = "ink", "body", "ochre", "throat", "eye"


@dataclass
class Mark:
    polys: list                 # (N, 2) float arrays in screen space, filled together (non-zero rule)
    role: str
    alpha: float = 1.0
    z: int = 0
    ramp: tuple | None = None   # ((x0, y0), (x1, y1), a0, a1): opacity ramp along the stroke


def _rot(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s], [s, c]])


_BASIS = {}


def _basis(per, last):
    key = (per, last)
    if key not in _BASIS:
        t = np.linspace(0.0, 1.0, per, endpoint=last)
        _BASIS[key] = 0.5 * np.stack([-t ** 3 + 2 * t * t - t, 3 * t ** 3 - 5 * t * t + 2,
                                      -3 * t ** 3 + 4 * t * t + t, t ** 3 - t * t], 1)
    return _BASIS[key]


def spline(points, n=24):
    """Catmull-Rom through ``points`` (open curve)."""
    pts = np.asarray(points, float)
    if len(pts) == 2:
        return np.linspace(pts[0], pts[1], n)
    ext = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
    segs = len(pts) - 1
    per = max(3, n // segs)
    windows = np.stack([ext[i:i + segs] for i in range(4)], 1)          # (segs, 4, 2)
    body = np.einsum("tk,skd->std", _basis(per, False), windows[:-1]).reshape(-1, 2)
    tail = _basis(per, True) @ windows[-1]
    return np.vstack([body, tail])


def profile(t, knots):
    """Width along a stroke: ``knots`` is [(t, w), ...], t in 0..1 (smoothstep between)."""
    ks = np.array([k[0] for k in knots], float)
    ws = np.array([k[1] for k in knots], float)
    idx = np.clip(np.searchsorted(ks, t, side="right") - 1, 0, len(ks) - 2)
    k0, k1 = ks[idx], ks[idx + 1]
    u = np.clip((t - k0) / np.maximum(1e-9, k1 - k0), 0.0, 1.0)
    u = u * u * (3 - 2 * u)
    return ws[idx] + (ws[idx + 1] - ws[idx]) * u


_WEIGHTS = np.array([0.55 ** k for k in range(4)]) / 1.8


def _wave(t, rng, terms=4, base=2.5):
    """Smooth noise (about -1..1) as a function of the arclength fraction ``t``,
    so the edge does not shimmer when a stroke changes length between frames."""
    f = 2 * math.pi * base * np.arange(1, terms + 1) * rng.uniform(0.7, 1.3, terms)
    ph = rng.uniform(0, 2 * math.pi, terms)
    return np.sin(np.outer(t, f) + ph) @ _WEIGHTS[:terms]


class _Texture:
    """Random choices of one stroke texture, drawn once per seed and cached:
    the edge noise and how the bristles are laid and run out."""

    def __init__(self, seed):
        rng = np.random.default_rng(seed)
        self.left = (2 * math.pi * 2.5 * np.arange(1, 5) * rng.uniform(0.7, 1.3, 4), rng.uniform(0, 2 * math.pi, 4))
        self.right = (2 * math.pi * 2.5 * np.arange(1, 5) * rng.uniform(0.7, 1.3, 4), rng.uniform(0, 2 * math.pi, 4))
        self.jitter = rng.uniform(-0.06, 0.06, 8)
        self.ends = rng.random(8) ** 0.6
        self.tip = int(rng.integers(1 << 16))

    def wave(self, t, side):
        f, ph = side
        return np.sin(np.outer(t, f) + ph) @ _WEIGHTS


_TEXTURES = {}


def _texture(seed):
    tex = _TEXTURES.get(seed)
    if tex is None:
        if len(_TEXTURES) > 4096:
            _TEXTURES.clear()
        tex = _TEXTURES[seed] = _Texture(seed)
    return tex


def _resample(pts, step):
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total < 1e-6:
        return pts[:1].repeat(2, 0), np.array([0.0, 1.0]), 0.0
    n = max(6, int(total / step) + 1)
    s = np.linspace(0.0, total, n)
    return np.column_stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])]), s / total, total


def brush(center, knots, seed, *, dry=0.72, rough=0.10, reveal=1.0, min_px=0.8, step=1.1,
          bristles=None, start_cap=0.45):
    """Polygons for one brush stroke along ``center`` (screen space, px).

    ``knots`` is the width profile [(t, px), ...].  Before ``dry`` the stroke
    is solid; after it the bristles separate and run out one by one (飞白).
    ``reveal`` < 1 draws only the first part of the stroke (being written).
    """
    pts, t, total = _resample(np.asarray(center, float), step)
    if total < 0.5 or reveal <= 0.0:
        return []
    w = np.maximum(profile(t, knots), min_px)
    if reveal < 1.0:
        keep = t <= reveal
        if keep.sum() < 3:
            return []
        pts, t, w = pts[keep], t[keep], w[keep]
    tex = _texture(int(seed))
    d = np.empty_like(pts)
    d[1:-1] = pts[2:] - pts[:-2]
    d[0], d[-1] = pts[1] - pts[0], pts[-1] - pts[-2]
    d /= np.maximum(1e-9, np.hypot(d[:, 0], d[:, 1]))[:, None]
    nrm = np.column_stack([-d[:, 1], d[:, 0]])
    polys = []
    # the wet body of the stroke
    wl = 0.5 * w * (1 + rough * tex.wave(t, tex.left))
    wr = 0.5 * w * (1 + rough * tex.wave(t, tex.right))
    core = t <= dry + 0.02
    if core.sum() >= 2:
        if dry < 0.999:                  # it thins where the bristles take over
            narrow = np.clip((dry + 0.02 - t) / 0.10, 0.45, 1.0)
            wl, wr = wl * narrow, wr * narrow
        c, n_, a, b = pts[core], nrm[core], wl[core], wr[core]
        left, right = c + n_ * a[:, None], c - n_ * b[:, None]
        # the loaded brush touches down with a blunt, slightly rounded head (起笔)
        r0 = 0.5 * float(w[0])
        ang = np.linspace(0.5 * math.pi, 1.5 * math.pi, 7)
        cap = c[0] + (np.outer(np.cos(ang), d[0]) * r0 * (1 + start_cap)
                      + np.outer(np.sin(ang), -n_[0]) * r0)
        polys.append(np.vstack([left, right[::-1], cap]))
    # bristles running dry (飞白)
    if dry < 0.999:
        k = min(8, bristles or int(np.clip(float(w.max()) / 1.3, 2, 7)))
        lanes = np.linspace(-0.40, 0.40, k) + tex.jitter[:k]
        ends = dry + (1.0 - dry) * (0.25 + 0.75 * tex.ends[:k])
        ends[tex.tip % k] = 1.0                                # one bristle carries the tip
        bw = 0.62 / k + 0.04
        start = max(0.0, dry - 0.06)
        for lane, end in zip(lanes, ends):
            sel = (t >= start) & (t <= end)
            if sel.sum() < 2:
                continue
            c, n_, ww, tt = pts[sel], nrm[sel], w[sel], t[sel]
            fade = np.clip((end - tt) / max(1e-3, (end - start) * 0.5), 0.0, 1.0) ** 0.8
            half = np.maximum(0.5 * ww * bw * (0.08 + 0.92 * fade), 0.18)
            mid = c + n_ * (lane * ww)[:, None]
            polys.append(np.vstack([mid + n_ * half[:, None], (mid - n_ * half[:, None])[::-1]]))
    return polys


def dab(cx, cy, rx, ry, angle, seed, rough=0.12, n=18):
    """A single press of the brush (a dot or a small wash)."""
    rng = np.random.default_rng(seed)
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    r = 1 + rough * _wave(a / (2 * math.pi), rng, base=1.0)
    pts = np.column_stack([np.cos(a) * rx * r, np.sin(a) * ry * r]) @ _rot(angle).T
    return [pts + np.array([cx, cy])]
