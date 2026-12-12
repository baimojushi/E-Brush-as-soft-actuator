"""Ink journey stage: every chapter paints, offscreen, with no hardware."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6 import QtCore, QtGui  # noqa: E402

import journey as J  # noqa: E402
import journey_stage as S  # noqa: E402
import papercut_art as A  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
GATHER = J.GatherProgress(1650, 150, 22.0, 60.0, 16)
VIEWS = {
    J.REST: J.JourneyView(J.REST, 0.0, None),
    J.WAKE: J.JourneyView(J.WAKE, 0.0, None),
    J.WALK: J.JourneyView(J.WALK, 0.0, None, speed=1.0),
    J.HEADWIND: J.JourneyView(J.HEADWIND, 0.0, None, speed=0.45),
    J.GATHER: J.JourneyView(J.GATHER, 0.0, None, speed=1.0, gather=GATHER),
    J.ARRIVE: J.JourneyView(J.ARRIVE, 0.0, None, outcome={"frames": 2400}),
    J.SCATTER: J.JourneyView(J.SCATTER, 0.0, None),
}


def _image(w=760, h=92):
    img = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32_Premultiplied)
    img.fill(QtGui.QColor("#0B1518"))
    return img


@pytest.mark.parametrize("mode", ["dark", "light"])
@pytest.mark.parametrize("chapter", J.ORDER)
def test_every_chapter_paints_something(chapter, mode):
    stage = S.JourneyStage()
    stage.set_view(VIEWS[chapter], 0.0)
    img = _image()
    p = QtGui.QPainter(img)
    stage.paint(p, QtCore.QRectF(0, 0, 760, 92), mode, 1.5, focus=(200, 700))
    p.end()
    # the characters' brush ink must be on screen in every chapter
    ink = QtGui.QColor(A.PALETTES[mode]["ink"])

    def near(c):
        return abs(c.red() - ink.red()) + abs(c.green() - ink.green()) + abs(c.blue() - ink.blue()) < 60

    hits = sum(1 for x in range(200, 700) for y in range(0, 92) if near(QtGui.QColor(img.pixel(x, y))))
    assert hits > 60, (chapter, hits)


def test_still_picture_when_motion_is_off_is_deterministic():
    imgs = []
    for t in (0.3, 7.9):
        stage = S.JourneyStage()
        stage.set_view(VIEWS[J.WALK], 0.0)
        img = _image()
        p = QtGui.QPainter(img)
        stage.paint(p, QtCore.QRectF(0, 0, 760, 92), "dark", t, animate=False)
        p.end()
        imgs.append(img)
    assert imgs[0] == imgs[1]


def test_time_is_quantised_to_the_stage_cadence():
    f = S.FPS
    assert S.frame_of(0.0) == 0 and S.frame_of(1 / f - 1e-6) == 0 and S.frame_of(1 / f + 1e-6) == 1
    assert S.quantise(0.95) == pytest.approx(S.frame_of(0.95) / f)


def test_chapter_change_blends_from_the_previous_pose():
    stage = S.JourneyStage()
    stage.set_view(VIEWS[J.REST], 0.0)
    stage.set_view(J.JourneyView(J.WALK, 1.0, J.REST, speed=1.0), 1.0)
    img = _image()
    p = QtGui.QPainter(img)
    stage.paint(p, QtCore.QRectF(0, 0, 760, 92), "dark", 1.2)     # halfway through the blend
    p.end()
    assert stage._prev_view.chapter == J.REST and stage.view.chapter == J.WALK


def test_hill_tiles_have_no_seam_spikes():
    for layer in range(3):
        cut = A.hill_cut(900, 420, layer, seed=9)
        top = min(A.hill_crest(900, 420, layer, x) for x in range(0, 900, 3))
        for v in range(A.BOIL_VARIANTS):
            # tufts are at most ~8 px and the hand-cut wobble ~2 px
            assert cut.path(v).boundingRect().top() > top - 12


def test_seeds_and_tag_come_from_logged_frames():
    view = VIEWS[J.GATHER]
    assert S._tag_line(view) == "16 粒 · 1650 帧"
    assert S._tag_line(VIEWS[J.ARRIVE]) == "2400 帧 · 已存"


def test_opening_paints_every_beat():
    scene = S.OpeningScene()
    for t in (0.0, 0.6, 1.5, 2.4, 2.9, 3.4, 4.2, scene.DURATION - 0.01):
        img = _image(640, 400)
        p = QtGui.QPainter(img)
        scene.paint(p, QtCore.QRectF(0, 0, 640, 400), "dark", t)
        p.end()


def test_header_frame_cost_is_small():
    stage = S.JourneyStage()
    stage.set_view(VIEWS[J.GATHER], 0.0)
    img = _image(1100, 92)
    p = QtGui.QPainter(img)
    for k in range(6):                                        # warm caches
        stage.paint(p, QtCore.QRectF(0, 0, 1100, 92), "dark", k / 12)
    start = time.perf_counter()
    for k in range(24):
        stage.paint(p, QtCore.QRectF(0, 0, 1100, 92), "dark", 1 + k / 12, focus=(260, 900))
    per_frame = (time.perf_counter() - start) / 24
    p.end()
    assert per_frame < 0.040, per_frame       # the cadence budget is 1000/S.FPS ms per frame


def _goat_pose(**extra):
    return {"x": 200.0, "y": 300.0, "scale": 2.0, **S.goat_stand(), **extra}


def test_figures_are_written_in_ink_not_paper():
    goat, marten = A.make_goat(), A.make_marten()
    assert isinstance(goat, A.InkPuppet) and isinstance(marten, A.InkPuppet)
    marks, world, vis, _v = goat.marks(_goat_pose())
    roles = {m.role for m in marks}
    assert "ink" in roles and "ochre" in roles                # lines and the horns
    assert all(len(p) >= 3 for m in marks for p in m.polys)
    assert "basket" not in vis                                # no pack unless asked


def test_strokes_follow_the_joints():
    goat = A.make_goat()
    a, *_ = goat.marks(_goat_pose(head=0.0), frame=0)
    b, *_ = goat.marks(_goat_pose(head=30.0), frame=0)
    # the long back line runs into the neck, so bending the neck moves its end
    end_a = a[0].polys[0].max(axis=0)
    end_b = b[0].polys[0].max(axis=0)
    assert abs(end_a[1] - end_b[1]) > 5 or abs(end_a[0] - end_b[0]) > 5


def test_legs_are_solved_from_anatomy_not_pinned_pieces():
    goat, marten = A.make_goat(), A.make_marten()
    assert not any("upper" in n or "hoof" in n for n in goat.pieces)
    assert not any(n in ("front", "hind", "front_far", "hind_far") for n in marten.pieces)
    standing, *_ = goat.marks(_goat_pose())
    lying, *_ = goat.marks({"x": 200.0, "y": 300.0, "scale": 2.0, **S.goat_lie()})
    assert len(standing) == len(lying)                      # folded, not hidden


def test_planted_hooves_touch_the_ground_line():
    goat = A.make_goat()
    marks, *_ = goat.marks({"x": 200.0, "y": 300.0, "scale": 2.0, **S.goat_stand(), "boil": False})
    lowest = max(float(p[:, 1].max()) for m in marks for p in m.polys)
    assert abs(lowest - 300.0) < 1.5


def test_ink_breathes_between_frames_but_is_stable_within_one():
    marten = A.make_marten()
    pose = {"x": 100.0, "y": 100.0, "scale": 2.0, **S.marten_run(0.2), "boil": False}
    a, *_ = marten.marks(pose, frame=0)
    b, *_ = marten.marks(pose, frame=1)          # same film frame pair -> same texture
    c, *_ = marten.marks(pose, frame=2)          # next pair -> another texture
    assert all((p == q).all() for m, n in zip(a, b) for p, q in zip(m.polys, n.polys))
    assert any(len(m.polys) != len(n.polys) or not (m.polys[0] == n.polys[0]).all() for m, n in zip(a, c))


def test_spilled_basket_paints():
    img = _image(200, 120)
    p = QtGui.QPainter(img)
    t = QtGui.QTransform()
    t.translate(100, 80)
    t.rotate(-104)
    t.scale(2, 2)
    A.draw_ink_basket(p, "light", t, 2.0, frame=3)
    p.end()
