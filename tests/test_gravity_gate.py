"""Gravity-direction gate: a pose that only 'looks' flat must not pass.

The scalar tilt gate accepts anything within 90卤10 deg. The gravity gate compares
the measured gravity DIRECTION against the ideal one for the target pose, which
also constrains the mark's elevation.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

from pose_mapper import PoseMapper, matrix_to_quat_wxyz  # noqa: E402
import pose_calibration  # noqa: E402
from pose_calibration import PoseCalibrationSession  # noqa: E402


class _Mapper:
    def state(self):
        return {"board_xyz_deg": [0, 0, 0], "brush_xyz_deg": [0, 0, 0]}

    def reset(self):
        return self.state()

    def save(self, name):
        return self.state()


def _calib():
    return json.loads((REPO / "config" / "ebrush_pose_calibration.json").read_text(encoding="utf-8"))


BRUSH = {"frame_id": 1}


def _raw_for(a_cal, calib):
    """Invert a_cal = C @ (a_raw - bias) so map_frame sees the wanted gravity."""
    C = np.asarray(calib["accelerometer"]["C"], float)
    bias = np.asarray(calib["accelerometer"]["bias_m_s2"], float)
    return np.linalg.solve(C, np.asarray(a_cal, float)) + bias


def _pose_for(Rf_b, a_cal, calib, pose):
    """Build a frame dict whose IMU-frame calibration matrix maps to Rf_b.

    map_frame recomputes Rf_b = Rf_i @ A_eff, so the quaternion must encode
    Rf_i = Rf_b @ A_eff.T.
    """
    q = matrix_to_quat_wxyz(Rf_b @ pose.A_eff.T)
    a_raw = _raw_for(a_cal, calib)
    return {
        "frame_id": 1, "sample_time_us": 1000, "device_status": 0xE0,
        "q_w": q[0], "q_x": q[1], "q_y": q[2], "q_z": q[3],
        "ax_m_s2": a_raw[0], "ay_m_s2": a_raw[1], "az_m_s2": a_raw[2],
        "gx_rad_s": 0.0, "gy_rad_s": 0.0, "gz_rad_s": 0.0,
    }


def test_gravity_error_is_reported_in_pose():
    calib = _calib()
    pose = PoseMapper(copy.deepcopy(calib),
                      heading_mode="startup_reference_horizontal",
                      reference_enabled=True, persist_reference_path=None)
    # Pen flat, mark horizontal; ideal up in IMU is A_eff[:,1].
    Rf_b = np.array([[1.0, 0.0, 0.0],
                     [0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0]])
    up = pose.A_eff[:, 1]
    f = _pose_for(Rf_b, up * 9.81, calib, pose)
    out = pose.map_frame(f, host_ns=1_000_000_000)
    assert out is not None
    assert "gravity_error_deg" in out
    assert out["gravity_error_deg"] < 1.0


def test_gravity_gate_rejects_a_wrong_pose():
    calib = _calib()
    pose = PoseMapper(copy.deepcopy(calib),
                      heading_mode="startup_reference_horizontal",
                      reference_enabled=True, persist_reference_path=None)
    cal = PoseCalibrationSession(REPO, pose, _Mapper())
    cal.start()
    cal._enter("UP_R0")

    # Flat pen, but gravity 30 deg away from the ideal direction.
    Rf_b = np.array([[1.0, 0.0, 0.0],
                     [0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0]])
    up = pose.A_eff[:, 1]
    a = (np.array([0.0, math.sin(math.radians(30)), math.cos(math.radians(30))])
         * 9.81)
    f = _pose_for(Rf_b, a, calib, pose)
    mapped = pose.map_frame(f, host_ns=1_000_000_000)
    cal.update(BRUSH, mapped)
    # The gate must reject; the message text is localised, so assert on behaviour.
    assert mapped["gravity_error_deg"] > 3.0
    with pytest.raises(RuntimeError):
        cal.confirm_up0()


def test_gravity_gate_passes_a_correct_pose():
    calib = _calib()
    pose = PoseMapper(copy.deepcopy(calib),
                      heading_mode="startup_reference_horizontal",
                      reference_enabled=True, persist_reference_path=None)
    cal = PoseCalibrationSession(REPO, pose, _Mapper())
    cal.start()
    cal._enter("UP_R0")
    Rf_b = np.array([[1.0, 0.0, 0.0],
                     [0.0, 0.0, 1.0],
                     [0.0, -1.0, 0.0]])
    up = pose.A_eff[:, 1]
    f = _pose_for(Rf_b, up * 9.81, calib, pose)
    mapped = pose.map_frame(f, host_ns=1_000_000_000)
    cal.update(BRUSH, mapped)
    cal.confirm_up0()
    assert cal.results["up0_confirmation"]["reference_mode"] == "horizontal"