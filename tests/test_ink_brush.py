"""The brush used for the ink figures (numpy only, no Qt, no hardware)."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import ink_brush as B  # noqa: E402

LINE = np.column_stack([np.linspace(0, 120, 30), 10 * np.sin(np.linspace(0, 3, 30))])


def test_wet_stroke_is_one_solid_polygon():
    polys = B.brush(LINE, [(0, 6), (1, 2)], seed=1, dry=1.0)
    assert len(polys) == 1 and polys[0].shape[1] == 2


def test_dry_stroke_separates_into_bristles():
    polys = B.brush(LINE, [(0, 8), (1, 1)], seed=1, dry=0.4, bristles=5)
    assert 1 + 3 <= len(polys) <= 1 + 5


def test_same_seed_same_texture_other_seed_other_texture():
    a = B.brush(LINE, [(0, 6), (1, 1)], seed=7, dry=0.5)
    b = B.brush(LINE, [(0, 6), (1, 1)], seed=7, dry=0.5)
    c = B.brush(LINE, [(0, 6), (1, 1)], seed=8, dry=0.5)
    assert all((p == q).all() for p, q in zip(a, b))
    assert not all(p.shape == q.shape and (p == q).all() for p, q in zip(a, c))


def test_width_follows_the_profile():
    polys = B.brush(np.array([[0.0, 0.0], [100.0, 0.0]]), [(0, 10), (1, 2)], seed=3, dry=1.0, rough=0.0)
    ys = polys[0][:, 1]
    xs = polys[0][:, 0]
    assert ys[xs < 10].max() - ys[xs < 10].min() > 8          # pressed at the start
    assert ys[xs > 95].max() - ys[xs > 95].min() < 4          # lifted at the end


def test_partial_reveal_and_degenerate_input():
    full = B.brush(LINE, [(0, 6), (1, 2)], seed=1, dry=1.0)
    half = B.brush(LINE, [(0, 6), (1, 2)], seed=1, dry=1.0, reveal=0.5)
    assert half[0][:, 0].max() < full[0][:, 0].max() * 0.7
    assert B.brush(np.array([[5.0, 5.0], [5.0, 5.0]]), [(0, 3), (1, 3)], seed=1) == []


def test_minimum_width_keeps_thin_lines_visible():
    polys = B.brush(LINE, [(0, 0.05), (1, 0.05)], seed=1, dry=1.0, rough=0.0, min_px=0.8)
    assert polys and np.ptp(polys[0][:, 1]) > 0.5
