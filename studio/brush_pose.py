"""Brush pose for the demo: red laser dot = tip, masked body (or ROI) = shaft.

The dot is found by colour (sub-ms, deterministic). It anchors the tip in the
camera point cloud and removes the +/- ambiguity of the shaft axis: the shaft
must point from the tip towards the body.

Axis sources, best first:
  1. "sam3" - RANSAC line through the SAM3 mask (accurate, ~0.7 s old)
  2. "roi"  - PCA of the points in a slim window right above the dot; keeps the
              demo alive when SAM3 does not recognise the rig

All coordinates are camera-frame millimetres until camera->board is calibrated.
"""
from __future__ import annotations

import cv2
import numpy as np

MIN_DOT_AREA = 6
MAX_DOT_FRACTION = 0.02        # a laser dot is small; reject big red objects
DOT_RADIUS_PX = (3, 6, 12, 20)


def find_red_dot(rgb: np.ndarray, min_area: int = MIN_DOT_AREA):
    """Largest compact red blob -> {"u","v","area"} (pixel centres, float)."""
    if rgb is None:
        return None
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[2] < 3:
        return None
    r = a[:, :, 0].astype(np.int16)
    g = a[:, :, 1].astype(np.int16)
    b = a[:, :, 2].astype(np.int16)
    mask = (r > 140) & (r - g > 55) & (r - b > 55)
    if not mask.any():
        return None
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    best = None
    limit = MAX_DOT_FRACTION * mask.size
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < max(1, min_area) or area > limit:
            continue
        if best is None or area > best["area"]:
            best = {"u": float(cents[i][0]), "v": float(cents[i][1]), "area": area}
    return best


def _as_grid(pc, rgb):
    """Kept for callers that already hold a per-pixel grid."""
    return pc if (isinstance(pc, np.ndarray) and pc.ndim == 3 and pc.shape[2] == 3) else None


def point_at_px(grid, u: float, v: float, radii=DOT_RADIUS_PX):
    """Robust 3D point at a pixel; the dot core can be over-exposed, so widen."""
    if grid is None:
        return None
    h, w = grid.shape[:2]
    for rad in radii:
        u0, u1 = max(0, int(u) - rad), min(w, int(u) + rad + 1)
        v0, v1 = max(0, int(v) - rad), min(h, int(v) + rad + 1)
        if u1 <= u0 or v1 <= v0:
            continue
        patch = grid[v0:v1, u0:u1].reshape(-1, 3)
        ok = np.isfinite(patch).all(axis=1) & (np.linalg.norm(patch, axis=1) > 1e-6)
        if ok.sum() >= 3:
            return np.median(patch[ok], axis=0), int(ok.sum()), rad
    return None


def axis_from_roi(grid, u: float, v: float, z_tip: float | None = None,
                  half_w: int = 40, up: int = 200, band_mm: float = 80.0,
                  min_pts: int = 150):
    """PCA of the window above the dot, restricted to the tip's depth band.

    Without the band the window is mostly background wall, and PCA returns the
    wall's direction instead of the shaft (measured: axis ~+Z, 1.7 m "shaft").
    """
    if grid is None:
        return None
    h, w = grid.shape[:2]
    u0, u1 = max(0, int(u) - half_w), min(w, int(u) + half_w + 1)
    v0, v1 = max(0, int(v) - up), max(1, int(v) - 4)
    if u1 <= u0 or v1 <= v0:
        return None
    patch = grid[v0:v1, u0:u1].reshape(-1, 3)
    ok = np.isfinite(patch).all(axis=1) & (patch[:, 2] > 1.0)
    if z_tip is not None and float(z_tip) > 1.0:
        ok &= np.abs(patch[:, 2] - float(z_tip)) <= band_mm
    pts = patch[ok]
    if len(pts) < min_pts:
        return None
    center = np.median(pts, axis=0)
    _, s, vt = np.linalg.svd(pts - center, full_matrices=False)
    axis = vt[0] / max(float(np.linalg.norm(vt[0])), 1e-12)
    return {"axis": axis, "center": center, "points": int(len(pts)),
            "elongation": float(s[0] / max(s[1], 1e-9)),
            "px": (float((u0 + u1) / 2), float((v0 + v1) / 2))}


def _pick_tip(end_a, end_b, paper, project_fn):
    """Which extreme is the bristle end? Use evidence that is independent of the
    arbitrary +/- axis sign: the end nearer the paper plane, else the lower one
    in the image (a brush is normally held tip-down)."""
    if paper and paper.get("pose_ok") and "tip_camera_mm" in paper and "axis_camera" in paper:
        n = np.asarray(paper["axis_camera"], float)
        c0 = np.asarray(paper["tip_camera_mm"], float)
        da = abs(float(np.dot(n, end_a - c0)))
        db = abs(float(np.dot(n, end_b - c0)))
        return (end_a, end_b) if da <= db else (end_b, end_a)
    pa = project_fn(end_a)
    pb = project_fn(end_b)
    return (end_a, end_b) if pa[1] >= pb[1] else (end_b, end_a)


DEPTH_WEIGHTS = (0.6, 0.2, 0.2)      # paper plane / scene mode / near-neighbour


def _mode_depth(grid, lo=200.0, hi=4000.0, bin_mm=50.0):
    """Depth of the dominant surface (histogram peak): usually the wall/table."""
    if grid is None:
        return None
    z = np.asarray(grid)[:, :, 2]
    z = z[(z > lo) & (z < hi)]
    if z.size < 2000:
        return None
    bins = max(8, int((hi - lo) / bin_mm))
    hist, edges = np.histogram(z, bins=bins, range=(lo, hi))
    i = int(np.argmax(hist))
    sel = z[(z >= edges[i]) & (z < edges[i + 1])]
    return float(np.median(sel)) if sel.size else None


def _fuse_depth(paper_d, mode_d, near_d, weights=DEPTH_WEIGHTS):
    """Weighted depth from the three sources; renormalised over what exists."""
    pairs = [(w, d) for w, d in zip(weights, (paper_d, mode_d, near_d))
             if d is not None and np.isfinite(d) and d > 0]
    if not pairs:
        return None
    tw = sum(w for w, _ in pairs)
    return sum(w * d for w, d in pairs) / tw


def set_depth_weights(weights):
    """Allow the GUI/config to retune paper/mode/near weights at runtime."""
    global DEPTH_WEIGHTS
    try:
        vals = [float(x) for x in (weights or [])]
    except (TypeError, ValueError):
        return
    if len(vals) == 3 and all(v >= 0 for v in vals) and sum(vals) > 0:
        DEPTH_WEIGHTS = tuple(vals)


SHAFT_RADIUS_MM = 30.0        # handle is ~12 mm in radius; 30 mm tolerates a mask
                              # that also covers the ferrule without keeping the hand


def _unit(vec):
    a = np.asarray(vec, float)
    n = float(np.linalg.norm(a))
    return a / n if n > 1e-9 else None


def shaft_inliers(pts, axis, anchor=None, radius_mm=SHAFT_RADIUS_MM):
    """Points closer than `radius_mm` to the shaft line (body/hand rejected)."""
    if pts is None or not len(pts) or axis is None:
        return None
    unit = _unit(axis)
    if unit is None:
        return None
    a = np.asarray(pts, float)
    base = np.asarray(anchor, float) if anchor is not None else np.median(a, axis=0)
    rel = a - base
    along = rel @ unit
    perp = np.linalg.norm(rel - np.outer(along, unit), axis=1)
    return perp <= float(radius_mm)


def refine_axis(pts, axis, anchor=None, radius_mm=SHAFT_RADIUS_MM, min_keep=120):
    """Re-fit the shaft axis on the cylinder inliers.

    The SAM3 mask tends to include the hand that holds the rig; a line fitted to
    all of it is pulled towards the hand. Keeping the inliers and re-fitting on
    them alone is what makes the *pose* (all this demo needs) accurate.
    """
    keep = shaft_inliers(pts, axis, anchor, radius_mm)
    if keep is None or int(keep.sum()) < min_keep:
        return None, None
    core = np.asarray(pts, float)[keep]
    center = np.median(core, axis=0)
    _, _, vt = np.linalg.svd(core - center, full_matrices=False)
    new = _unit(vt[0])
    if new is None:
        return None, None
    unit = _unit(axis)
    if unit is not None and float(np.dot(new, unit)) < 0:
        new = -new
    return new, core


def brush_surface_points(grid, mask, axis=None, tip=None,
                         radius_mm=SHAFT_RADIUS_MM, plain_tol_mm=18.0,
                         min_pts=150, stride=1):
    """Clean 3D body points for the 3D view: silhouette, brush depth, shaft only.

    Keeping each hull pixel's own depth pulled the person behind the brush into
    the cloud, so the body looked as thick as a torso. Here every selected pixel
    is placed where its ray meets the *brush's* surface plane (fitted to the shaft
    inliers), and anything outside the shaft cylinder is dropped. The result is
    one slim, fully red body with no background inside it.
    """
    if grid is None or mask is None:
        return None
    mk = np.asarray(mask, bool)
    if mk.ndim != 2 or mk.shape != grid.shape[:2] or not mk.any():
        return None
    from depth_grid import intrinsics
    k = intrinsics()

    mk8 = mk.astype(np.uint8)
    mk2 = cv2.dilate(mk8, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(mk2, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    fill = np.zeros_like(mk8)
    cv2.drawContours(fill, [cv2.convexHull(max(cnts, key=cv2.contourArea))], -1, 1, -1)
    sel = fill.astype(bool)

    pts = np.asarray(grid[sel], float)
    ok = np.isfinite(pts).all(axis=1) & (pts[:, 2] > 1.0)
    real = pts[ok]

    unit = _unit(axis) if axis is not None else None
    # Fit the brush surface on the shaft itself, not on the whole silhouette.
    fit_pts = real
    if unit is not None and len(real) >= min_pts:
        keep = shaft_inliers(real, unit, tip, radius_mm)
        if keep is not None and int(keep.sum()) >= min_pts:
            fit_pts = real[keep]
    if len(fit_pts) < min_pts:
        if len(real) >= 30:
            return real
        return None
    med = np.median(fit_pts, axis=0)
    dist = np.linalg.norm(fit_pts - med, axis=1)
    core = fit_pts[dist <= np.percentile(dist, 90)]
    if len(core) < 30:
        core = fit_pts
    center = np.median(core, axis=0)
    _, _, vt = np.linalg.svd(core - center, full_matrices=False)
    normal = _unit(vt[-1])
    if normal is None:
        return real

    ys, xs = np.nonzero(sel)
    dx = (xs.astype(np.float64) - k["cx"]) / k["fx"]
    dy = (ys.astype(np.float64) - k["cy"]) / k["fy"]
    denom = normal[0] * dx + normal[1] * dy + normal[2]
    num = float(np.dot(normal, center))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = num / denom
    good = np.isfinite(z) & (z > 1.0) & (np.abs(denom) > 1e-6)
    if not good.any():
        return real
    out = np.stack([dx[good] * z[good], dy[good] * z[good], z[good]], axis=1)
    if unit is not None:
        keep = shaft_inliers(out, unit, tip, radius_mm)
        if keep is not None and int(keep.sum()) >= 40:
            out = out[keep]
    return out



def compose(pose_vp: dict | None, camera: dict | None, dot: dict | None = None,
            imu: dict | None = None, paper: dict | None = None, mask=None):
    """Mask axis + IMU verticality + paper block -> one camera-frame brush pose.

    axis: SAM3 mask (real measurement) -> ROI PCA fallback.
    sign: IMU says the brush is upright -> the shaft points up; else it points
          from the tip towards the masked body.
    tip :  extreme mask point along -axis (the bristles end), else the dot.
    gap :  signed distance tip -> paper plane (the block's top face).
    """
    if camera is None:
        return {"pose_ok": False, "pose_reason": "no camera frame"}
    from depth_grid import camera_grid
    grid = camera_grid(camera)

    if mask is None:
        mask = (pose_vp or {}).get("mask")
    axis, body_center, source, px_dir = None, None, None, None
    mask_pts = None
    if pose_vp and pose_vp.get("ok") and mask is not None and grid is not None:
        pts = grid[np.asarray(mask, bool)]
        ok = np.isfinite(pts).all(axis=1) & (pts[:, 2] > 1.0)
        if ok.sum() >= 20:
            mask_pts = pts[ok]
            body_center = np.median(mask_pts, axis=0)
            axis = np.asarray(pose_vp["axis_camera"], float)
            source = "sam3"
            ys, xs = np.nonzero(np.asarray(mask, bool))
            px_dir = (float(xs.mean()), float(ys.mean()))

    tip = None
    depth_info = None
    dot_px = None
    other_end = None
    # The mask usually also covers the hand holding the rig, and a line fitted to
    # all of it leans towards the body. Re-fit on the shaft cylinder inliers: the
    # axis is what this demo actually needs, so it must not follow the hand.
    if axis is not None and mask_pts is not None and len(mask_pts) >= 120:
        refined, core = refine_axis(mask_pts, axis, None, SHAFT_RADIUS_MM)
        if refined is not None:
            axis = refined
            mask_pts = core
            body_center = np.median(core, axis=0)
    if axis is not None and mask_pts is not None and len(mask_pts) >= 60:
        unit = axis / max(float(np.linalg.norm(axis)), 1e-12)
        proj = mask_pts @ unit
        lo = proj <= np.percentile(proj, 3.0)
        hi = proj >= np.percentile(proj, 97.0)
        if int(lo.sum()) >= 8 and int(hi.sum()) >= 8:
            p_lo = np.median(mask_pts[lo], axis=0)
            p_hi = np.median(mask_pts[hi], axis=0)
            from depth_grid import intrinsics
            _k = intrinsics()
            tip, other_end = _pick_tip(p_lo, p_hi, paper,
                                       lambda p: project(np.asarray(p).reshape(1, 3), _k)[0])

    # No usable depth on the shaft (black, thin objects return nothing): derive the
    # axis from the mask's 2D principal direction at the mask's own depth. This is
    # what keeps a shaft line available whenever a mask exists at all.
    if axis is None or tip is None:
        if mask is not None and grid is not None:
            mk = np.asarray(mask, bool)
            ys, xs = np.nonzero(mk)
            if len(xs) >= 40:
                pts2 = np.stack([xs, ys], 1).astype(np.float32)
                mean2 = pts2.mean(0)
                _, sv2, vt2 = np.linalg.svd(pts2 - mean2, full_matrices=False)
                du, dv = float(vt2[0, 0]), float(vt2[0, 1])
                from depth_grid import intrinsics
                k2 = intrinsics()
                d3 = np.array([du / k2["fx"], dv / k2["fy"], 0.0], float)
                nn = float(np.linalg.norm(d3))
                if nn > 1e-9:
                    unit2 = d3 / nn
                    # Depth for the 2D-derived axis: paper plane / scene mode /
                    # near-neighbour, weighted (config `depth_weights`).
                    zs = grid[:, :, 2][mk]
                    zs = zs[zs > 1.0]
                    mask_d = float(np.median(zs)) if zs.size >= 30 else None
                    near_d = None
                    for ksz in (9, 15, 25, 41):
                        dil = cv2.dilate(mk.astype(np.uint8),
                                         np.ones((ksz, ksz), np.uint8)) > 0
                        zz = grid[:, :, 2][dil]
                        zz = zz[zz > 1.0]
                        if zz.size >= 30:
                            near_d = float(np.median(zz))
                            break
                    paper_d = None
                    if paper and paper.get("pose_ok") and "tip_camera_mm" in paper:
                        paper_d = float(paper["tip_camera_mm"][2])
                    mode_d = _mode_depth(grid)
                    depth = _fuse_depth(paper_d, mode_d, near_d) or mask_d
                    depth_src = {"paper": None if paper_d is None else round(paper_d, 1),
                                 "mode": None if mode_d is None else round(mode_d, 1),
                                 "near": None if near_d is None else round(near_d, 1),
                                 "mask": None if mask_d is None else round(mask_d, 1),
                                 "used": None if depth is None else round(depth, 1)}
                    depth_info = depth_src
                    if depth is not None:
                        proj2 = pts2 @ np.array([du, dv])
                        ends_px = [pts2[int(np.argmax(proj2))], pts2[int(np.argmin(proj2))]]
                        px_to_mm = lambda p_: np.array([(p_[0] - k2["cx"]) / k2["fx"] * depth,
                                                        (p_[1] - k2["cy"]) / k2["fy"] * depth,
                                                        depth], float)
                        e_a, e_b = px_to_mm(ends_px[0]), px_to_mm(ends_px[1])
                        tip2, other2 = _pick_tip(e_a, e_b, paper,
                                                 lambda p: project(np.asarray(p).reshape(1, 3), k2)[0])
                        axis = unit2
                        body_center = np.median([e_a, e_b], axis=0)
                        if tip is None:
                            tip = tip2
                            other_end = other2
                            source = "mask2d"
                            px_dir = (float(mean2[0]), float(mean2[1]))
    if tip is None and axis is not None and mask is not None:
        # Thin brush: too few 3D points. The bristles are the lowest mask pixel.
        ys, xs = np.nonzero(np.asarray(mask, bool))
        if len(ys):
            k = np.argmax(ys)
            hit = point_at_px(grid, float(xs[k]), float(ys[k]))
            if hit is not None:
                tip = hit[0]

    if tip is None and dot is not None:
        hit = point_at_px(grid, dot["u"], dot["v"])
        if hit is not None:
            tip = hit[0]
            dot_px = [round(dot["u"], 1), round(dot["v"], 1)]

    if axis is None and tip is not None and dot is not None:
        roi = axis_from_roi(grid, dot["u"], dot["v"], z_tip=float(tip[2]))
        if roi is not None:
            axis, body_center, source = roi["axis"], roi["center"], "roi"
            px_dir = roi["px"]

    # Verticality is only an initial-position aid: it must not constrain the
    # running pose. The shaft sign always comes from the geometry (tip -> body).
    imu = imu or {}
    tilt = imu.get("tilt_deg")
    upright = bool(tilt is not None and float(tilt) <= 15.0)
    directed = False
    if axis is not None:
        unit = axis / max(float(np.linalg.norm(axis)), 1e-12)
        ref = other_end if other_end is not None else body_center
        if tip is not None and ref is not None:
            vec = ref - tip
            if float(np.linalg.norm(vec)) > 1e-6:
                if float(np.dot(unit, vec)) < 0:
                    unit = -unit
                directed = True
        axis = unit

    out = {"pose_ok": axis is not None and tip is not None,
           "frame": "camera", "axis_source": source, "axis_directed": directed,
           "imu_tilt_deg": None if tilt is None else round(float(tilt), 2),
           "imu_upright": upright,
           "vision_quality": (pose_vp or {}).get("vision_quality")}
    if depth_info:
        out["depth_sources"] = depth_info
    if tip is not None:
        out["tip_camera_mm"] = [round(float(x), 1) for x in tip]
    if axis is not None:
        out["axis_camera"] = [round(float(x), 4) for x in axis]
    if body_center is not None and tip is not None:
        out["shaft_len_mm"] = round(float(np.linalg.norm(body_center - tip)), 1)
    if px_dir is not None:
        out["body_px"] = [round(px_dir[0], 1), round(px_dir[1], 1)]
    if dot_px is not None:
        out["dot_px"] = dot_px

    if paper and paper.get("pose_ok") and "tip_camera_mm" in paper and tip is not None:
        n = np.asarray(paper["axis_camera"], float)      # block normal
        c0 = np.asarray(paper["tip_camera_mm"], float)   # block top centre
        out["paper_plane_c_mm"] = [round(float(x), 1) for x in c0]
        out["paper_normal"] = [round(float(x), 4) for x in n]
        out["paper_gap_mm"] = round(float(np.dot(n, tip - c0)), 1)

    if not out["pose_ok"]:
        out["pose_reason"] = ("no SAM3 mask axis" if axis is None
                              else "no tip (neither mask extreme nor red dot)")
    return out


def project(points_mm, k: dict):
    """Camera-frame mm -> pixel coordinates (pinhole, no distortion)."""
    p = np.asarray(points_mm, float).reshape(-1, 3)
    z = np.clip(p[:, 2], 1e-3, None)
    u = p[:, 0] / z * k["fx"] + k["cx"]
    v = p[:, 1] / z * k["fy"] + k["cy"]
    return np.stack([u, v], axis=1)


def annotate(rgb: np.ndarray, pose: dict, mask=None) -> np.ndarray:
    """Overlay built from ONE SamResult: mask contour + 3D shaft + tip + label.

    Drawing the contour here (not in a separate branch) is what keeps the mask
    outline and the axis line in the same frame instead of alternating.
    """
    img = np.asarray(rgb).copy()
    if img.ndim == 3 and img.shape[2] == 4:
        img = img[:, :, :3]
    if mask is not None:
        m = np.asarray(mask, bool)
        if m.shape == img.shape[:2] and m.any():
            edge = cv2.Canny(m.astype(np.uint8) * 255, 50, 150) > 0
            img[edge] = (255, 255, 255)
    tip = pose.get("tip_camera_mm")
    axis = pose.get("axis_camera")
    if tip and axis:
        try:
            from depth_grid import intrinsics
            k = intrinsics()
            a = np.asarray(axis, float)
            ends = np.stack([np.asarray(tip, float) - a * 20.0,
                             np.asarray(tip, float) + a * 160.0])
            px = project(ends, k)
            cv2.line(img, (int(px[0, 0]), int(px[0, 1])), (int(px[1, 0]), int(px[1, 1])),
                     (90, 220, 255), 2)
            cv2.circle(img, (int(px[0, 0]), int(px[0, 1])), 5, (0, 255, 120), -1)
        except Exception:
            pass
    dot = pose.get("dot_px")
    if dot:
        cv2.drawMarker(img, (int(dot[0]), int(dot[1])), (0, 255, 120), cv2.MARKER_CROSS, 14, 2)
    if tip:
        gap = pose.get("paper_gap_mm")
        text = (f"tip {tip[0]:.0f}/{tip[1]:.0f}/{tip[2]:.0f} mm | {pose.get('axis_source') or '-'}"
                + (f" | gap {gap:.0f} mm" if gap is not None else "")
                + (f" | IMU {pose['imu_tilt_deg']:.1f}deg" if pose.get("imu_tilt_deg") is not None else "")
                + (f" | hold {pose['stale_ms']:.0f} ms" if pose.get("stale_ms") else ""))
    else:
        text = f"no pose: {pose.get('pose_reason', '')}"
    cv2.putText(img, text, (12, img.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX,
                0.5, (255, 255, 255), 2, cv2.LINE_AA)
    return img
