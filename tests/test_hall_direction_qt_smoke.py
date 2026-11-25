# -*- coding: utf-8 -*-
"""Native Qt smoke test: run in a PySide6 Windows/Qt environment.

These checks are deliberately skipped on environments without the original
Studio Qt installation; a skipped check is not a validated GUI.
"""
from __future__ import annotations
import os
from pathlib import Path
import sys

import pytest

QtWidgets=pytest.importorskip("PySide6.QtWidgets")
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"studio"))

from hall_panel import HallPanel
from hall_direction_widget import HallDirectionFieldWidget
from hall_flux_interference import DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG


@pytest.fixture(scope="module")
def app():
    q=QtWidgets.QApplication.instance()
    if q is None:
        q=QtWidgets.QApplication([])
    yield q


def test_hall_tabs_and_invalid_clear(app):
    panel=HallPanel()
    panel.show()
    app.processEvents()
    assert panel.tabs.count()==2
    assert isinstance(panel.preview,HallDirectionFieldWidget)
    assert panel.tabs.tabText(0)=="三轴线束干涉"
    panel.update_data(None)
    app.processEvents()
    assert not panel.preview.snapshot.drawable
    assert panel.preview.snapshot.sample_count==0
    panel.preview._poll_timer.stop()
    panel.close()


def test_qt_sphere_drag_and_double_click(app):
    panel=HallPanel()
    panel.preview.yaw_deg=125
    panel.preview.pitch_deg=43
    from PySide6 import QtCore,QtGui
    e=QtGui.QMouseEvent(QtCore.QEvent.MouseButtonDblClick,
                        QtCore.QPointF(30,30),
                        QtCore.Qt.LeftButton,
                        QtCore.Qt.LeftButton,
                        QtCore.Qt.NoModifier)
    panel.preview.mouseDoubleClickEvent(e)
    assert panel.preview.yaw_deg==DEFAULT_PAPER_YAW_DEG
    assert panel.preview.pitch_deg==DEFAULT_PAPER_PITCH_DEG
    panel.preview._poll_timer.stop()
    panel.close()


def test_qt_static_reference_and_component_colors(app):
    panel=HallPanel()
    preview=panel.preview
    preview.resize(700,430)
    app.processEvents()
    from hall_axis_synthesis import build_axis_synthesis,scene_primitives
    state=build_axis_synthesis(preview.model.snapshot())
    scene=scene_primitives(state)
    assert any(item['tag']=='paper' for item in scene['scene'])
    assert any(item['tag']=='brush-wood' for item in scene['scene'])
    assert not any(item['tag'].startswith('latest-') for item in scene['scene'])
    preview._poll_timer.stop()
    panel.close()


def test_qt_interference_defaults_and_visual_cache(app):
    preview=HallDirectionFieldWidget()
    assert preview.show_coupling
    assert preview.show_axes==[True,True,True]
    preview.resize(760,460)
    preview.show()
    app.processEvents()
    key=preview._scene_cache_key
    assert key is not None and preview._scene_cache_pixmap is not None
    preview.update()
    app.processEvents()
    assert preview._scene_cache_key==key
    preview._poll_timer.stop()
    preview.close()


def test_qt_paint_and_paper_reset_regression(app):
    """Must render native QWidget: catches paintEvent TypeError in v3.1."""
    preview=HallDirectionFieldWidget()
    preview.resize(780,520)
    preview.show()
    app.processEvents()
    assert preview.yaw_deg==DEFAULT_PAPER_YAW_DEG
    assert preview.pitch_deg==DEFAULT_PAPER_PITCH_DEG
    assert preview._scene_cache_data is not None
    assert preview._scene_cache_data['paper_orientation']['default_aligned']
    # Trigger a second real paint, including the legend loop.
    img=preview.grab().toImage()
    assert not img.isNull()
    preview._poll_timer.stop()
    preview.close()


def test_v6_oblique_is_opt_in_only_and_keeps_v31_primary_camera(app):
    preview=HallDirectionFieldWidget()
    preview.resize(825,520)
    preview.show()
    app.processEvents()
    assert not preview.show_oblique  # no inset by default
    assert preview._scene_cache_oblique is None
    assert preview.yaw_deg==DEFAULT_PAPER_YAW_DEG
    assert preview.pitch_deg==DEFAULT_PAPER_PITCH_DEG
    # Exercise the actual optional Qt paint path, rather than source inspection.
    preview.show_oblique=True
    preview.update()
    app.processEvents()
    assert preview._scene_cache_oblique is not None
    assert preview._scene_cache_data['paper_orientation']['default_aligned']
    preview._poll_timer.stop()
    preview.close()
