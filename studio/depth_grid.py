"""Per-pixel 3D grid from the aligned depth map and the camera intrinsics.

The HP60C bridge hands us a *sparse* point cloud (one row per valid pixel), so
`pointcloud[mask]` cannot be indexed by mask and has been silently failing.
Back-projecting the aligned depth map gives a真 grid that every pixel-space
consumer (mask ROI, red-dot window) can index directly.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

_CALIB = Path(__file__).resolve().parent.parent / "config" / "hp60c_camera_calibration.json"
_cache: dict = {}


def intrinsics() -> dict:
    """RGB-frame pinhole intrinsics (the aligned depth shares this frame)."""
    if "K" not in _cache:
        data = json.loads(_CALIB.read_text(encoding="utf-8"))
        rgb = data["intrinsics"]["rgb"]
        _cache["K"] = {k: float(rgb[k]) for k in ("fx", "fy", "cx", "cy")}
        _cache["size"] = (int(rgb["width"]), int(rgb["height"]))
    return _cache["K"]


def grid_from_depth(depth_mm, k: dict | None = None):
    """HxWx3 float32 grid in millimetres; invalid (0) pixels stay at the origin."""
    d = np.asarray(depth_mm)
    if d.ndim != 2 or not d.size:
        return None
    h, w = d.shape
    k = k or intrinsics()
    z = d.astype(np.float32)
    xs = (np.arange(w, dtype=np.float32) - k["cx"]) / k["fx"]
    ys = (np.arange(h, dtype=np.float32) - k["cy"]) / k["fy"]
    g = np.empty((h, w, 3), np.float32)
    g[:, :, 0] = xs[None, :] * z
    g[:, :, 1] = ys[:, None] * z
    g[:, :, 2] = z
    g[z <= 0] = 0.0
    return g


def camera_grid(camera: dict, prefer_depth: bool = True):
    """Best available HxWx3 mm grid for this frame (depth first, cloud second)."""
    if not camera:
        return None
    if prefer_depth:
        for key in ("depth_aligned", "depth_mm"):
            grid = grid_from_depth(camera.get(key))
            if grid is not None:
                return grid
    pc = camera.get("pointcloud")
    rgb = camera.get("rgb")
    if pc is None or rgb is None:
        return None
    pc = np.asarray(pc)
    h, w = np.asarray(rgb).shape[:2]
    if pc.ndim == 3 and pc.shape[:2] == (h, w):
        sample = pc.reshape(-1, 3)
    elif pc.ndim == 2 and pc.shape[1] == 3 and len(pc) == h * w:
        pc = pc.reshape(h, w, 3)
        sample = pc.reshape(-1, 3)
    else:
        return None
    ok = np.isfinite(sample).all(axis=1) & (np.linalg.norm(sample, axis=1) > 1e-6)
    if not ok.any():
        return None
    scale = 1000.0 if float(np.median(np.linalg.norm(sample[ok], axis=1))) < 10 else 1.0
    return pc * scale if scale != 1.0 else pc
