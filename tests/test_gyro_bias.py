"""Stillness-gated gyro bias estimation suppresses yaw drift.

6-axis fusion cannot observe yaw, so a gyro zero-rate offset integrates into
a heading ramp. Mahony6 must learn that offset while the sensor is still and
subtract it, leaving tilt untouched.

Run from repo root:  python -m pytest tests/test_gyro_bias.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / "studio"
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

from brush_processing import Mahony6  # noqa: E402


def _yaw(q):
    w, x, y, z = q
    return math.degrees(math.atan2(2.0 * (w * z + x * y),
                                   1.0 - 2.0 * (y * y + z * z)))


def _run(filter_, gyro_bias, seconds=20.0, hz=200.0, still=True):
    """Feed a level, stationary pen with a constant gyro offset."""
    dt = 1.0 / hz
    n = int(seconds * hz)
    gx, gy, gz = gyro_bias
    # Level pen: gravity along -Z in the sensor frame.
    ax, ay, az = 0.0, 0.0, 1.0
    for _ in range(n):
        filter_.update(gx, gy, gz, ax, ay, az, dt)
    return filter_.q


def test_bias_is_learned_while_still():
    f = Mahony6()
    assert f.gyro_bias is None
    _run(f, (0.0, 0.0, 0.0), seconds=1.0)
    assert f.gyro_bias is not None
    # A level still pen has near-zero bias; the estimate must be small.
    assert abs(f.gyro_bias[2]) < 0.002


def test_known_yaw_offset_is_removed():
    # 0.012 rad/s = 0.69 deg/s: a realistic gyro zero-rate offset, below the
    # 0.9 deg/s stillness gate so it is learnable, yet large enough to ramp.
    bias = (0.0, 0.0, 0.012)
    plain = Mahony6()
    plain.set_gyro_bias_auto(False)
    corrected = Mahony6()

    q0 = _run(plain, bias, seconds=30.0)
    q1 = _run(corrected, bias, seconds=30.0)

    drift_plain = abs(_yaw(q0))
    drift_corrected = abs(_yaw(q1))
    # Without correction the offset integrates to tens of degrees.
    assert drift_plain > 15.0, drift_plain
    # With correction the residual heading stays small.
    assert drift_corrected < 5.0, drift_corrected


def test_tilt_is_unaffected_by_bias_correction():
    bias = (0.0, 0.0, 0.012)
    plain = Mahony6()
    plain.set_gyro_bias_auto(False)
    corrected = Mahony6()
    q0 = _run(plain, bias, seconds=10.0)
    q1 = _run(corrected, bias, seconds=10.0)

    def tilt(q):
        w, x, y, z = q
        return math.degrees(math.acos(max(-1.0, min(1.0,
            1.0 - 2.0 * (x * x + y * y)))))

    assert abs(tilt(q0) - tilt(q1)) < 1.0


def test_motion_freezes_the_estimate():
    f = Mahony6()
    _run(f, (0.0, 0.0, 0.0), seconds=1.0)
    learned = f.gyro_bias
    # Real motion: large gyro and a tilted gravity vector.
    dt = 1.0 / 200.0
    for _ in range(200):
        f.update(1.0, 0.5, 0.3, 0.3, 0.2, 0.9, dt)
    assert f.gyro_bias == learned


def test_clear_gyro_bias_resets():
    f = Mahony6()
    _run(f, (0.0, 0.0, 0.0), seconds=1.0)
    assert f.gyro_bias is not None
    f.clear_gyro_bias()
    assert f.gyro_bias is None