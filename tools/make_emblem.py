"""Build ``studio/assets/emblem_{light,dark}.png`` from the supplied logo art.

The drawing is the project's own artwork and its shapes are used as drawn --
this script never redraws the goat, the marten or the seal.  It does four
things, all at pixel level, and records exactly what they are:

1. **Colour regrade.**  The artwork's own palette is anchored to the studio
   palette (``material_theme.PALETTES``) and every pixel keeps its deviation
   from its anchor, so gradients and anti-aliased edges survive.  The warm
   amber-on-cream of the original reads as a food-brand seal; the studio is a
   brush-sensing tool, so it moves onto ink-teal / rice-paper / 泥金.
2. **The cloud scroll on the goat is removed.**  The ochre 云纹 curl on the
   goat's flank is inpainted away from its own surroundings, leaving the body
   clean -- clouds are decorative folk ornament and pull against the
   instrument-like tone wanted here.
3. **The ring of plain dots becomes a ring of stars.**  Same ring, same
   centres (measured off the artwork: 42 positions, R = 512.4 px about
   625.1, 626.9), redrawn as four-point sparkles of alternating size.
4. **Everything outside the disc becomes transparent**, including the band
   *under* the ring where the original carried a solid card.  Only the disc,
   its rim and the stars survive, so the emblem drops onto whatever ground the
   opening page paints.

A few restrained additions carry the "technical instrument" note asked for:
a cooler disc, a bright rim light, and a thin broken HUD ring with ticks
between the disc and the stars.

Run from the repo root with the source artwork beside it:

    python tools/make_emblem.py path/to/source_logo.png
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "studio" / "assets"
SIZE = 900                      # shipped size (the source is 1254 px square)

# ---- geometry measured off the source artwork ---------------------------
CX, CY = 625.05, 626.91         # centre of the dotted ring (least-squares fit)
DISC_R = 462.5                  # outer edge of the teal disc
RING_R = 512.42                 # radius the dots sit on
STAR_N = 42                     # 360 / 8.571 measured spacing
SUN = (916.0, 205.0, 24.0)      # the small plain sun in the original

# ---- colour anchors: (found in the artwork, replacement, keep deviation) --
MAPS = {
    "light": [
        ((252, 243, 231), (236, 230, 214), 1.0),   # card ground (cropped away)
        ((253, 243, 233), (255, 253, 247), 1.0),   # the goat      -> paper
        ((31, 82, 76),   (19, 66, 68),   1.0),     # disc          -> cool ink-teal
        ((209, 154, 72), (169, 120, 46), 1.0),     # gold          -> 泥金
        ((77, 50, 21),   (26, 36, 39),   1.0),     # eye           -> ink
    ],
    "dark": [
        ((252, 243, 231), (241, 232, 212), 1.0),
        ((253, 243, 233), (246, 240, 224), 1.0),
        ((31, 82, 76),   (17, 60, 63),   1.0),
        ((209, 154, 72), (200, 160, 98), 1.0),
        ((77, 50, 21),   (10, 20, 23),   1.0),
    ],
}
SIGMA = 22.0
SUN_COLOR = {"light": (184, 67, 47), "dark": (208, 85, 63)}
STAR_COLOR = {"light": (31, 95, 94), "dark": (126, 198, 190)}
RIM_COLOR = {"light": (86, 162, 156), "dark": (108, 180, 172)}
HUD_COLOR = {"light": (52, 122, 120), "dark": (126, 198, 190)}


def regrade(src, mode):
    flat = src.reshape(-1, 3)
    anchors = np.array([m[0] for m in MAPS[mode]], float)
    targets = np.array([m[1] for m in MAPS[mode]], float)
    keep = np.array([m[2] for m in MAPS[mode]], float)[:, None]
    d2 = ((flat[:, None, :] - anchors[None, :, :]) ** 2).sum(-1)
    wgt = np.exp(-d2 / (2 * SIGMA ** 2))
    wgt /= np.maximum(wgt.sum(1, keepdims=True), 1e-9)
    cand = targets[None, :, :] + (flat[:, None, :] - anchors[None, :, :]) * keep[None, :, :]
    return (wgt[:, :, None] * cand).sum(1).reshape(src.shape)


def cloud_mask(src):
    """The ochre cloud scroll on the goat's flank.

    Taken as *anything coloured* inside the scroll's own box -- the ochre
    curls plus their pale anti-aliased halo -- rather than just pixels that
    match the gold anchor, because the halo is what shows up as a smudge if
    it is left behind.  Teal is excluded so the disc behind the body is safe.
    """
    box = np.zeros(src.shape[:2], bool)
    box[648:832, 185:512] = True
    hi = src.max(-1)
    lo = src.min(-1)
    sat = hi - lo
    teal = (src[:, :, 1] > src[:, :, 0] + 10) & (src[:, :, 2] > src[:, :, 0] + 5)
    # the artwork's cream itself carries a little warmth (saturation ~20), so
    # the threshold sits just above it: this catches the ochre curls and the
    # pale inner strokes of the scroll, which otherwise linger as faint specks
    return box & (sat > 26) & ~teal


def grow(mask, n=3):
    out = mask.copy()
    for _ in range(n):
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g
    return out


def inpaint(img, mask, donors):
    """Fill ``mask`` by diffusing colour inwards from ``donors`` only.

    ``donors`` deliberately excludes the teal leaf strokes beside the cloud:
    letting them donate smears green blocks into the goat's flank.  Diffusing
    (rather than painting a flat colour) keeps the body's own soft shading, so
    the repair leaves no lighter ghost where the cloud used to be.
    """
    out = img.copy()
    todo = mask.copy()
    known = donors & ~mask
    for _ in range(600):
        if not todo.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(out.shape[:2])
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(np.roll(out, dy, 0), dx, 1) * np.roll(np.roll(known, dy, 0), dx, 1)[..., None]
            cnt += np.roll(np.roll(known, dy, 0), dx, 1)
        edge = todo & (cnt > 0)
        if not edge.any():
            break
        out[edge] = acc[edge] / cnt[edge][:, None]
        todo &= ~edge
        known |= edge
    # a couple of smoothing passes inside the repair so it blends seamlessly
    for _ in range(6):
        acc = np.zeros_like(out)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            acc += np.roll(np.roll(out, dy, 0), dx, 1)
        blur = acc / 4.0
        out[mask] = blur[mask]
    return out


def disc_shape(h, w):
    yy, xx = np.mgrid[0:h, 0:w]
    return np.hypot(xx - CX, yy - CY)


def star_mask(h, w, cx, cy, r, sharp=2.6):
    """A four-point sparkle: |x|^k + |y|^k = r^k with k < 1 (concave sides)."""
    y0, y1 = max(0, int(cy - r - 2)), min(h, int(cy + r + 3))
    x0, x1 = max(0, int(cx - r - 2)), min(w, int(cx + r + 3))
    if y0 >= y1 or x0 >= x1:
        return None
    yy, xx = np.mgrid[y0:y1, x0:x1]
    nx = np.abs(xx - cx) / r
    ny = np.abs(yy - cy) / r
    k = 1.0 / sharp
    d = nx ** k + ny ** k
    return (y0, y1, x0, x1), np.clip((1.0 - d) * r * 0.9 + 0.5, 0.0, 1.0)


def build(mode, source):
    src = np.asarray(Image.open(source).convert("RGB"), float)
    h, w, _ = src.shape

    # 2) the cloud scroll goes: it sits on the goat's white flank, so the
    # curls and their halo are simply painted out in the body's own paper
    # colour.  (Neighbour-average inpainting was tried first and smeared the
    # teal leaf strokes beside the cloud into blocks -- the leaves are part of
    # the drawing and must stay untouched.)
    cloud = grow(cloud_mask(src), 6)
    out = regrade(src, mode)
    teal_src = (src[:, :, 1] > src[:, :, 0] + 10) & (src[:, :, 2] > src[:, :, 0] + 5)
    out = inpaint(out, cloud, donors=~grow(teal_src, 2))

    r = disc_shape(h, w)

    # 1b) the plain sun -> cinnabar, by position (too close in hue to the gold)
    sx, sy, sr = SUN
    yy, xx = np.mgrid[0:h, 0:w]
    rs = np.hypot(xx - sx, yy - sy)
    lum = src.mean(-1)
    sun = (rs <= sr + 3) & (lum > 120) & (src[:, :, 2] < 170)
    edge = np.clip((sr + 1.5 - rs) / 2.0, 0, 1) * sun
    out = out * (1 - edge[..., None]) + np.array(SUN_COLOR[mode], float) * edge[..., None]

    # 4) alpha: the disc only -- the card under the ring goes transparent
    alpha = np.clip((DISC_R + 0.5 - r) / 1.6, 0.0, 1.0)

    # a cooler core and a bright rim light, so the disc reads as an instrument
    # face rather than a flat sticker
    core = np.clip(1.0 - (r / DISC_R) ** 2, 0.0, 1.0)[..., None]
    out = out * (1.0 - 0.10 * core) + np.array(RIM_COLOR[mode], float) * 0.0
    rim = np.clip(1.0 - np.abs(r - (DISC_R - 3.0)) / 4.0, 0.0, 1.0)
    rim *= (r <= DISC_R + 1.0)
    out = out * (1 - 0.55 * rim[..., None]) + np.array(RIM_COLOR[mode], float) * 0.55 * rim[..., None]

    # a thin broken HUD ring with ticks, between the disc and the stars
    hud_r = DISC_R + 19.0
    ang = (np.degrees(np.arctan2(yy - CY, xx - CX)) % 360)
    on_ring = np.clip(1.0 - np.abs(r - hud_r) / 1.4, 0.0, 1.0)
    gaps = ((82, 98), (172, 188), (262, 278), (352, 368))
    for g0, g1 in gaps:
        on_ring *= ~((ang > g0) & (ang < g1))
    tick = np.clip(1.0 - np.abs(r - hud_r) / 4.5, 0.0, 1.0) * (np.abs((ang % 30) - 15) > 14.4)
    hud = np.clip(on_ring + tick, 0.0, 1.0) * 0.9
    mark = hud > 0.02
    out[mark] = np.array(HUD_COLOR[mode], float)
    alpha = np.maximum(alpha, hud)

    # 3) the ring of dots becomes a ring of stars
    star_rgb = np.array(STAR_COLOR[mode], float)
    for i in range(STAR_N):
        a = 2 * np.pi * i / STAR_N - np.pi / 2
        cx, cy = CX + RING_R * np.cos(a), CY + RING_R * np.sin(a)
        rr = 17.0 if i % 2 == 0 else 10.5
        got = star_mask(h, w, cx, cy, rr)
        if got is None:
            continue
        (y0, y1, x0, x1), m = got
        sub = out[y0:y1, x0:x1]
        out[y0:y1, x0:x1] = sub * (1 - m[..., None]) + star_rgb * m[..., None]
        alpha[y0:y1, x0:x1] = np.maximum(alpha[y0:y1, x0:x1], m)

    rgba = np.dstack([np.clip(out, 0, 255), np.clip(alpha, 0, 1) * 255]).astype(np.uint8)
    img = Image.fromarray(rgba, "RGBA").resize((SIZE, SIZE), Image.LANCZOS)
    return img


def main(source):
    OUT.mkdir(parents=True, exist_ok=True)
    for mode in ("light", "dark"):
        path = OUT / f"emblem_{mode}.png"
        build(mode, source).save(path, optimize=True)
        print("wrote", path)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/mnt/user-data/uploads/1794759948654_image.png")
