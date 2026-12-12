"""White fixture block as the demo's position anchor.

The block is bright and low-saturation, and unlike the black actuator it returns
solid depth, so it gives a stable 3D point (and plane normal) in camera frames.
The background wall is also bright, hence the near-depth filter.

Plane fitting is RANSAC + inlier-only refinement: a plain SVD over every masked
pixel is dragged around by depth bleed along the component edges, which used to
produce a 700 mm-deep "plane" and a paper frame nobody could trust.
"""
from __future__ import annotations

import cv2
import numpy as np

MIN_AREA = 1200
MAX_AREA = 60000
MIN_FILL = 0.45
NEAR_MM = (150.0, 1300.0)      # fixture blocks sit on the near table
# Bright neutral light first. Later steps also widen the saturation limit: a
# warm ring light tints the white block (S≈100 instead of <60) long before it
# dims, and a fixed S<60 silently loses it. Only the white test is relaxed —
# the depth band, RANSAC ratio, RMS, extent and camera-facing normal still gate.
WHITE_STEPS = ((145, 60), (128, 90), (112, 108))

RANSAC_ITERS = 200
RANSAC_TOL_MM = 8.0
RANSAC_MAX_PTS = 4000          # estimate on a subsample, score on everything
MIN_INLIER_RATIO = 0.60
MAX_PLANE_RMS_MM = 5.0
MAX_PLANE_EXTENT_MM = 200.0    # a 100 mm block, not a 1 m slice of the table


def _ransac_plane(pts, tol=RANSAC_TOL_MM, iters=RANSAC_ITERS, seed=20261212):
    """Dominant plane of `pts` (Nx3 mm) -> centre/normal/inliers, or None."""
    if pts is None or len(pts) < 60:
        return None
    sample = pts
    if len(sample) > RANSAC_MAX_PTS:
        keep = np.linspace(0, len(pts) - 1, RANSAC_MAX_PTS).astype(int)
        sample = pts[keep]
    rng = np.random.default_rng(seed)
    best_n = None
    best_cnt = -1
    best_p0 = None
    for _ in range(iters):
        i = rng.choice(len(sample), 3, replace=False)
        p0, p1, p2 = sample[i]
        n = np.cross(p1 - p0, p2 - p0)
        ln = float(np.linalg.norm(n))
        if ln < 1e-9:
            continue
        n = n / ln
        cnt = int((np.abs((sample - p0) @ n) <= tol).sum())
        if cnt > best_cnt:
            best_cnt, best_n, best_p0 = cnt, n, p0
            # Once almost every point sits on the plane there is nothing left
            # for the remaining iterations to improve; stop instead of burning
            # the GUI thread for the full iteration budget.
            if best_cnt >= 0.95 * len(sample):
                break
    if best_n is None:
        return None
    inl = np.abs((pts - best_p0) @ best_n) <= tol
    q = pts[inl]
    if len(q) < 60:
        return None
    center = np.median(q, axis=0)
    _, _, vt = np.linalg.svd(q - center, full_matrices=False)
    n = np.asarray(vt[-1], float)
    n = n / max(float(np.linalg.norm(n)), 1e-12)
    if n[1] > 0:                  # camera Y points down: a paper face points up
        n = -n
    d = (q - center) @ n
    return {"normal": n, "center": center, "inliers": inl,
            "rms": float(np.sqrt(np.mean(d * d))),
            "count": int(inl.sum()), "ratio": float(inl.sum() / len(pts)),
            "extent": float(np.max(q.max(0) - q.min(0)))}


def paper_axes(normal):
    """Paper frame rows [x, y, normal]: x = image LEFT, y = TOWARD the camera.

    The grid is drawn over x,y in [-2h, 0] and the block sits on its origin, so
    the block ends up on the paper's far-right corner and the working area in
    front of it (image right, away from the camera) maps to negative x/y, i.e.
    inside the grid. Both axes are flipped together, so [x, y, n] stays
    right-handed.

    Signs are fixed by the camera, not by SVD: eigenvector signs flip between
    frames, which made the block jump between opposite grid corners.
    """
    n = np.asarray(normal, float)
    n = n / max(float(np.linalg.norm(n)), 1e-12)
    view = np.array([0.0, 0.0, 1.0])
    t = view - float(view @ n) * n
    if float(np.linalg.norm(t)) < 0.2:      # plane faces the camera dead-on
        view = np.array([0.0, 1.0, 0.0])
        t = view - float(view @ n) * n
    tn = float(np.linalg.norm(t))
    if tn < 1e-6:
        return None
    y = -t / tn                            # toward the camera
    x = np.cross(y, n)                     # image left
    x = x / max(float(np.linalg.norm(x)), 1e-12)
    return np.stack([x, y, n])


def find_paper_block(rgb, grid):
    """Best near-white planar block -> mask + 3D centre + paper frame, or None.

    "White" is a lighting assumption, not a property of the block: in a dark room
    the same fixture reads V~120 instead of V~190 and a fixed threshold silently
    drops it (measured: largest candidate 1118 px at V>145 vs 7716 px at V>120).
    The threshold is therefore tried in steps, but nothing geometric is relaxed:
    every candidate still has to pass the depth band, the RANSAC inlier ratio,
    the plane RMS and the extent limit, and the strict pass always wins first.
    """
    if rgb is None:
        return None
    a = np.asarray(rgb)
    hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV)
    v = hsv[:, :, 2].astype(np.int16)
    s = hsv[:, :, 1].astype(np.int16)
    rejects = []
    for v_thr, s_thr in WHITE_STEPS:
        white = ((v > v_thr) & (s < s_thr)).astype(np.uint8)
        white = cv2.morphologyEx(white, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        white = cv2.morphologyEx(white, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))

        n, labels, stats, cents = cv2.connectedComponentsWithStats(white, 8)
        cands = []
        for i in range(1, n):
            x, y, w, h, area = [int(t) for t in stats[i]]
            if not (MIN_AREA <= area <= MAX_AREA):
                continue
            fill = area / float(max(1, w * h))
            if fill < MIN_FILL:
                continue
            comp = labels == i
            pts = None
            ok_px = None
            if grid is not None:
                ok_px = comp & np.isfinite(grid).all(axis=2) & (grid[:, :, 2] > 1.0)
                pts = grid[ok_px]
            if pts is None or len(pts) < 300:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} no depth "
                               f"({0 if pts is None else len(pts)} pts)")
                continue
            zmed = float(np.median(pts[:, 2]))
            if not (NEAR_MM[0] <= zmed <= NEAR_MM[1]):
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} z={zmed:.0f} outside near band")
                continue
            fit = _ransac_plane(pts)
            if fit is None:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} plane failed")
                continue
            R = paper_axes(fit["normal"])
            if R is None or R[2][2] > -0.05:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} edge-on plane "
                               f"nz={fit['normal'][2]:+.2f}")
                continue
            if fit["ratio"] < MIN_INLIER_RATIO:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} inlier {fit['ratio']*100:.0f}%")
                continue
            if fit["rms"] > MAX_PLANE_RMS_MM:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} rms {fit['rms']:.1f} mm")
                continue
            if fit["extent"] > MAX_PLANE_EXTENT_MM:
                rejects.append(f"V>{v_thr}/S<{s_thr} #{i} area={area} extent {fit['extent']:.0f} mm")
                continue
            # Rebuild the pixel mask from the 3D inliers so consumers (cloud,
            # overlay) see exactly the planar surface, not the edge bleed.
            pixel_inl = np.zeros_like(comp)
            pixel_inl[ok_px] = fit["inliers"]
            cands.append({"score": float(area) * fill, "mask": pixel_inl, "area": area,
                          "fill": fill, "bbox": (x, y, w, h),
                          "px": (float(cents[i][0]), float(cents[i][1])),
                          "fit": fit, "R": R, "depth_mm": zmed})

        if not cands:
            continue
        best = max(cands, key=lambda c: c["score"])
        fit = best["fit"]
        R = best["R"]
        center = fit["center"]
        return {"ok": True, "mask": best["mask"], "area": best["area"],
                "fill": best["fill"], "bbox": best["bbox"], "px": best["px"],
                "center_mm": [round(float(t), 1) for t in center],
                "origin_mm": [round(float(t), 1) for t in center],
                "normal": [round(float(t), 4) for t in fit["normal"]],
                "R_paper_from_camera": [[round(float(t), 5) for t in row] for row in R],
                "plane_rms_mm": round(fit["rms"], 2),
                "inlier_ratio": round(fit["ratio"], 3),
                "extent_mm": round(fit["extent"], 1),
                "points": fit["count"],
                "depth_mm": round(float(center[2]), 1),
                "v_thr": int(v_thr),
                "reject": rejects[-6:]}

    return {"ok": False, "reject": rejects[:6], "v_thr": None}


def anchor_pose(anchor: dict | None):
    """Camera-frame demo pose: block top centre = tip, face normal = shaft axis.

    This is a *fixture* pose, not a measurement of the brush: it holds while the
    brush starts from the block. IMU (or a mask on the brush itself) replaces the
    axis once available.
    """
    if not anchor or not anchor.get("ok") or "center_mm" not in anchor:
        reason = "no white block anchor"
        if anchor and anchor.get("reject"):
            reason = " | ".join(anchor["reject"])
        return {"pose_ok": False, "pose_reason": reason}
    center = np.asarray(anchor["center_mm"], float)
    axis = np.asarray(anchor.get("normal", [0.0, -1.0, 0.0]), float)
    return {"pose_ok": True,
            "frame": "camera",
            "tip_camera_mm": [round(float(x), 1) for x in center],
            "axis_camera": [round(float(x), 4) for x in axis],
            "axis_source": "paper-block-normal",
            "R_paper_from_camera": anchor.get("R_paper_from_camera"),
            "paper_origin_mm": anchor.get("origin_mm"),
            "anchor_bbox": list(anchor.get("bbox", [])),
            "anchor_area": anchor.get("area"),
            "plane_rms_mm": anchor.get("plane_rms_mm"),
            "anchor_inlier_ratio": anchor.get("inlier_ratio"),
            "anchor_points": anchor.get("points"),
            "anchor_depth_mm": anchor.get("depth_mm")}


def draw_anchor(rgb, pose: dict):
    """Mark the anchor block and the posed tip on the live colour view."""
    if not pose or not pose.get("pose_ok"):
        return rgb
    # The colour view can be a read-only view of the patch output; OpenCV refuses
    # to draw into it, so always draw on a writable copy.
    img = np.array(rgb, copy=True)
    bbox = pose.get("anchor_bbox") or []
    if len(bbox) == 4:
        x, y, w, h = [int(v) for v in bbox]
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 255, 255), 2)
        cv2.drawMarker(img, (x + w // 2, y + h // 2), (0, 255, 120), cv2.MARKER_CROSS, 18, 2)
    tip = pose.get("tip_camera_mm")
    if tip:
        txt = (f"anchor {tip[0]:.0f}/{tip[1]:.0f}/{tip[2]:.0f} mm | "
               f"rms {pose.get('plane_rms_mm')} | inl {pose.get('anchor_inlier_ratio')}")
        cv2.putText(img, txt, (12, img.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (255, 255, 255), 2, cv2.LINE_AA)
    return img
