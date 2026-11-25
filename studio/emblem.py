"""The studio emblem (程序徽记): the supplied hand-drawn logo artwork.

This is a painted image shipped with the app (``studio/assets/emblem_*.png``),
NOT generated from the puppet rig.  The drawing -- the goat curled round the
sleeping marten inside a dotted seal -- is the project's own artwork and is
used as drawn; only its colours were regraded, pixel for pixel, onto the
studio palette (ink-teal ground, rice-paper white, 泥金 ochre, and a cinnabar
dot where the original had a plain yellow sun), so that the opening page
matches the rest of the tool instead of reading as a warm food-brand seal.
``docs/GUI_JOURNEY_THEME_CN.md`` records the regrade.

Two variants are shipped: ``light`` keeps the paper card, ``dark`` lifts the
seal out of a night ground.
"""
from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui

ASSETS = Path(__file__).resolve().parent / "assets"

# geometry of the shipped artwork, in the source drawing's own pixels, so
# callers and tests can reason about it at any shipped size
# (see tools/make_emblem.py, which measures these off the original)
SOURCE_SIZE = 1254.0
DISC_R = 462.5                  # outer edge of the teal disc
RING_R = 512.42                 # radius the ring of stars sits on
STAR_N = 42
_CACHE: dict[str, QtGui.QImage] = {}


def path_for(mode: str) -> Path:
    return ASSETS / f"emblem_{'dark' if mode == 'dark' else 'light'}.png"


def image(mode: str = "light") -> QtGui.QImage:
    """The emblem artwork for ``mode`` (cached)."""
    key = "dark" if mode == "dark" else "light"
    img = _CACHE.get(key)
    if img is None:
        img = QtGui.QImage(str(path_for(key)))
        _CACHE[key] = img
    return img


def draw(painter, rect, mode="light", scale=1.0, alpha=1.0, dy=0.0):
    """Draw the emblem centred in ``rect`` (a QRectF), fitted to the smaller
    side, at ``scale`` of that fit.  Returns the square it occupied."""
    art = image(mode)
    if art.isNull() or alpha <= 0.0:
        return QtCore.QRectF()
    side = min(rect.width(), rect.height()) * scale
    if side <= 1:
        return QtCore.QRectF()
    target = QtCore.QRectF(rect.left() + (rect.width() - side) / 2,
                           rect.top() + (rect.height() - side) / 2 + dy, side, side)
    painter.save()
    painter.setOpacity(painter.opacity() * max(0.0, min(1.0, alpha)))
    painter.drawImage(target, art)
    painter.restore()
    return target
