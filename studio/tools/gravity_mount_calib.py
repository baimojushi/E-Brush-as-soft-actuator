# -*- coding: utf-8 -*-
"""Gravity-based IMU mount calibration (read-only; writes a candidate only).

Principle
---------
The accelerometer at rest measures the gravity (up) direction in the IMU
frame. If a brush axis is pointed straight up, that measured direction IS
that axis expressed in the IMU frame, i.e. the matching column of

    A_eff = R_imu_from_brush   (brush -> IMU)

So three static poses give the three columns directly:

    pose A  pen VERTICAL, tip down      -> brush +Z up  -> A_eff[:,2]
    pose B  pen flat, pin-header normal up -> brush +X up  -> A_eff[:,0]
    pose C  pen flat on its side        -> brush +Y up  -> A_eff[:,1]

The result is orthonormalised (SVD) and compared with the current matrix.
Nothing is written back; a candidate JSON is produced for review.

Requires the Studio agent to be running (default 127.0.0.1:8766).

Usage:  python studio/tools/gravity_mount_calib.py [port]
"""
from __future__ import annotations

import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]          # tools -> studio -> repo root
DEFAULT_PORT = 8766

POSES = [
    ("A", "笔尖朝下、笔杆竖直立在纸面上（笔尖那端朝下）", 2),
    ("B", "笔平放，让 IMU 模块的引脚排法向朝正上方", 0),
    ("C", "笔平放并侧翻，让 IMU 模块引脚排平面内的第三轴朝正上方", 1),
]
SECONDS = 2.0


def read_state(port: int) -> dict:
    cred = json.loads((ROOT / "runtime" / "agent_credentials.json").read_text(encoding="utf-8"))
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/state",
                                 headers={"Authorization": "Bearer " + cred["read_token"]})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


def sample(port: int, seconds: float) -> np.ndarray:
    rows = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        try:
            p = (read_state(port).get("pose") or {})
            v = np.array([float(p["accel_cal_x"]), float(p["accel_cal_y"]),
                          float(p["accel_cal_z"])])
            if np.isfinite(v).all():
                rows.append(v)
        except Exception:
            pass
        time.sleep(0.05)
    return np.array(rows)


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    single = None
    if "--pose" in sys.argv:
        single = sys.argv[sys.argv.index("--pose") + 1].upper()
    try:
        st = read_state(port)
    except Exception as exc:
        print(f"[FATAL] cannot reach Studio agent on {port}: {exc}")
        return 2

    calib_path = ROOT / "config" / "ebrush_pose_calibration.json"
    cfg = json.loads(calib_path.read_text(encoding="utf-8"))
    A = np.asarray(cfg["rigid_mount"]["R_imu_from_brush"], float)
    corr = cfg["rigid_mount"].get("R_imu_mount_correction")
    if corr:
        A_eff = np.asarray(corr, float) @ A
    else:
        A_eff = A.copy()

    print("=== Gravity-based mount calibration ===")
    print(f"current A_eff =\n{np.round(A_eff, 4)}")
    print(f"current A_eff[:,2] (brush +Z in IMU) = {np.round(A_eff[:, 2], 4)}")
    print()

    cols = {}
    todo = [p for p in POSES if single is None or p[0] == single]
    for tag, instruction, col in todo:
        if single is not None:
            print(f"[{tag}] sampling {SECONDS}s ...")
            rows = sample(port, SECONDS)
        else:
            print(f"[{tag}] {instruction}")
            try:
                input("    摆好后按回车开始采样 ... ")
            except EOFError:
                print("    (no console input; run this in a terminal)")
                return 3
            rows = sample(port, SECONDS)
        if len(rows) < 20:
            print(f"    样本不足 ({len(rows)})，跳过")
            continue
        mean = rows.mean(axis=0)
        n = np.linalg.norm(mean)
        if n < 1.0:
            print(f"    重力模长异常 ({n:.3f})，跳过")
            continue
        cols[col] = mean / n
        print(f"    gravity_unit = {np.round(cols[col], 5)}   n={len(rows)}")
        if single is not None:
            print(f"    => A_eff column {col} candidate = {np.round(cols[col], 5)}")
        print()

    if single is not None:
        return 0
    if len(cols) < 3:
        print("[FATAL] 三个姿态未采全，无法解算")
        return 4

    M = np.column_stack([cols[0], cols[1], cols[2]])
    U, _, Vt = np.linalg.svd(M)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U[:, -1] *= -1
        R = U @ Vt

    def ang(a, b):
        return math.degrees(math.acos(max(-1.0, min(1.0, float(
            np.trace(a.T @ b) - 1) / 2))))

    print("=== result ===")
    print(f"A_eff_new =\n{np.round(R, 4)}")
    print(f"deviation from current A_eff = {ang(R, A_eff):.2f} deg")
    print(f"det = {np.linalg.det(R):.6f}")

    out = {
        "schema": "ebrush.imu_mount_gravity_calib.v1",
        "created_unix": time.time(),
        "source": "gravity (accelerometer at rest), 3 static poses",
        "A_eff_new": R.tolist(),
        "A_eff_current": A_eff.tolist(),
        "deviation_deg": ang(R, A_eff),
        "note": "candidate only; not written back. Orthonormalised via SVD.",
    }
    cand = ROOT / "config" / "imu_mount_gravity_candidate.json"
    cand.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\ncandidate written: {cand}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())