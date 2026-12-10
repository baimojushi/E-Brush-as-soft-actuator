"""Design tokens for the shell: E-Brush's 墨青 / 宣纸 palette plus shell-only roles.

Values come from design/tokens.json (kept in step with studio/material_theme.py by
tools/sync_design_tokens.py), so the shell shares the palette without importing studio.
"""
from __future__ import annotations

import json
from functools import lru_cache

from . import PACKAGE_DIR

MODES = ("light", "dark")
MODE_NAMES = {"dark": "夜 · 墨青", "light": "晓 · 宣纸"}


@lru_cache(maxsize=1)
def _data():
    return json.loads((PACKAGE_DIR / "design" / "tokens.json").read_text(encoding="utf-8"))


def tokens(mode):
    """Every colour role for ``mode`` as a flat dict (palette, then shell roles)."""
    mode = mode if mode in MODES else "dark"
    data = _data()
    merged = dict(data["palettes"][mode])
    merged.update(data["shell"][mode])
    merged["mode"] = mode
    return merged


def other(mode):
    return "light" if mode == "dark" else "dark"


def rgba(hex_color, alpha):
    """QSS rgba() for ``hex_color`` at ``alpha`` in 0..1."""
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {int(round(alpha * 255))})"


def mix(a, b, t):
    """Blend two #RRGGBB colours (t = 0 gives a)."""
    pa = [int(a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    pb = [int(b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(pa, pb))
