"""Every wizard stage must carry plain-language operator guidance.

Regression target: the panel used to show only a terse definition line plus a
one-line status, which was not actionable. `STAGE_HELP` must cover every stage
in both reference modes, and `update_state` must surface it.

Run from repo root:  python -m pytest tests/test_pose_calibration_help.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

pytest.importorskip("PySide6")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pose_calibration_ui import STAGE_HELP, PoseCalibrationPanel  # noqa: E402


STAGES = ("IDLE", "ON_STAND", "PICK_UP", "UP_R0", "X_TEST",
          "Y_TEST", "ROLL_TEST", "REVIEW", "COMMITTED")


@pytest.mark.parametrize("mode", ["upright", "flat"])
@pytest.mark.parametrize("stage", STAGES)
def test_every_stage_has_guidance(mode, stage):
    text = STAGE_HELP.get((stage, mode), "")
    assert text.strip(), f"missing guidance for {stage}/{mode}"


def test_guidance_is_action_oriented_not_just_a_label():
    for key, text in STAGE_HELP.items():
        assert len(text) >= 8, f"too terse: {key}"


@pytest.fixture(scope="module")
def qapp():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield app


def test_panel_updates_stage_help(qapp):
    panel = PoseCalibrationPanel()
    try:
        panel.update_state({"stage": "UP_R0", "message": "Ready",
                            "reference_mode": "horizontal"})
        assert "引脚排" in panel.stage_help.text()
        assert "平放" in panel.stage_help.text()

        panel.update_state({"stage": "UP_R0", "message": "Ready",
                            "reference_mode": "vertical"})
        assert "竖直" in panel.stage_help.text()
        assert "引脚排" in panel.stage_help.text()
    finally:
        panel.deleteLater()


def test_definition_explains_why_confirmation_is_needed(qapp):
    panel = PoseCalibrationPanel()
    try:
        panel.update_state({"stage": "IDLE", "message": "Ready",
                            "reference_mode": "vertical"})
        text = panel.definition.text()
        assert "零位" in text
        assert "为什么" in text
    finally:
        panel.deleteLater()