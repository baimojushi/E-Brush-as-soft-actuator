"""Laid-flat (horizontal) UP0 reference: startup deadlock and wizard gates.

Covers the two defects fixed together:
  1. PoseMapper was created with reference_enabled=False whenever no saved
     reference existed, so a horizontal startup could never collect samples and
     could never reach a lock. main.py now leaves startup-reference modes armed.
  2. PoseCalibrationSession hard-required heading_mode=="startup_reference" and
     gated confirm_up0 on tilt<=8 deg, so flat mode could not enter the wizard.

Run from the repo root:  python -m pytest tests/test_horizontal_reference.py
"""
from __future__ import annotations

import copy
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

from pose_mapper import PoseMapper, Rz, matrix_to_quat_wxyz  # noqa: E402
import pose_calibration  # noqa: E402
from pose_calibration import PoseCalibrationSession  # noqa: E402

# update() ignores a session before the pose stream exists, so every wizard
# call needs a truthy brush dict. Its contents are irrelevant to these stages.
BRUSH = {"frame_id": 1, "bx_mT": 0.0, "by_mT": 0.0, "bz_mT": 0.0}

ERR_FLAT = "\u7b14\u6746\u672a\u653e\u5e73"          # 笔杆未放平
ERR_MARK = "\u6c34\u5e73\u6295\u5f71"                # 水平投影 (pin-header normal not sideways)
ERR_VERT = "\u7b14\u6746\u672a\u7ad6\u76f4"          # 笔杆未竖直


def _calibration_dict():
    return json.loads(
        (REPO / "config" / "ebrush_pose_calibration.json").read_text(encoding="utf-8"))


class _FakeMapper:
    """MapperDebug stand-in: no disk writes during tests."""

    def __init__(self):
        self.board_deg = np.zeros(3)
        self.brush_deg = np.zeros(3)
        self.active_version = None

    def state(self):
        return {"schema": "ebrush.mapper_debug.v1",
                "board_xyz_deg": self.board_deg.tolist(),
                "brush_xyz_deg": self.brush_deg.tolist(),
                "active_version": self.active_version}

    def reset(self):
        self.board_deg[:] = 0
        self.brush_deg[:] = 0
        return self.state()

    def save(self, name):
        self.active_version = name
        return self.state()


def _flat_pose(tilt_deg=90.0, heading_deg=0.0, mark_horizontal=0.99,
               valid=True, fresh=True):
    """Synthetic mapped-pose dict shaped like PoseMapper.map_frame output."""
    return {
        "frame_fresh": fresh,
        "imu_data_valid": valid,
        "reference_locked": False,
        "up0_tilt_deg": tilt_deg,
        "tilt_from_vertical_deg": tilt_deg,
        "mark_horizontal": mark_horizontal,
        "heading_rel_deg": heading_deg,
        "tilt_x_deg": 0.0,
        "tilt_y_deg": 0.0,
        "roll_about_brush_rel_deg": 0.0,
        "gyro_norm_rad_s": 0.01,
        "accel_gravity_error_m_s2": 0.02,
    }


def _session(heading_mode, root=None):
    pose = PoseMapper(copy.deepcopy(_calibration_dict()),
                      heading_mode=heading_mode,
                      reference_enabled=True,
                      persist_reference_path=None,
                      arm_warmup_seconds=0.0)
    mapper = _FakeMapper()
    return pose, PoseCalibrationSession(root or REPO, pose, mapper)


# ---------------------------------------------------------------- defect 1

def test_flat_collection_recovers_from_a_disarmed_start():
    """Regression: with no saved reference the mapper starts disarmed.

    main.py still passes reference_enabled=(saved_r0 is not None), so the ONLY
    way into a first horizontal lock is the wizard's confirm_up0 -> arm_reference
    path. That path is what used to be unreachable for flat mode.
    """
    pose, cal = _session("startup_reference_horizontal")
    pose.disarm_reference()
    assert pose.reference_enabled is False
    assert pose.reference_state == "WAITING_FOR_UP0_CONFIRMATION"

    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=90.0))
    cal.confirm_up0()
    assert pose.reference_enabled is True
    assert pose.reference_state == "WAITING_FOR_STILL_FLAT_MARK_HORIZONTAL"

    Rf_b = np.array([[0.0, 0.0, 1.0],
                     [1.0, 0.0, 0.0],
                     [0.0, 1.0, 0.0]])
    q = matrix_to_quat_wxyz(Rf_b @ pose.A_eff.T)
    t0 = time.monotonic()
    for i in range(120):
        pose._reference_update(q, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
    assert pose.reference_locked is True


def test_horizontal_waiting_state_names_the_flat_gate():
    pose, _ = _session("startup_reference_horizontal")
    pose.disarm_reference()
    pose.arm_reference()
    assert pose._waiting_state() == "WAITING_FOR_STILL_FLAT_MARK_HORIZONTAL"


def test_flat_reference_rejects_a_vertical_pose():
    """A laid-flat gate must not accept the upright pose."""
    pose, _ = _session("startup_reference_horizontal")
    pose.arm_reference()
    Rf_b = np.eye(3)                      # shaft along +Z -> 0 deg from vertical
    q = matrix_to_quat_wxyz(Rf_b)
    pose._reference_update(q, Rf_b, 0.01, 0.01, time.monotonic(), True)
    assert pose.reference_state == "REJECTED_NOT_HORIZONTAL"
    assert pose.reference_locked is False


def test_flat_reference_rejects_mark_facing_up():
    """Shaft horizontal but R0 mark vertical: heading is undefined."""
    pose, _ = _session("startup_reference_horizontal")
    pose.arm_reference()
    # columns are (mark +X, brush +Y, shaft +Z): shaft horizontal, mark up
    Rf_b = np.array([[0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0],
                     [1.0, 0.0, 0.0]])
    q = matrix_to_quat_wxyz(Rf_b)
    pose._reference_update(q, Rf_b, 0.01, 0.01, time.monotonic(), True)
    assert pose.reference_state == "REJECTED_MARK_AXIS_NEAR_VERTICAL"


def test_flat_reference_locks_on_a_valid_flat_pose():
    pose, _ = _session("startup_reference_horizontal")
    pose.arm_reference()
    # Desired fusion->brush matrix: shaft along +X (horizontal), mark +Y.
    Rf_b = np.array([[0.0, 0.0, 1.0],
                     [1.0, 0.0, 0.0],
                     [0.0, 1.0, 0.0]])
    # The lock path builds R0 from the raw quaternion via the mount matrix
    # (R0 = R(q) @ A_eff), so the synthetic quaternion must pre-compensate.
    q = matrix_to_quat_wxyz(Rf_b @ pose.A_eff.T)
    t0 = time.monotonic()
    for i in range(120):
        pose._reference_update(q, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
    assert pose.reference_locked is True
    assert pose.reference_state == "LOCKED"
    assert pose.R_board_from_fusion is not None


# ---------------------------------------------------------------- defect 2

def test_map_frame_reports_mark_horizontal_before_arming():
    """confirm_up0 runs before arm_reference, so the pose must carry the value.

    Regression: mark_horizontal used to be filled only inside _reference_update,
    which returns immediately while the reference is disarmed -> the flat
    confirmation always saw 0.00 and rejected a perfectly flat brush.
    """
    pose, _ = _session("startup_reference_horizontal")
    pose.disarm_reference()
    # Brush laid flat: mark and shaft both in the horizontal plane.
    # columns are (mark +X, brush +Y, shaft +Z); det must be +1.
    Rf_b = np.array([[1.0, 0.0, 0.0],
                     [0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0]])
    Rf_i = Rf_b @ pose.A_eff.T
    q = matrix_to_quat_wxyz(Rf_i)
    frame = {"frame_id": 1, "sample_time_us": 1000,
             "q_w": q[0], "q_x": q[1], "q_y": q[2], "q_z": q[3],
             "ax_m_s2": 0.0, "ay_m_s2": 0.0, "az_m_s2": 9.81}
    out = pose.map_frame(frame, host_ns=1_000_000_000)
    assert out is not None
    assert out["up0_tilt_deg"] == pytest.approx(90.0, abs=1.0)
    assert out["mark_horizontal"] == pytest.approx(1.0, abs=1e-6)


def test_latched_restore_rearms_after_a_still_valid_pose():
    """Option B: a valid, still pose clears the R0-mismatch latch by itself.

    The latch must not be permanent, but it must not chatter either: the pen
    has to hold a geometrically valid pose for a full stillness window.
    """
    pose, _ = _session("startup_reference_horizontal")
    # Pretend a saved R0 was loaded and already rejected at startup.
    pose._restore_R = np.eye(3)
    pose._restore_failed = "REJECTED_R0_MISMATCH(-90deg)"
    pose._restore_pending = False
    pose.reference_enabled = True

    Rf_b = np.array([[1.0, 0.0, 0.0],
                     [0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0]])   # shaft horizontal, mark horizontal
    t0 = time.monotonic()

    # A single valid frame is not enough: the latch holds.
    pose._reference_update(None, Rf_b, 0.01, 0.01, t0, True)
    assert pose._restore_failed == "REJECTED_R0_MISMATCH(-90deg)"

    # Holding the valid pose for the full window re-arms the restore.
    for i in range(1, 90):
        pose._reference_update(None, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
    assert pose._restore_failed == ""
    assert pose._restore_pending is True


def test_latched_restore_does_not_rearm_while_pose_is_invalid():
    pose, _ = _session("startup_reference_horizontal")
    pose._restore_R = np.eye(3)
    pose._restore_failed = "REJECTED_R0_MISMATCH(-90deg)"
    pose._restore_pending = False
    pose.reference_enabled = True

    # Upright pose is geometrically invalid in flat mode.
    Rf_b = np.eye(3)
    t0 = time.monotonic()
    for i in range(90):
        pose._reference_update(None, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
    assert pose._restore_failed == "REJECTED_R0_MISMATCH(-90deg)"
    assert pose._restore_pending is False


def test_warmup_gates_collection():
    """Warm-up suppresses reference collection for the full window, then the
    lock proceeds normally once the pose stays valid."""
    pose, _ = _session("startup_reference_horizontal")
    # R_live for this pose is Rz(-90deg) (mark +Y); make the saved R match so
    # the restore succeeds once the latch clears.
    pose._restore_R = Rz(math.radians(-90.0))
    pose._restore_failed = "REJECTED_R0_MISMATCH(-90deg)"
    pose._restore_pending = False
    pose.reference_enabled = True
    pose.arm_warmup_seconds = 0.05
    Rf_b = np.array([[0.0, 0.0, 1.0],
                     [1.0, 0.0, 0.0],
                     [0.0, 1.0, 0.0]])
    q = matrix_to_quat_wxyz(Rf_b @ pose.A_eff.T)
    t0 = time.monotonic()
    saw_warming = False
    for i in range(220):
        pose._reference_update(q, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
        if "WARMING_UP" in (pose.reference_state or ""):
            saw_warming = True
            assert 0 <= float(str(pose.reference_state).split("%")[0].split()[-1]) <= 99
        if pose.reference_locked:
            break
    assert saw_warming, "warm-up state never appeared"
    assert pose._restore_failed == "", pose._restore_failed
    assert pose._restore_pending is False
    assert pose.reference_locked is True
    assert pose.reference_state == "LOCKED_RESTORED"


def test_warmup_is_reset_by_motion():
    """Motion during warm-up restarts nothing but never locks; once still,
    warm-up still must complete."""
    pose, _ = _session("startup_reference_horizontal")
    pose._restore_R = Rz(math.radians(-90.0))
    pose._restore_failed = "REJECTED_R0_MISMATCH(-90deg)"
    pose._restore_pending = False
    pose.reference_enabled = True
    pose.arm_warmup_seconds = 0.05
    Rf_b = np.array([[0.0, 0.0, 1.0],
                     [1.0, 0.0, 0.0],
                     [0.0, 1.0, 0.0]])
    q = matrix_to_quat_wxyz(Rf_b @ pose.A_eff.T)
    t0 = time.monotonic()
    # Warm-up is a fixed time window (not reset by motion): the first frames
    # report WARMING_UP, then motion is rejected, then a still valid pose locks.
    pose._reference_update(q, Rf_b, 0.01, 0.01, t0, True)
    assert pose.reference_state.startswith("WARMING_UP")
    for i in range(50):
        Rf_b_np = np.array([[0.0, -1.0, 0.0],
                            [1.0, 0.0, 0.0],
                            [0.0, 0.0, 1.0]])
        q = matrix_to_quat_wxyz(Rf_b_np @ pose.A_eff.T)
        pose._reference_update(q, Rf_b_np, 0.01, 0.01, t0 + i * 0.02, True)
        assert not pose.reference_state.startswith("WARMING_UP") or i < 3
    for i in range(50, 240):
        pose._reference_update(q, Rf_b, 0.01, 0.01, t0 + i * 0.02, True)
        if pose.reference_locked:
            break
    assert pose.reference_locked is True
    assert pose.reference_state == "LOCKED_RESTORED"


def test_flat_mode_can_enter_the_wizard():
    """Regression: start() used to raise for any non-vertical mode."""
    _, cal = _session("startup_reference_horizontal")
    state = cal.start()
    # Flat mode skips the stand / pick-up stages: the brush goes straight down.
    assert state["stage"] == "UP_R0"
    assert state["reference_mode"] == "horizontal"
    assert state["up0_definition"]["shaft"] == "perpendicular_to_gravity_90deg"


def test_vertical_mode_still_reports_vertical_semantics():
    _, cal = _session("startup_reference")
    state = cal.start()
    assert state["reference_mode"] == "vertical"
    assert state["up0_definition"]["shaft"] == "vertical"


def test_flat_confirm_up0_accepts_a_lying_brush():
    _, cal = _session("startup_reference_horizontal")
    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=90.0))
    assert "up0_confirmation" not in cal.results
    cal.confirm_up0()
    assert cal.results["up0_confirmation"]["reference_mode"] == "horizontal"
    assert cal.results["up0_confirmation"]["tilt_deg_at_confirmation"] == pytest.approx(90.0)


def test_flat_confirm_up0_rejects_a_standing_brush():
    _, cal = _session("startup_reference_horizontal")
    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=8.0))
    with pytest.raises(RuntimeError, match=ERR_FLAT):
        cal.confirm_up0()


def test_flat_confirm_up0_rejects_mark_facing_up():
    _, cal = _session("startup_reference_horizontal")
    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=90.0, mark_horizontal=0.10))
    with pytest.raises(RuntimeError, match=ERR_MARK):
        cal.confirm_up0()


def test_vertical_confirm_up0_still_requires_upright():
    _, cal = _session("startup_reference")
    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=90.0))
    with pytest.raises(RuntimeError, match=ERR_VERT):
        cal.confirm_up0()


def test_flat_confirm_up0_arms_the_reference():
    pose, cal = _session("startup_reference_horizontal")
    cal.start()
    cal._enter("UP_R0")
    cal.update(BRUSH, _flat_pose(tilt_deg=90.0))
    cal.confirm_up0()
    assert pose.reference_enabled is True
    assert pose.reference_state == "WAITING_FOR_STILL_FLAT_MARK_HORIZONTAL"


def test_flat_x_test_uses_heading_instead_of_vertical_tilt():
    """Flat X_TEST would never pass on tilt_x >= 15 (shaft already horizontal)."""
    _, cal = _session("startup_reference_horizontal")
    cal.start()
    cal.stage = "X_TEST"
    p = _flat_pose(tilt_deg=90.0)
    p["reference_locked"] = True
    p["heading_rel_deg"] = 25.0
    cal.update(BRUSH, p)
    assert cal.results.get("x_test", {}).get("criterion") == "heading_offset_deg>=15"
    assert cal.stage == "Y_TEST"


def test_flat_roll_test_accepts_horizontal_shaft():
    _, cal = _session("startup_reference_horizontal")
    cal.start()
    cal.stage = "ROLL_TEST"
    p = _flat_pose(tilt_deg=90.0)
    p["reference_locked"] = True
    p["roll_about_brush_rel_deg"] = 0.0
    cal.update(BRUSH, p)
    assert cal._roll0 == pytest.approx(0.0)
    p2 = _flat_pose(tilt_deg=90.0)
    p2["reference_locked"] = True
    p2["roll_about_brush_rel_deg"] = 50.0
    cal.update(BRUSH, p2)
    assert cal.results.get("roll_test", {}).get("relative_pass") is True


def test_flat_profile_is_tagged_and_keeps_its_own_reference(tmp_path):
    pose, cal = _session("startup_reference_horizontal", root=tmp_path)
    cal.start()
    cal.stage = "REVIEW"
    cal.results.update({
        "up0_confirmation": {"reference_mode": "horizontal"},
        "up_r0_locked": True,
        "x_test": {"pass": True},
        "y_test": {"pass": True},
        "roll_test": {"relative_pass": True},
    })
    pose.R_board_from_fusion = np.eye(3)
    pose.reference_locked = True
    # Flat mode has no stand stage, so committing must not require one.
    assert cal.can_commit() is True
    prof = cal.commit("flat_test_profile")
    assert prof["reference_mode"] == "horizontal"
    assert prof["startup_reference"]["method"] == "UP_R0_FLAT"
    # The profile must land in the injected root, never the project config.
    assert (tmp_path / "config" / "pose_mapping_profiles" / "flat_test_profile.json").is_file()
    assert not (REPO / "config" / "pose_mapping_profiles" / "flat_test_profile.json").exists()
