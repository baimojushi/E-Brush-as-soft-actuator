# -*- coding: utf-8 -*-
"""硬磁（hard-iron）零偏采集器 · e-Brush

用途
----
采集"绕固定空间点旋转笔身"的多朝向静态数据，用于求解磁力计/霍尔三轴的
加性零偏 c：

    B_meas = c + R^T · B_world        （R 为笔→世界旋转）

球面/椭球拟合只需要"多个朝向的静态均值"，不需要 IMU 参与求解；IMU 仅用于
事后把每段挂到统一参考系、以及剔除运动段。

与 horizontal_pose_collector 的区别
-----------------------------------
那个采集器的每段是"摆到某个姿态静止"，段间笔的位置会变；本采集器要求
**笔尖按住桌面同一点不动，只绕该点转笔身**，让传感器始终处在同一环境场里。
这是硬磁可辨识的前提。

输出
----
logs/<YYYYmmdd_HHMMSS>_hardiron/
    capture.csv        逐帧解码字段（列同旧标定包）
    events.csv         分段事件 + 操作指令
    fit.json           球面 / 椭球拟合结果、每段残差、条件数
    meta.json          环境、来源、质量门禁
    hall_hard_iron.candidate.json   可直接落盘到 config/ 的候选配置

用法
----
  "C:\\Program Files\\Python312\\python.exe" studio\\tools\\hall_hardiron_collector.py --transport ble
  ... --replay <capture.csv>          仅对已有采集做拟合，不连硬件
  ... --count 20 --seconds 2.0        朝向数量 / 每段静止时长
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parent
ROOT = STUDIO.parent
for p in (str(STUDIO), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

VERSION = "1.0.0"

CAP_COLUMNS = [
    "session_id", "segment_id", "label", "pose_index", "sample_index",
    "host_time_iso", "host_monotonic_ns", "mcu_sample_time_us",
    "frame_id", "drop_flags", "device_status_names", "clock_synced",
    "bx_mT", "by_mT", "bz_mT",
    "ax_m_s2", "ay_m_s2", "az_m_s2",
    "gx_rad_s", "gy_rad_s", "gz_rad_s",
    "q_w", "q_x", "q_y", "q_z",
    "hall_temp_C", "imu_temp_C",
]

# 静止门禁：与 lib/mahony6 的零偏学习门控保持同一量级。
STILL_GYRO_RAD_S = 0.0157     # ~0.9 deg/s
STILL_ACCEL_G = 0.05          # |‖a‖ - 1 g|


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def beep(freq=1200, ms=120):
    try:
        if os.name == "nt":
            import winsound
            winsound.Beep(freq, ms)
        else:
            print("\a", end="", flush=True)
    except Exception:
        pass


# ------------------------------------------------------------------ 拟合
def fit_sphere(B: np.ndarray):
    """代数解 + LM 精修。返回 c(3,), R, 残差(每段)。"""
    n = len(B)
    A = np.column_stack([2.0 * B, np.ones(n)])
    y = (B ** 2).sum(axis=1)
    sol, *_ = np.linalg.lstsq(A, y, rcond=None)
    c = sol[:3]
    R = math.sqrt(max(sol[3] + float(c @ c), 0.0))

    # LM 精修 min Σ (‖B_i - c‖ - R)^2
    p = np.concatenate([c, [R]])
    for _ in range(200):
        r = np.linalg.norm(B - p[:3], axis=1) - p[3]
        J = np.zeros((n, 4))
        d = B - p[:3]
        rn = np.linalg.norm(d, axis=1, keepdims=True)
        rn[rn < 1e-12] = 1e-12
        J[:, :3] = -d / rn
        J[:, 3] = -1.0
        try:
            step, *_ = np.linalg.lstsq(J, -r, rcond=None)
        except np.linalg.LinAlgError:
            break
        if np.linalg.norm(step) < 1e-12:
            break
        p = p + step
        if p[3] <= 0:
            p[3] = 1e-6
    c, R = p[:3], float(p[3])
    resid = np.linalg.norm(B - c, axis=1) - R
    return c, R, resid


def fit_ellipsoid(B: np.ndarray):
    """一般二次曲面 B^T A B + b^T B + d = 0（A 对称）。

    返回中心 c = -0.5 A^-1 b、半轴（由 A 特征值）、残差。
    软磁/轴间耦合会让 A 偏离单位阵；A≈I 时退化为球面。
    """
    n = len(B)
    x, y, z = B[:, 0], B[:, 1], B[:, 2]
    D = np.column_stack([
        x * x, y * y, z * z, x * y, x * z, y * z, x, y, z, np.ones(n),
    ])
    # 归一化，避免量纲差异
    scale = np.linalg.norm(D, axis=0)
    scale[scale < 1e-12] = 1.0
    Dn = D / scale
    _, _, Vt = np.linalg.svd(Dn, full_matrices=False)
    v = Vt[-1] / scale
    A = np.array([[v[0], v[3] / 2, v[4] / 2],
                  [v[3] / 2, v[1], v[5] / 2],
                  [v[4] / 2, v[5] / 2, v[2]]])
    b = v[6:9]
    d = v[9]
    if abs(np.linalg.det(A)) < 1e-12:
        return None
    c = -0.5 * np.linalg.solve(A, b)
    r = np.linalg.norm(B - c, axis=1)
    # 残差：把点代入二次型并归一化到与 r 同量纲
    q = np.einsum("ni,ij,nj->n", B, A, B) + B @ b + d
    denom = np.maximum(2.0 * np.abs(np.einsum("ni,ij,nj->n", B - c, A, B - c)), 1e-12)
    resid = q / denom * r
    ev = np.linalg.eigvalsh(A)
    axes = 1.0 / np.sqrt(np.maximum(np.abs(ev), 1e-12))
    return {"center": c, "axes": axes, "eig": ev, "resid": resid, "A": A, "b": b, "d": d}


def summarize(B: np.ndarray, labels: list[str]):
    c, R, resid = fit_sphere(B)
    n = len(B)
    sv = np.linalg.svd(np.column_stack([2.0 * B, np.ones(n)]), compute_uv=False)
    cond = float(sv[0] / sv[-1]) if sv[-1] > 0 else float("inf")
    out = {
        "segments": n,
        "labels": labels,
        "sphere": {
            "center_mT": [round(float(v), 6) for v in c],
            "center_norm_mT": round(float(np.linalg.norm(c)), 6),
            "radius_mT": round(R, 6),
            "residual_rms_mT": round(float(np.sqrt(np.mean(resid ** 2))), 6),
            "residual_max_mT": round(float(np.abs(resid).max()), 6),
            "residual_pct_of_radius": round(
                float(100 * np.sqrt(np.mean(resid ** 2)) / max(R, 1e-9)), 3),
            "condition_number": round(cond, 2),
        },
        "per_segment": [
            {"label": lb, "B_mT": [round(float(x), 6) for x in b],
             "abs_B_mT": round(float(np.linalg.norm(b)), 6),
             "residual_mT": round(float(r), 6)}
            for lb, b, r in zip(labels, B, resid)
        ],
    }
    ell = fit_ellipsoid(B)
    if ell is not None:
        ev = ell["eig"]
        # A 一般二次曲面只有在 A 定号时才是真椭球；不定号说明数据不支持椭球模型。
        definite = bool(np.all(ev > 0) or np.all(ev < 0))
        out["ellipsoid"] = {
            "center_mT": [round(float(v), 6) for v in ell["center"]],
            "axes_mT": [round(float(v), 6) for v in ell["axes"]],
            "eig": [round(float(v), 8) for v in ev],
            "residual_rms_mT": round(float(np.sqrt(np.mean(ell["resid"] ** 2))), 6),
            "definite": definite,
            "note": ("A 定号，可解释为椭球；axes 接近相等时退化为球面"
                     if definite else
                     "A 不定号（eig 异号）→ 数据不支持椭球，只应采信球面结果"),
        }
    return out


# ------------------------------------------------------------------ 采集
class Collector:
    def __init__(self, out_dir: Path, src, save_wire: bool = True):
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.session_id = self.out.name
        self.src = src
        self._lock = threading.RLock()
        self._q: list[dict] = []
        self._hook = False
        self._orig = None
        self.segment_id = 0
        self.label = ""
        self.pose_index = 0
        self.sample_index = 0
        self._cap_f = None
        self._cap_w = None
        self._ev_f = None
        self._ev_w = None
        self.rows = 0
        self.hook_frames = 0

    def open(self):
        self._cap_f = (self.out / "capture.csv").open("w", encoding="utf-8-sig", newline="")
        self._cap_w = csv.DictWriter(self._cap_f, fieldnames=CAP_COLUMNS)
        self._cap_w.writeheader()
        self._ev_f = (self.out / "events.csv").open("w", encoding="utf-8-sig", newline="")
        self._ev_w = csv.DictWriter(self._ev_f, fieldnames=[
            "session_id", "segment_id", "label", "host_time_iso",
            "host_monotonic_ns", "instruction"])
        self._ev_w.writeheader()

    def close(self):
        with self._lock:
            if self._q:
                self._flush()
        for f in (self._cap_f, self._ev_f):
            if f:
                f.close()

    def install_hook(self) -> bool:
        bs = getattr(self.src, "bs", None)
        dec = getattr(bs, "decoder", None) if bs is not None else None
        if dec is None or not hasattr(dec, "on_frame"):
            return False
        with self._lock:
            if self._hook:
                return True
            self._orig = dec.on_frame

            def hook(frame, payload):
                with self._lock:
                    self.hook_frames += 1
                    self._q.append(dict(frame))
                if self._orig is not None:
                    try:
                        self._orig(frame, payload)
                    except Exception:
                        pass

            dec.on_frame = hook
            self._hook = True
        return True

    def uninstall_hook(self):
        bs = getattr(self.src, "bs", None)
        dec = getattr(bs, "decoder", None) if bs is not None else None
        with self._lock:
            if dec is not None and self._hook:
                dec.on_frame = self._orig
            self._hook = False

    def begin(self, label: str, instruction: str, pose_index: int):
        with self._lock:
            if self._q:
                self._flush()
            self.segment_id += 1
            self.label = label
            self.pose_index = int(pose_index)
            self.sample_index = 0
        self._ev_w.writerow({
            "session_id": self.session_id, "segment_id": self.segment_id,
            "label": label, "host_time_iso": now_iso(),
            "host_monotonic_ns": time.perf_counter_ns(),
            "instruction": instruction.replace("\n", " ").strip()})
        self._ev_f.flush()

    def _flush(self):
        rows, self._q = self._q, []
        for f in rows:
            self.sample_index += 1
            self._cap_w.writerow({
                "session_id": self.session_id,
                "segment_id": self.segment_id,
                "label": self.label,
                "pose_index": self.pose_index,
                "sample_index": self.sample_index,
                "host_time_iso": now_iso(),
                "host_monotonic_ns": time.perf_counter_ns(),
                "mcu_sample_time_us": f.get("sample_time_us", ""),
                "frame_id": f.get("frame_id", ""),
                "drop_flags": f.get("drop_flags", ""),
                "device_status_names": f.get("device_status_names", ""),
                "clock_synced": f.get("clock_synced", ""),
                "bx_mT": f.get("bx_mT", ""), "by_mT": f.get("by_mT", ""),
                "bz_mT": f.get("bz_mT", ""),
                "ax_m_s2": f.get("ax_m_s2", ""), "ay_m_s2": f.get("ay_m_s2", ""),
                "az_m_s2": f.get("az_m_s2", ""),
                "gx_rad_s": f.get("gx_rad_s", ""), "gy_rad_s": f.get("gy_rad_s", ""),
                "gz_rad_s": f.get("gz_rad_s", ""),
                "q_w": f.get("q_w", ""), "q_x": f.get("q_x", ""),
                "q_y": f.get("q_y", ""), "q_z": f.get("q_z", ""),
                "hall_temp_C": f.get("hall_temp_C", ""),
                "imu_temp_C": f.get("imu_temp_C", ""),
            })
            self.rows += 1
        self._cap_f.flush()


def cluster_still(B: np.ndarray, Q: np.ndarray, still: np.ndarray,
                  min_deg: float = 20.0):
    """把静止样本按朝向贪心聚类，返回每类的 B 均值与四元数均值。

    连续慢转采集用：操作者不需要按拍子换姿态，离线按四元数距离切分。
    """
    idx = np.where(still)[0]
    if len(idx) == 0:
        return [], [], []
    cos_thr = math.cos(math.radians(min_deg) / 2.0)
    clusters: list[list[int]] = []
    for i in idx:
        qi = Q[i]
        for cl in clusters:
            qm = Q[cl].mean(axis=0)
            qm /= max(np.linalg.norm(qm), 1e-12)
            if abs(float(np.dot(qi, qm))) >= cos_thr:
                cl.append(i)
                break
        else:
            clusters.append([i])
    Bs, Qs, sizes = [], [], []
    for cl in clusters:
        if len(cl) < 100:
            continue
        Bs.append(B[cl].mean(axis=0))
        qm = Q[cl].mean(axis=0)
        Qs.append(qm / max(np.linalg.norm(qm), 1e-12))
        sizes.append(len(cl))
    return np.array(Bs), Qs, sizes


def load_frames(path: Path, exclude: set[str] | None = None):
    """读 capture.csv，返回逐帧数组与静止掩码。

    静止判据：‖gyro‖ < 0.9 deg/s 且 |‖a‖ - 1g| < 0.05 g。
    exclude 里的 label 直接跳过。
    """
    exclude = exclude or set()
    B, Q, still, seg, lab = [], [], [], [], []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("label") in exclude:
                continue
            try:
                b = np.array([float(r["bx_mT"]), float(r["by_mT"]), float(r["bz_mT"])])
                g = np.array([float(r["gx_rad_s"]), float(r["gy_rad_s"]),
                              float(r["gz_rad_s"])])
                a = np.array([float(r["ax_m_s2"]), float(r["ay_m_s2"]),
                              float(r["az_m_s2"])])
                q = np.array([float(r["q_w"]), float(r["q_x"]),
                              float(r["q_y"]), float(r["q_z"])])
            except (TypeError, ValueError, KeyError):
                continue
            if not (np.isfinite(b).all() and np.isfinite(g).all()
                    and np.isfinite(a).all() and np.isfinite(q).all()):
                continue
            nq = np.linalg.norm(q)
            if nq < 1e-9:
                continue
            B.append(b)
            Q.append(q / nq)
            still.append(bool(np.linalg.norm(g) < STILL_GYRO_RAD_S
                              and abs(np.linalg.norm(a) - 9.81) < STILL_ACCEL_G * 9.81))
            seg.append(str(r.get("segment_id")))
            lab.append(r.get("label") or "")
    return (np.array(B), np.array(Q), np.array(still, dtype=bool),
            np.array(seg), np.array(lab))


def load_capture(path: Path, exclude: set[str] | None = None):
    """按段聚合静止帧均值。返回 (B[N,3], labels, 段数, 原始帧数, 静止帧数)。"""
    B, Q, still, seg, lab = load_frames(path, exclude)
    if B.size == 0:
        return np.empty((0, 3)), [], 0, 0, 0
    out_B, out_l = [], []
    for key in sorted(set(seg), key=lambda s: (len(s), s)):
        m = (seg == key) & still
        if m.sum() < 100:
            continue
        out_B.append(B[m].mean(axis=0))
        out_l.append(lab[np.where(seg == key)[0][0]])
    return np.array(out_B), out_l, len(set(seg)), len(B), int(still.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transport", default="ble", choices=["ble", "wifi", "serial"])
    ap.add_argument("--port", default=None)
    ap.add_argument("--ble-name", default="EBrush-C3")
    ap.add_argument("--count", type=int, default=20, help="朝向数量（分段模式）")
    ap.add_argument("--seconds", type=float, default=2.0, help="每段静止时长（分段模式）")
    ap.add_argument("--continuous", type=float, default=0.0,
                    help="连续模式：持续旋转 N 秒，离线按朝向聚类（无需按拍子）")
    ap.add_argument("--cluster-deg", type=float, default=20.0,
                    help="连续模式的朝向聚类阈值（度）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--replay", default=None, help="仅拟合已有 capture.csv")
    ap.add_argument("--exclude", default="",
                    help="replay 时跳过的 label，逗号分隔（如 UP_R0_REPEAT,HORIZ_PX_REPEAT）")
    args = ap.parse_args()

    if args.replay:
        excl = {s.strip() for s in args.exclude.split(",") if s.strip()}
        if args.continuous > 0:
            B, Q, still, seg, lab = load_frames(Path(args.replay), exclude=excl)
            B, Q, sizes = cluster_still(B, Q, still, args.cluster_deg)
            labels = [f"CLU_{i:02d}" for i in range(len(B))]
            if len(B) < 4:
                print(f"[FATAL] 聚类后朝向不足：{len(B)}")
                return 2
            res = summarize(B, labels)
            res["cluster_sizes"] = sizes
        else:
            B, labels, nseg, nrows, nstill = load_capture(Path(args.replay), exclude=excl)
            if len(B) < 4:
                print(f"[FATAL] 可用静止段不足：{len(B)}")
                return 2
            res = summarize(B, labels)
            res["capture_rows"] = nrows
            res["still_rows"] = nstill
        res["excluded"] = sorted(excl)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        out = Path(args.replay).parent / "fit.json"
        out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[OK] 写入 {out}")
        return 0

    from sources import BrushSource

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.out) if args.out else ROOT / "logs" / f"{stamp}_hardiron"
    src = BrushSource(ROOT, port=args.port, baud=921600, transport=args.transport,
                      ble_name=args.ble_name)
    src.start()

    col = Collector(out_dir, src)
    col.open()
    if not col.install_hook():
        print("[WARN] 无 decoder.on_frame 钩子，退化为轮询（可能漏帧）")

    print(f"\n输出目录：{out_dir}")
    print(f"计划 {args.count} 个朝向，每段静止 {args.seconds}s")
    print("要求：笔尖按住桌面同一点不动，只绕该点转笔身。\n")

    try:
        if args.continuous > 0:
            label = "ROTATE"
            ins = (f"连续慢转 {args.continuous:.0f} 秒：笔尖按住桌面同一点，"
                   f"绕该点缓慢、连续地把笔身转到各个朝向，中间可短暂停顿。")
            col.begin(label, ins, 0)
            print(f"[连续模式] {ins}")
            beep()
            t0 = time.monotonic()
            while time.monotonic() - t0 < args.continuous:
                if not col.install_hook():
                    b = src.latest()
                    if b:
                        with col._lock:
                            col._q.append(dict(b))
                time.sleep(0.01)
            beep(900, 80)
        else:
            for i in range(args.count):
                label = f"ORI_{i:02d}"
                if i == 0:
                    ins = (f"第 1/{args.count} 个朝向：笔尖按住桌面一点，笔身转到任意朝向，"
                           f"保持静止 {args.seconds}s。")
                else:
                    ins = (f"第 {i+1}/{args.count} 个朝向：笔尖不要离开原位置，"
                           f"绕该点把笔身转到新朝向，保持静止 {args.seconds}s。")
                col.begin(label, ins, i)
                print(f"[{i+1}/{args.count}] {ins}")
                beep()
                t0 = time.monotonic()
                while time.monotonic() - t0 < args.seconds:
                    if not col.install_hook():
                        b = src.latest()
                        if b:
                            with col._lock:
                                col._q.append(dict(b))
                    time.sleep(0.01)
                beep(900, 80)
                time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n[中断] 提前结束，仍会落盘并拟合。")
    finally:
        col.uninstall_hook()
        col.close()
        src.close()

    if args.continuous > 0:
        # 连续模式：先按朝向聚类，再检查簇数。
        B_raw, Q_raw, still_raw, _seg, _lab = load_frames(out_dir / "capture.csv")
        B, Q, sizes = cluster_still(B_raw, Q_raw, still_raw, args.cluster_deg)
        labels = [f"CLU_{i:02d}" for i in range(len(B))]
        nrows, nstill = len(B_raw), int(still_raw.sum())
        if len(B) < 4:
            print(f"[FATAL] 聚类后朝向不足：{len(B)}（需要 ≥4）；"
                  f"请确认笔真的在转，或降低 --cluster-deg")
            return 4
    else:
        B, labels, nseg, nrows, nstill = load_capture(out_dir / "capture.csv")
        sizes = [1] * len(B)

    meta = {
        "collector_version": VERSION,
        "created_at": now_iso(),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "transport": args.transport,
        "mode": "continuous" if args.continuous > 0 else "segmented",
        "requested_segments": args.count,
        "continuous_seconds": args.continuous,
        "cluster_deg": args.cluster_deg,
        "usable_static_segments": len(B),
        "seconds_per_segment": args.seconds,
        "still_gate": {"gyro_rad_s": STILL_GYRO_RAD_S,
                       "accel_g": STILL_ACCEL_G},
        "capture_rows": col.rows,
        "capture_rows_parsed": nrows,
        "still_rows": nstill,
        "hook_frames": col.hook_frames,
        "frame_hook": "decoder.on_frame" if col._hook else "polling",
        "coordinate_reference": {
            "+X": "你的右边", "+Y": "远离你", "+Z": "远离纸面朝上"},
        "model": "B_meas = c + R^T * B_world",
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    res = summarize(B, labels)
    res["cluster_sizes"] = sizes
    (out_dir / "fit.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    s = res["sphere"]
    cand = {
        "schema": "ebrush.hall_hard_iron.v1",
        "created_unix": time.time(),
        "source_capture": str(out_dir),
        "model": "B_corrected = B_meas - c",
        "offset_mT": {"x": s["center_mT"][0], "y": s["center_mT"][1],
                      "z": s["center_mT"][2]},
        "offset_norm_mT": s["center_norm_mT"],
        "field_radius_mT": s["radius_mT"],
        "fit_residual_rms_mT": s["residual_rms_mT"],
        "fit_residual_pct_of_radius": s["residual_pct_of_radius"],
        "condition_number": s["condition_number"],
        "segments_used": res["segments"],
        "caveat": "常偏置模型；未做软磁/温度补偿。残差 >10% 时不应直接用于生产。",
    }
    (out_dir / "hall_hard_iron.candidate.json").write_text(
        json.dumps(cand, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== 拟合结果 ===")
    print(f"偏置 c   = ({s['center_mT'][0]:+.4f}, {s['center_mT'][1]:+.4f}, "
          f"{s['center_mT'][2]:+.4f}) mT   |c| = {s['center_norm_mT']:.4f} mT")
    print(f"场半径 R = {s['radius_mT']:.4f} mT")
    print(f"残差 rms = {s['residual_rms_mT']:.5f} mT "
          f"({s['residual_pct_of_radius']:.1f}% of R)")
    print(f"条件数   = {s['condition_number']:.1f}")
    print(f"\n候选配置：{out_dir / 'hall_hard_iron.candidate.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())