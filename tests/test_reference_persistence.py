"""Vertical + horizontal start-pose persistence: two modes coexist.

Regression targets:
  * a committed horizontal profile must never become the vertical start pose,
    and vice versa (`_load_saved_reference` fallback is mode-checked);
  * commit() must write the active pointer as UTF-8 so a Chinese profile name
    survives a reload (str(Path) under cp936 produced mojibake).

Run from repo root:  python -m pytest tests/test_reference_persistence.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

import main as studio_main  # noqa: E402
from pose_calibration import PoseCalibrationSession  # noqa: E402
from pose_mapper import PoseMapper  # noqa: E402


def _make_profile(root: Path, name: str, mode: str) -> None:
    d = root / "config" / "pose_mapping_profiles"
    d.mkdir(parents=True, exist_ok=True)
    R = np.diag([1.0, -1.0, 1.0])
    (d / f"{name}.json").write_text(json.dumps({
        "schema": "ebrush.pose_mapping.v3",
        "name": name,
        "reference_mode": mode,
        "startup_reference": {
            "method": "UP_R0_FLAT" if mode == "horizontal" else "UP_R0",
            "R_board_from_fusion": R.tolist(),
        },
    }, ensure_ascii=False), encoding="utf-8")
    (root / "config" / "pose_mapping_profile_active.json").write_text(
        json.dumps({"active": name, "path": (d / f"{name}.json").as_posix()}),
        encoding="utf-8")


def _make_sidecar(root: Path, name: str) -> None:
    d = root / "runtime"
    d.mkdir(parents=True, exist_ok=True)
    R = np.eye(3)
    (d / name).write_text(json.dumps({"R_board_from_fusion": R.tolist()}),
                          encoding="utf-8")


def test_vertical_profile_is_not_leaked_into_horizontal(tmp_path):
    _make_profile(tmp_path, "vert_only", "vertical")
    assert studio_main._load_saved_reference(tmp_path, horizontal=False) is not None
    assert studio_main._load_saved_reference(tmp_path, horizontal=True) is None


def test_horizontal_profile_is_not_leaked_into_vertical(tmp_path):
    _make_profile(tmp_path, "flat_only", "horizontal")
    assert studio_main._load_saved_reference(tmp_path, horizontal=True) is not None
    assert studio_main._load_saved_reference(tmp_path, horizontal=False) is None


def test_each_mode_prefers_its_own_sidecar(tmp_path):
    _make_sidecar(tmp_path, "last_up0_reference.json")
    _make_sidecar(tmp_path, "last_horizontal_reference.json")
    _make_profile(tmp_path, "flat_only", "horizontal")
    assert np.allclose(studio_main._load_saved_reference(tmp_path, horizontal=False), np.eye(3))
    assert np.allclose(studio_main._load_saved_reference(tmp_path, horizontal=True), np.eye(3))


def test_active_profile_fallback_is_mode_matched(tmp_path):
    _make_profile(tmp_path, "flat_v1", "horizontal")
    got = studio_main._load_saved_reference(tmp_path, horizontal=True)
    assert got is not None and np.allclose(got, np.diag([1.0, -1.0, 1.0]))


def test_legacy_profile_without_mode_defaults_to_vertical(tmp_path):
    d = tmp_path / "config" / "pose_mapping_profiles"
    d.mkdir(parents=True)
    R = np.eye(3)
    (d / "old.json").write_text(json.dumps({
        "schema": "ebrush.pose_mapping.v3", "name": "old",
        "startup_reference": {"R_board_from_fusion": R.tolist()},
    }), encoding="utf-8")
    (tmp_path / "config" / "pose_mapping_profile_active.json").write_text(
        json.dumps({"active": "old", "path": (d / "old.json").as_posix()}), encoding="utf-8")
    assert studio_main._load_saved_reference(tmp_path, horizontal=False) is not None
    assert studio_main._load_saved_reference(tmp_path, horizontal=True) is None


class _Mapper:
    def __init__(self):
        self.board_deg = np.zeros(3)
        self.brush_deg = np.zeros(3)
        self.active_version = None

    def state(self):
        return {"board_xyz_deg": [0, 0, 0], "brush_xyz_deg": [0, 0, 0],
                "active_version": None}

    def reset(self):
        return self.state()

    def save(self, name):
        self.active_version = name
        return self.state()


def test_commit_writes_utf8_chinese_active_pointer(tmp_path):
    calib = json.loads((REPO / "config" / "ebrush_pose_calibration.json").read_text(encoding="utf-8"))
    pose = PoseMapper(copy.deepcopy(calib),
                      heading_mode="startup_reference_horizontal",
                      reference_enabled=True, persist_reference_path=None)
    pose._horizontal_ref = True
    pose.R_board_from_fusion = np.eye(3)
    pose.reference_locked = True

    cal = PoseCalibrationSession(tmp_path, pose, _Mapper())
    cal.stage = "REVIEW"
    cal.results.update({
        "up0_confirmation": {"reference_mode": "horizontal"},
        "up_r0_locked": True,
        "x_test": {"pass": True}, "y_test": {"pass": True},
        "roll_test": {"relative_pass": True},
    })
    cal.commit("水平朝外")

    active = json.loads(cal.active_path.read_text(encoding="utf-8"))
    assert "水平朝外" in active["active"]
    stored = Path(active["path"])
    assert stored.is_file(), f"active pointer path does not resolve: {stored!r}"
    # Full round-trip through the real loader.
    R = studio_main._load_saved_reference(tmp_path, horizontal=True)
    assert R is not None and R.shape == (3, 3)