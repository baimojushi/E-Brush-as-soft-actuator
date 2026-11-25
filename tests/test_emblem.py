"""The opening page's emblem: the supplied artwork, shipped as an asset."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from PySide6 import QtCore, QtGui  # noqa: E402

import emblem as E  # noqa: E402
import journey_stage as S  # noqa: E402


def _image(w, h):
    img = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32_Premultiplied)
    img.fill(QtGui.QColor(0, 0, 0, 0))
    return img


def test_both_variants_ship_as_assets():
    for mode in ("light", "dark"):
        assert E.path_for(mode).exists()
        art = E.image(mode)
        assert not art.isNull() and art.width() == art.height() >= 512


def test_artwork_is_painted_not_generated():
    # the emblem must come from the shipped drawing, not from the puppet rig
    src = (Path(__file__).resolve().parents[1] / "studio" / "emblem.py").read_text(encoding="utf-8")
    assert "papercut_art" not in src and "anatomy" not in src


def _alpha(art, x, y):
    return (art.pixel(int(x), int(y)) >> 24) & 0xFF


def test_only_the_disc_and_its_ring_are_opaque():
    """Everything outside the disc is transparent -- including the band under
    the ring of stars, where the original artwork carried a solid card."""
    import math

    art = E.image("light")
    n = art.width()
    c = n / 2.0
    disc_r = n * (E.DISC_R / E.SOURCE_SIZE)
    ring_r = n * (E.RING_R / E.SOURCE_SIZE)

    assert _alpha(art, c, c) > 200                         # the disc itself
    for x, y in ((2, 2), (n - 3, 2), (2, n - 3), (n - 3, n - 3)):
        assert _alpha(art, x, y) < 8                       # the corners

    # halfway between the disc edge and the stars, between two stars, there
    # must be nothing at all: no card, no cream, no leftover background
    gap_r = (disc_r + ring_r) / 2
    clear = 0
    for i in range(E.STAR_N):
        a = 2 * math.pi * (i + 0.5) / E.STAR_N - math.pi / 2
        x, y = c + gap_r * math.cos(a), c + gap_r * math.sin(a)
        if _alpha(art, x, y) < 8:
            clear += 1
    assert clear >= E.STAR_N - 6                           # allow the HUD ticks


def test_the_ring_is_stars_not_plain_dots():
    """A star is a concave four-point sparkle: along the ring it is wide, and
    a little off the ring (diagonally) it has already thinned away.  A plain
    round dot would still be solid there."""
    import math

    art = E.image("light")
    n = art.width()
    c = n / 2.0
    ring_r = n * (E.RING_R / E.SOURCE_SIZE)
    on_axis = off_axis = 0
    for i in range(0, E.STAR_N, 2):                        # the large stars
        a = 2 * math.pi * i / E.STAR_N - math.pi / 2
        cx, cy = c + ring_r * math.cos(a), c + ring_r * math.sin(a)
        if _alpha(art, cx, cy) > 120:
            on_axis += 1
        d = n * (6.0 / E.SOURCE_SIZE) * 1.4
        if _alpha(art, cx + d, cy + d) > 120:              # diagonal of the star
            off_axis += 1
    assert on_axis >= E.STAR_N // 2 - 2
    assert off_axis <= on_axis // 3


def test_draw_centres_the_emblem_in_the_rect():
    img = _image(400, 300)
    p = QtGui.QPainter(img)
    box = E.draw(p, QtCore.QRectF(0, 0, 400, 300), "light", scale=0.8)
    p.end()
    assert abs(box.center().x() - 200) < 1.0
    assert abs(box.width() - box.height()) < 1e-6
    assert box.width() <= 300 * 0.8 + 1e-6


def test_opening_shows_the_emblem_and_paints_every_beat():
    scene = S.OpeningScene()
    for mode in ("light", "dark"):
        for t in (0.0, 0.6, 1.5, 2.4, 3.2, 4.2, scene.DURATION - 0.01):
            img = _image(640, 400)
            p = QtGui.QPainter(img)
            scene.paint(p, QtCore.QRectF(0, 0, 640, 400), mode, t)
            p.end()


def test_opening_has_the_emblem_on_screen_once_it_is_in():
    scene = S.OpeningScene()
    img = _image(640, 400)
    p = QtGui.QPainter(img)
    scene.paint(p, QtCore.QRectF(0, 0, 640, 400), "light", 3.0)
    p.end()
    # the cinnabar dot of the artwork should be somewhere in the upper middle
    found = False
    for x in range(260, 420, 2):
        for y in range(40, 160, 2):
            c = QtGui.QColor(img.pixel(x, y))
            if c.red() > 140 and c.green() < 110 and c.blue() < 95:
                found = True
    assert found


def test_the_cloud_scroll_is_gone_from_the_goats_flank():
    """The ochre 云纹 curl was removed; that part of the flank is now plain
    paper.  (The marten and the horns are still ochre, so this looks only at
    the flank's own box, in the artwork's coordinates.)"""
    art = E.image("light")
    k = art.width() / E.SOURCE_SIZE
    ochre = 0
    for x in range(int(200 * k), int(500 * k), 2):
        for y in range(int(660 * k), int(820 * k), 2):
            px = art.pixel(x, y)
            r, g, b = (px >> 16) & 0xFF, (px >> 8) & 0xFF, px & 0xFF
            if r > 120 and r - b > 55 and g < r - 20:
                ochre += 1
    assert ochre < 30, ochre
