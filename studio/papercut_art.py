"""Drawing for the goat-and-marten journey theme (山羊与黄貂).

Pure drawing code (numpy + QPainter): no timers, no widgets.

* The two characters are **written with a brush** in a sparse 写意 manner:
  one long line from the goat's rump over its back and neck to the nose, a
  sweeping horn, thin legs with a swelling at the knee; the marten a quick
  back line, a dark cap and a bushy tail that runs out into dry streaks (飞白).
  The body itself is mostly paper left white (goat) or a pale ochre wash
  (marten), with a touch of yellow at the marten's throat.
* Under the ink the characters are still sets of pieces pinned at joints
  (``Puppet``): a pose is one angle per joint, so all chapter choreography
  is unchanged.  The pieces are no longer shown as paper; they only carry the
  strokes (each stroke is anchored to points on one or more pieces, so it
  bends across the joints) and give the silhouette for the wash.
* The brush itself lives in ``ink_brush`` (numpy only).  Each stroke has three
  textures that change every second frame, so the ink breathes like
  hand-inked animation.
* The scenery keeps its paper-cut language: flat hill layers with a hand-cut
  edge throwing a small shadow, stippled light along the crests.

Unit space for the puppets is screen-like (y grows downwards), the characters
face right, and ``(0, 0)`` of a puppet is the point on the ground below it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6 import QtCore, QtGui

import anatomy as N
import ink_brush as B
from material_theme import PALETTES

BOIL_VARIANTS = 3


# --------------------------------------------------------------------------
# Colour helpers (shared with the motion layer)
# --------------------------------------------------------------------------
def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def qcolor(hex_color, alpha=255):
    r, g, b = _rgb(hex_color)
    return QtGui.QColor(r, g, b, max(0, min(255, int(alpha))))


def _to_pixmap(rgb, alpha):
    h, w = alpha.shape
    a = np.clip(alpha, 0.0, 1.0)
    buf = np.empty((h, w, 4), np.uint8)
    buf[..., 0] = (rgb[2] * a).astype(np.uint8)
    buf[..., 1] = (rgb[1] * a).astype(np.uint8)
    buf[..., 2] = (rgb[0] * a).astype(np.uint8)
    buf[..., 3] = (255 * a).astype(np.uint8)
    image = QtGui.QImage(buf.data, w, h, 4 * w, QtGui.QImage.Format_ARGB32_Premultiplied)
    return QtGui.QPixmap.fromImage(image.copy())


def stipple_ground(width, height, mode, seed=7, cell=220, strength=1.0):
    """Tileable stippled triangles and domes (the window ground)."""
    width, height = max(8, int(width)), max(8, int(height))
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    density = np.zeros((height, width), np.float32)
    rows = int(height / cell) + 3
    cols = int(width / (2 * cell)) + 3
    for r in range(-1, rows):
        base_y = r * cell + cell * 0.62
        for c in range(-1, cols):
            cx = c * 2 * cell + (cell if r % 2 else 0.0)
            t = np.clip((yy - (base_y - cell)) / cell, 0.0, 1.0)
            inside = (t > 0) & (yy <= base_y) & (np.abs(xx - cx) <= t * cell)
            density += np.where(inside, t ** 2.2 * 0.20, 0.0)
            dx, dy = xx - (cx + cell), yy - base_y
            rad = cell * 0.56
            inside = (dy <= 0) & (dx * dx + dy * dy <= rad * rad)
            rise = np.clip(1.0 + dy / rad, 0.0, 1.0)
            density += np.where(inside, rise ** 1.8 * 0.15, 0.0)
    density = np.minimum(density, 0.36)
    dots = rng.random((height, width), dtype=np.float32) < density
    base = 0.50 if mode == "dark" else 0.34
    return _to_pixmap(_rgb(PALETTES[mode]["grain"]), dots.astype(np.float32) * base * strength)


def paper_fibre(width, height, mode, seed=21, amount=0.08):
    """Sparse fibres and specks laid over painted scenes, like handmade paper."""
    rng = np.random.default_rng(seed)
    noise = rng.random((int(height), int(width)), dtype=np.float32)
    alpha = np.where(noise < amount, 0.16, 0.0).astype(np.float32)
    return _to_pixmap(_rgb(PALETTES[mode]["grain"]), alpha)


def brush_stroke_path(width, height):
    """A tapered ink stroke (used as the navigation marker)."""
    w, h = float(width), float(height)
    p = QtGui.QPainterPath()
    p.moveTo(0, h * 0.55)
    p.cubicTo(w * 0.08, h * 0.02, w * 0.30, 0, w * 0.55, h * 0.10)
    p.cubicTo(w * 0.80, h * 0.20, w * 0.94, h * 0.30, w, h * 0.42)
    p.cubicTo(w * 0.90, h * 0.62, w * 0.70, h * 0.86, w * 0.42, h * 0.96)
    p.cubicTo(w * 0.22, h * 1.02, w * 0.06, h * 0.96, 0, h * 0.55)
    p.closeSubpath()
    return p


# --------------------------------------------------------------------------
# Cutting paper: authoring outlines and giving them a hand-cut edge
# --------------------------------------------------------------------------
def outline(points):
    """Closed outline through ``points``.

    Each point is ``(x, y)`` for a smooth (Catmull-Rom) pass or ``(x, y, 1)``
    for a sharp scissor corner.
    """
    pts = [(float(p[0]), float(p[1]), bool(p[2]) if len(p) > 2 else False) for p in points]
    n = len(pts)
    path = QtGui.QPainterPath()
    path.moveTo(pts[0][0], pts[0][1])
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        if p1[2] or p2[2]:
            path.lineTo(p2[0], p2[1])
            continue
        c1 = (p1[0] + (p2[0] - p0[0]) / 6.0, p1[1] + (p2[1] - p0[1]) / 6.0)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6.0, p2[1] - (p3[1] - p1[1]) / 6.0)
        path.cubicTo(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])
    path.closeSubpath()
    return path


def ellipse(cx, cy, rx, ry):
    p = QtGui.QPainterPath()
    p.addEllipse(QtCore.QPointF(cx, cy), rx, ry)
    return p


def crescent(cx, cy, r, thickness, angle):
    """A moon-shaped snip (月牙): disc minus a shifted disc, rotated."""
    outer = ellipse(0, 0, r, r)
    inner = ellipse(0, -thickness, r * 0.98, r * 0.98)
    t = QtGui.QTransform()
    t.translate(cx, cy)
    t.rotate(angle)
    return t.map(outer.subtracted(inner))


def _hand_cut(path, seed, amp, step):
    """Resample every subpath and nudge it with a smooth random walk."""
    if amp <= 0:
        return QtGui.QPainterPath(path)
    rng = np.random.default_rng(seed)
    out = QtGui.QPainterPath()
    out.setFillRule(QtCore.Qt.WindingFill)
    for poly in path.toSubpathPolygons():
        pts = np.array([(pt.x(), pt.y()) for pt in poly], np.float64)
        if len(pts) < 3:
            continue
        seg = np.hypot(*np.diff(np.vstack([pts, pts[:1]]), axis=0).T)
        total = float(seg.sum())
        if total < 1e-6:
            continue
        count = max(8, int(total / step))
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        closed = np.vstack([pts, pts[:1]])
        s = np.linspace(0.0, total, count, endpoint=False)
        xs = np.interp(s, cum, closed[:, 0])
        ys = np.interp(s, cum, closed[:, 1])
        # smooth wobble: low-frequency walk plus a little grain
        walk = rng.normal(0.0, 1.0, (count, 2))
        kernel = np.ones(3) / 3.0
        walk = np.stack([np.convolve(np.r_[walk[-1:, k], walk[:, k], walk[:1, k]], kernel, "valid")
                         for k in (0, 1)], axis=1)
        xs = xs + walk[:, 0] * amp
        ys = ys + walk[:, 1] * amp
        sub = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in zip(xs, ys)])
        out.addPolygon(sub)
        out.closeSubpath()
    return out


class Cut:
    """One shape cut from paper: an outline minus holes, in three boil copies."""

    def __init__(self, shape, holes=(), amp=0.55, step=2.6, seed=0):
        self.variants = []
        for v in range(BOIL_VARIANTS):
            body = _hand_cut(shape, seed * 31 + v * 7 + 1, amp, step)
            for k, hole in enumerate(holes):
                body = body.subtracted(_hand_cut(hole, seed * 31 + v * 7 + 100 + k, amp * 0.5, step))
            self.variants.append(body)

    def path(self, variant):
        return self.variants[variant % BOIL_VARIANTS]


# --------------------------------------------------------------------------
# Puppets: pieces pinned together at joints
# --------------------------------------------------------------------------
@dataclass
class Piece:
    name: str
    cut: Cut
    color: str                 # palette key, or "key:darker" for a shaded copy
    parent: str | None
    pin: tuple                 # joint position in the parent's space
    z: int
    rest: float = 0.0          # resting angle (degrees, clockwise)
    lift: float = 1.0          # how far the piece stands off the glass (shadow length)
    alt: str | None = None     # alternative group (e.g. eye open / closed)
    size: float = 1.0          # piece scale about its own pin


class Puppet:
    """A cut-out character.  ``draw`` takes a pose dictionary:

    ``x, y`` ground position, ``scale``, ``flip`` (-1..1, passing through 0 reads
    as the paper being turned over), ``tilt`` of the root piece, one angle per
    joint name, ``show`` (alt group -> chosen piece), ``hide`` (piece names).
    """

    def __init__(self, name, pieces, root_height, default_alt=None):
        self.name = name
        self.default_alt = dict(default_alt or {})
        self.pieces = {p.name: p for p in pieces}
        self.order = sorted(pieces, key=lambda p: p.z)
        self.root_height = root_height
        self._children = {}
        for p in pieces:
            self._children.setdefault(p.parent, []).append(p)

    def transforms(self, pose):
        """World transform of every piece for ``pose`` (unit space, then pose x/y/scale)."""
        out = {}
        flip = float(pose.get("flip", 1.0))
        base = QtGui.QTransform()
        base.translate(float(pose.get("x", 0.0)), float(pose.get("y", 0.0)))
        base.scale(float(pose.get("scale", 1.0)) * (flip if abs(flip) > 0.04 else 0.04 * (1 if flip >= 0 else -1)),
                   float(pose.get("scale", 1.0)))
        base.translate(0, -self.root_height + float(pose.get("lift", 0.0)))
        base.rotate(float(pose.get("tilt", 0.0)))
        jitter = pose.get("_jitter", {})

        def visit(parent_name, parent_t):
            for piece in self._children.get(parent_name, ()):
                t = QtGui.QTransform()
                t.translate(*piece.pin)
                t.rotate(piece.rest + float(pose.get(piece.name, 0.0)) + jitter.get(piece.name, 0.0))
                if piece.size != 1.0:
                    t.scale(piece.size, piece.size)
                world = t * parent_t
                out[piece.name] = world
                visit(piece.name, world)

        visit(None, base)
        return out

    def draw(self, painter, mode, pose, frame=0, alpha=1.0, shadow=True):
        c = PALETTES[mode]
        variant = (int(frame) // 2) % BOIL_VARIANTS
        rng = np.random.default_rng(hash((self.name, int(frame) // 2)) & 0xFFFFFFFF)
        if pose.get("boil", True):
            pose = dict(pose)
            pose["_jitter"] = {n: float(v) for n, v in zip(self.pieces, rng.normal(0, 0.22, len(self.pieces)))}
        world = self.transforms(pose)
        shown = pose.get("show", {})
        hidden = set(pose.get("hide", ()))
        scale = abs(float(pose.get("scale", 1.0)))
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setOpacity(painter.opacity() * alpha)
        painter.setPen(QtCore.Qt.NoPen)
        shade = qcolor(c["shadow"], 70 if mode == "dark" else 90)
        union = None
        for piece in self.order:
            if piece.name in hidden:
                continue
            if piece.alt and shown.get(piece.alt, self.default_alt.get(piece.alt)) not in (piece.name, "all"):
                continue
            path = world[piece.name].map(piece.cut.path(variant))
            if shadow and piece.lift > 0:
                off = (0.9 + 1.5 * piece.lift) * max(0.45, scale)
                painter.setBrush(shade)
                painter.drawPath(path.translated(off * 0.8, off))
            painter.setBrush(_piece_color(c, piece.color))
            painter.drawPath(path)
            union = path if union is None else union.united(path)
        # stippled grain inside the silhouette, as on textured paper
        if union is not None and pose.get("grain", True):
            painter.setClipPath(union)
            painter.setOpacity(painter.opacity() * (0.5 if mode == "dark" else 0.3))
            br = union.boundingRect()
            painter.drawTiledPixmap(br.toRect().adjusted(-2, -2, 2, 2), _grain_tile(mode))
        painter.restore()
        return world


_GRAIN = {}


def _grain_tile(mode):
    if mode not in _GRAIN:
        rng = np.random.default_rng(3)
        noise = rng.random((96, 96), dtype=np.float32)
        alpha = np.where(noise < 0.11, 0.9, 0.0).astype(np.float32)
        _GRAIN[mode] = _to_pixmap(_rgb(PALETTES[mode]["paper_shade" if mode == "dark" else "umber"]), alpha)
    return _GRAIN[mode]


# --------------------------------------------------------------------------
# Ink: strokes anchored on puppet pieces, filled as brush marks
# --------------------------------------------------------------------------
@dataclass
class Stroke:
    """One brush stroke through ``anchors`` = ((piece, (x, y)), ...) given in
    each piece's own unit space; ``knots`` is the width profile in units."""
    anchors: tuple
    knots: tuple
    role: str = B.INK
    alpha: float = 1.0
    dry: float = 1.0
    rough: float = 0.12
    bristles: int | None = None
    cap: float = 0.45
    z: int = 0
    ramp: tuple | None = None          # (a0, a1): opacity at the start / end of the stroke
    when_hidden: str | None = None     # drawn only while this piece is hidden


@dataclass
class Dot:
    piece: str
    at: tuple
    r: float
    role: str = B.INK
    alpha: float = 1.0
    z: int = 0


@dataclass
class Wash:
    """A pale wash (paper left white / ochre) inside a smooth closed outline
    through ``anchors`` = ((piece, (x, y)), ...); it bends with the joints."""
    anchors: tuple
    role: str
    alpha: float = 1.0
    z: int = -10


def _closed(pts, n_per=6):
    """Smooth closed curve through ``pts`` (Catmull-Rom, wrapped)."""
    k = len(pts)
    ext = np.vstack([pts[-2:], pts, pts[:2]])
    curve = B.spline(ext, n_per * (len(ext) - 1))
    per = max(3, (n_per * (len(ext) - 1)) // (len(ext) - 1))
    return curve[2 * per:2 * per + k * per]


_WASH_ALPHA = {"light": {B.BODY: 0.55, B.OCHRE: 0.42, B.THROAT: 0.85, B.INK: 1.0},
               "dark": {B.BODY: 0.72, B.OCHRE: 0.50, B.THROAT: 0.90, B.INK: 1.0}}


def _role_color(c, mode, role):
    return {B.INK: c["ink"], B.BODY: c["paper"], B.OCHRE: c["gold"], B.THROAT: c["seed"],
            B.EYE: c["ink"] if mode == "light" else c["ink_deep"]}.get(role, c["ink"])


def _marks_path(polys):
    path = QtGui.QPainterPath()
    path.setFillRule(QtCore.Qt.WindingFill)
    for poly in polys:
        path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(float(x), float(y)) for x, y in poly]))
        path.closeSubpath()
    return path


def draw_marks(painter, mode, marks, alpha=1.0):
    """Fill brush marks (``ink_brush.Mark``).  Each mark is one path, so the
    bristles of a stroke never darken each other where they overlap."""
    c = PALETTES[mode]
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setPen(QtCore.Qt.NoPen)
    for m in marks:
        a = alpha * m.alpha
        if a <= 0.004 or not m.polys:
            continue
        color = _role_color(c, mode, m.role)
        if m.ramp is not None:
            (x0, y0), (x1, y1), a0, a1 = m.ramp
            grad = QtGui.QLinearGradient(x0, y0, x1, y1)
            grad.setColorAt(0.0, qcolor(color, 255 * a * a0))
            grad.setColorAt(1.0, qcolor(color, 255 * a * a1))
            painter.setBrush(grad)
        else:
            painter.setBrush(qcolor(color, 255 * a))
        painter.drawPath(_marks_path(m.polys))
    painter.restore()


def stroke_marks(strokes, mapper, scale, seed, skip=lambda st: False):
    """Brush marks for ``strokes``; ``mapper(piece, (x, y))`` gives screen points."""
    out = []
    for i, st in enumerate(strokes):
        if skip(st):
            continue
        pts = np.array([mapper(name, at) for name, at in st.anchors], float)
        center = B.spline(pts, max(12, 6 * len(pts))) if len(pts) > 2 else pts
        polys = B.brush(center, [(t, w * scale) for t, w in st.knots], seed + 1009 * i, dry=st.dry,
                        rough=st.rough, bristles=st.bristles, start_cap=st.cap)
        ramp = None if st.ramp is None else (tuple(pts[0]), tuple(pts[-1]), st.ramp[0], st.ramp[1])
        out.append(B.Mark(polys, st.role, st.alpha, st.z, ramp))
    return out


def chain_mark(points, widths, to_screen, scale, seed, *, alpha=1.0, z=0, role=B.INK, dry=1.0,
               rough=0.08, cap=0.2, ramp=None):
    """One brush stroke through limb joints: straight between joints (bones
    are straight), with the width given at every joint, so muscle bellies,
    knobby joints and slender cannons come from the profile."""
    pts = to_screen(np.asarray(points, float))
    seg = np.hypot(*np.diff(pts, axis=0).T)
    total = float(seg.sum())
    if total < 0.5:
        return None
    t = np.concatenate([[0.0], np.cumsum(seg)]) / total
    dense = [pts[:1]]
    for i in range(len(pts) - 1):
        n = max(2, int(seg[i] / 1.2))
        dense.append(np.linspace(pts[i], pts[i + 1], n + 1)[1:])
    knots = [(float(ti), float(w) * scale) for ti, w in zip(t, widths)]
    polys = B.brush(np.vstack(dense), knots, seed, dry=dry, rough=rough, start_cap=cap)
    r = None if ramp is None else (tuple(pts[0]), tuple(pts[-1]), ramp[0], ramp[1])
    return B.Mark(polys, role, alpha, z, r) if polys else None


def fill_mark(points, to_screen, alpha=1.0, z=0, role=B.INK):
    return B.Mark([to_screen(np.asarray(points, float))], role, alpha, z)


class InkPuppet(Puppet):
    """A puppet written in ink: same joints and poses, drawn as brush strokes."""

    def __init__(self, name, pieces, root_height, default_alt=None, strokes=(), dots=(), washes=()):
        super().__init__(name, pieces, root_height, default_alt)
        self.strokes, self.dots, self.washes = tuple(strokes), tuple(dots), tuple(washes)

    def visible(self, pose):
        shown = pose.get("show", {})
        hidden = set(pose.get("hide", ()))
        return {p.name for p in self.pieces.values()
                if p.name not in hidden and not (p.alt and shown.get(p.alt, self.default_alt.get(p.alt))
                                                 not in (p.name, "all"))}

    def marks(self, pose, frame=0):
        """Brush marks for ``pose`` in screen space (back to front)."""
        variant = (int(frame) // 2) % BOIL_VARIANTS
        if pose.get("boil", True):
            rng = np.random.default_rng(hash((self.name, int(frame) // 2)) & 0xFFFFFFFF)
            pose = dict(pose)
            pose["_jitter"] = {n: float(v) for n, v in zip(self.pieces, rng.normal(0, 0.18, len(self.pieces)))}
        world = self.transforms(pose)
        vis = self.visible(pose)
        scale = abs(float(pose.get("scale", 1.0)))
        seed = (sum(map(ord, self.name)) * 7 + variant * 131) & 0xFFFF

        def mapper(name, at):
            pt = world[name].map(QtCore.QPointF(float(at[0]), float(at[1])))
            return pt.x(), pt.y()

        def skip(st):
            if st.when_hidden is not None:
                return st.when_hidden in vis
            return any(name not in vis for name, _ in st.anchors)

        out = stroke_marks(self.strokes, mapper, scale, seed, skip)
        out += self.limb_marks(pose, world, seed)
        for k, d in enumerate(self.dots):
            if d.piece in vis:
                x, y = mapper(d.piece, d.at)
                out.append(B.Mark(B.dab(x, y, d.r * scale, d.r * scale * 0.9, 0, seed + 77 * k, rough=0.1, n=12),
                                  d.role, d.alpha, d.z))
        return out, world, vis, variant

    # ---- anatomical limbs ----------------------------------------------
    @staticmethod
    def unit_frame(pose):
        """(to_unit, to_screen) for the puppet's unit space (y down, facing
        right, ground at 0) -- the same mapping ``Puppet.transforms`` uses."""
        flip = float(pose.get("flip", 1.0))
        flip = flip if abs(flip) > 0.04 else 0.04 * (1 if flip >= 0 else -1)
        s = float(pose.get("scale", 1.0))
        sx, sy, x0, y0 = s * flip, s, float(pose.get("x", 0.0)), float(pose.get("y", 0.0))

        def to_unit(pt):
            return np.array([(pt.x() - x0) / sx, (pt.y() - y0) / sy])

        def to_screen(pts):
            pts = np.atleast_2d(np.asarray(pts, float))
            return np.column_stack([x0 + pts[:, 0] * sx, y0 + pts[:, 1] * sy])

        return to_unit, to_screen

    def limb_marks(self, pose, world, seed):
        return []

    def draw(self, painter, mode, pose, frame=0, alpha=1.0, shadow=True, backing=None):
        """``backing``, if given, is an opaque QColor painted first under the
        body/ochre washes -- useful when compositing onto something other than
        this theme's own sky/hill colours (e.g. a badge), since the washes are
        calibrated as translucent layers over THIS theme's own background."""
        marks, world, vis, variant = self.marks(pose, frame)
        behind = [m for m in marks if m.z < -10]
        marks = [m for m in marks if m.z >= -10]
        draw_marks(painter, mode, sorted(behind, key=lambda m: m.z), alpha)
        wash_alpha = _WASH_ALPHA[mode]
        c = PALETTES[mode]
        painter.save()
        if backing is not None:
            for wash in self.washes:
                if wash.z >= 30 or any(name not in vis for name, _ in wash.anchors):
                    continue
                mapped = [world[n].map(QtCore.QPointF(float(a[0]), float(a[1]))) for n, a in wash.anchors]
                pts = np.array([(q.x(), q.y()) for q in mapped], float)
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(backing)
                painter.drawPath(_marks_path([_closed(pts)]))
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setOpacity(painter.opacity() * alpha)
        painter.setPen(QtCore.Qt.NoPen)
        for wash in sorted(self.washes, key=lambda w: w.z):
            if wash.z >= 30 or any(name not in vis for name, _ in wash.anchors):
                continue
            mapped = [world[n].map(QtCore.QPointF(float(a[0]), float(a[1]))) for n, a in wash.anchors]
            pts = np.array([(q.x(), q.y()) for q in mapped], float)
            painter.setBrush(qcolor(_role_color(c, mode, wash.role), 255 * wash.alpha * wash_alpha[wash.role]))
            painter.drawPath(_marks_path([_closed(pts)]))
        painter.restore()
        draw_marks(painter, mode, sorted(marks, key=lambda m: m.z), alpha)
        for wash in self.washes:
            if wash.z >= 30 and all(name in vis for name, _ in wash.anchors):
                mapped = [world[n].map(QtCore.QPointF(float(a[0]), float(a[1]))) for n, a in wash.anchors]
                pts = np.array([(q.x(), q.y()) for q in mapped], float)
                draw_marks(painter, mode, [B.Mark([_closed(pts)], wash.role, wash.alpha * wash_alpha[wash.role])],
                           alpha)
        return world


def _S(anchors, knots, **kw):
    return Stroke(tuple(anchors), tuple(knots), **kw)


def ribbon_path(length, wave, thickness, phase):
    """A flowing gold ribbon (飘带): a long thin sine strip, pointed at both ends."""
    top, bot = [], []
    n = 28
    for i in range(n + 1):
        u = i / n
        x = -length * u
        y = math.sin(phase + u * 5.2) * wave * (0.35 + 0.65 * math.sin(math.pi * u))
        tap = thickness * math.sin(math.pi * u) ** 0.7
        top.append((x, y - tap / 2))
        bot.append((x, y + tap / 2))
    return outline(top + bot[::-1])


def draw_ribbon(painter, mode, x, y, length, angle, phase, alpha=1.0, wave=None, thickness=None):
    c = PALETTES[mode]
    wave = wave if wave is not None else length * 0.07
    thickness = thickness if thickness is not None else length * 0.075
    path = ribbon_path(length, wave, thickness, phase)
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.translate(x, y)
    painter.rotate(angle)
    painter.setPen(QtCore.Qt.NoPen)
    grad = QtGui.QLinearGradient(-length, 0, 0, 0)
    grad.setColorAt(0.0, qcolor(c["gold"], 0))
    grad.setColorAt(0.45, qcolor(c["gold_soft"], 150 * alpha))
    grad.setColorAt(0.8, qcolor(c["gold"], 220 * alpha))
    grad.setColorAt(1.0, qcolor(c["gold"], 0))
    painter.setBrush(grad)
    painter.drawPath(path)
    painter.setClipPath(path)
    painter.setOpacity(painter.opacity() * 0.6 * alpha)
    painter.drawTiledPixmap(path.boundingRect().toRect().adjusted(-2, -2, 2, 2), _grain_tile(mode))
    painter.restore()


def draw_light_shaft(painter, mode, x, top, bottom, width, alpha=1.0):
    """A soft beam of light falling from above, as in the reference."""
    c = PALETTES[mode]
    painter.save()
    painter.setPen(QtCore.Qt.NoPen)
    beam = QtGui.QPainterPath()
    beam.moveTo(x - width * 0.12, top)
    beam.lineTo(x + width * 0.12, top)
    beam.lineTo(x + width * 0.5, bottom)
    beam.lineTo(x - width * 0.5, bottom)
    beam.closeSubpath()
    grad = QtGui.QLinearGradient(0, top, 0, bottom)
    grad.setColorAt(0.0, qcolor(c["paper"], 26 * alpha))
    grad.setColorAt(1.0, qcolor(c["paper"], 0))
    painter.setBrush(grad)
    painter.drawPath(beam)
    painter.restore()


def _piece_color(c, key):
    if ":" in key:
        name, how = key.split(":", 1)
        col = qcolor(c[name])
        return col.darker(int(how)) if how.isdigit() else col
    return qcolor(c[key])


def blend_pose(a, b, k):
    """Interpolate two poses (numbers only; discrete keys come from ``b``)."""
    k = max(0.0, min(1.0, k))
    out = dict(b)
    for key, vb in b.items():
        va = a.get(key, 0.0 if key not in ("scale", "flip") else vb)
        if isinstance(vb, (int, float)) and isinstance(va, (int, float)) and not isinstance(vb, bool):
            out[key] = va + (vb - va) * k
    for key, va in a.items():
        if key not in b and isinstance(va, (int, float)) and not isinstance(va, bool):
            out[key] = va * (1 - k)
    if k < 0.5:
        out["show"] = a.get("show", b.get("show", {}))
    return out


# --------------------------------------------------------------------------
# The goat (山羊).  The pieces below are the rig and the wash silhouette;
# what is drawn is the ink of _goat_ink().
# --------------------------------------------------------------------------
def _wool_torso():
    """One graceful body: a long back line, a soft chest, fleece suggested by a
    few gentle scallops along the belly rather than teeth."""
    pts = [(-60, -12), (-40, -24), (-10, -28), (24, -26), (48, -18), (60, -6), (58, 10),
           (46, 20), (36, 24), (24, 19), (12, 25), (0, 19), (-12, 25), (-26, 19), (-40, 24),
           (-54, 16), (-64, 4)]
    shape = outline(pts)
    holes = [crescent(-14, 0, 11, 3.2, 205), crescent(18, 6, 8, 2.4, 220)]
    return Cut(shape, holes, amp=0.22, step=2.4, seed=1)


def _goat_head():
    # a slender arched neck rising to a long, fine muzzle (pin at the neck base)
    neck = outline([(-9, 10), (-7, -6), (0, -24), (10, -40), (20, -46), (27, -40), (16, -16),
                    (10, 8)])
    head = outline([(10, -46), (20, -52), (32, -51), (44, -44), (54, -36), (56, -32), (52, -29),
                    (42, -29), (32, -28), (22, -29), (12, -36)])
    beard = outline([(36, -30), (42, -29), (40, -20), (38, -13, 1), (34, -21)])
    shape = neck.united(head).united(beard)
    holes = [ellipse(36, -43, 1.8, 1.6)]
    return Cut(shape, holes, amp=0.2, step=2.0, seed=2)


def _goat_ear():
    return Cut(outline([(0, -2), (-5, -4), (-16, 0), (-21, 5, 1), (-12, 6), (-2, 3)]), amp=0.18, seed=3)


def _goat_inner_ear():
    return Cut(outline([(-4, -1), (-13, 2), (-16, 4, 1), (-7, 4)]), amp=0.15, seed=4)


def _goat_horn():
    """A long horn sweeping back in one arc, like an ibex."""
    return Cut(outline([(0, 2), (-4, -8), (-12, -20), (-24, -30), (-38, -34), (-48, -32, 1), (-36, -28),
                        (-22, -22), (-12, -12), (-6, -2), (-3, 4)]), amp=0.2, seed=5)


def _goat_tail():
    return Cut(outline([(0, 3), (-5, -2), (-9, -10, 1), (-3, -7), (2, -2)]), amp=0.2, seed=6)


def _basket():
    body = outline([(-17, -16, 1), (17, -16, 1), (13, 6, 1), (-13, 6, 1)])
    rim = outline([(-19, -19, 1), (19, -19, 1), (19, -14, 1), (-19, -14, 1)])
    holes = []
    for row, y in enumerate((-10, -3, 3)):
        for k in range(-3, 4):
            x = k * 4.6 + (2.3 if row % 2 else 0)
            if abs(x) < 15 - row * 1.6:
                holes.append(outline([(x - 1.4, y - 1.6, 1), (x + 1.4, y - 1.6, 1),
                                      (x + 1.4, y + 1.6, 1), (x - 1.4, y + 1.6, 1)]))
    return Cut(body.united(rim), holes, amp=0.3, seed=7)


def _strap():
    return Cut(outline([(-2, -4, 1), (2, -4, 1), (2, 22, 1), (-2, 22, 1)]), amp=0.2, seed=8)


GOAT_STAND = 69.0      # torso centre above the ground; withers about 97 (see anatomy for the legs)


def _goat_ink():
    """The goat's body in a few strokes on its real landmarks (legs are solved
    separately in GoatInk): tail set, point of hip, loin, withers, crest of the
    neck, poll, nose in one line; the scapula and the pelvis as faint slopes."""
    strokes = [
        # topline: tail set -> point of hip (croup) -> loin -> back -> withers ->
        # crest of the neck -> poll -> forehead -> nose, in one breath:
        # pressed at the croup and the withers, lifted over the loin and the neck
        _S([("torso", (-57, -13)), ("torso", (-46, -23)), ("torso", (-32, -27)), ("torso", (-12, -25)),
            ("torso", (10, -26)), ("torso", (24, -28)), ("head", (-14, -13)), ("head", (-4, -25)),
            ("head", (8, -38)), ("head", (20, -47)), ("head", (34, -51)), ("head", (47, -42)), ("head", (55, -34))],
           [(0.0, 3.6), (0.1, 6.4), (0.22, 3.2), (0.36, 3.0), (0.46, 5.8), (0.56, 3.0), (0.7, 2.2),
            (0.82, 3.6), (0.94, 2.8), (1.0, 1.2)], z=20, rough=0.18, ramp=(0.72, 1.0)),
        # throat and jaw
        _S([("head", (11, 9)), ("head", (15, -10)), ("head", (23, -27)), ("head", (36, -29)), ("head", (52, -30))],
           [(0.0, 3.6), (0.4, 1.6), (0.7, 2.2), (1.0, 0.8)], alpha=0.8, z=21, dry=0.75, rough=0.18),
        # underline: point of the shoulder, brisket, behind the elbow, belly, flank fold
        _S([("torso", (59, -6)), ("torso", (56, 9)), ("torso", (46, 18)), ("torso", (24, 23)), ("torso", (-6, 23)),
            ("torso", (-24, 20))], [(0.0, 3.0), (0.25, 1.6), (0.6, 1.8), (1.0, 0.8)], alpha=0.7, z=6,
           dry=0.55, rough=0.22, bristles=2),
        # spine of the scapula (withers down to the point of the shoulder) and the
        # slope of the pelvis (point of hip down to the hip joint): faint, as on a lean goat
        _S([("torso", (30, -24)), ("torso", (42, -12)), ("torso", (52, -1))], [(0.0, 2.4), (1.0, 0.6)],
           alpha=0.32, z=7, dry=0.5, rough=0.2, bristles=2),
        _S([("torso", (-32, -24)), ("torso", (-38, -13)), ("torso", (-44, -3))], [(0.0, 2.2), (1.0, 0.6)],
           alpha=0.28, z=7, dry=0.5, rough=0.2, bristles=2),
        # Fleece ticks that are also the goat's structure, not decoration:
        # three short strokes, each laid on a landmark a shorthand goat
        # painting would mark the same way (a rib, the stifle fold, the point
        # of the shoulder), so the ink doubles as bone-and-muscle shorthand.
        # 1-2) two ribs of the barrel, each following a rib's real curve: it
        #    springs from the spine, bows out over the widest part of the
        #    ribcage, and turns back in towards the sternum -- not a floating
        #    tick, but one bone traced in ink
        _S([("torso", (10, -22)), ("torso", (15, -9)), ("torso", (9, 4)), ("torso", (-1, 10))],
           [(0.0, 0.4), (0.4, 2.2), (0.75, 1.6), (1.0, 0.4)], alpha=0.38, z=7, dry=0.3, rough=0.14,
           bristles=3, cap=0.1),
        _S([("torso", (-8, -23)), ("torso", (-3, -9)), ("torso", (-9, 4)), ("torso", (-18, 10))],
           [(0.0, 0.4), (0.4, 2.1), (0.75, 1.5), (1.0, 0.4)], alpha=0.34, z=7, dry=0.3, rough=0.14,
           bristles=3, cap=0.1),
        # 3) the stifle fold: the crease in front of the hind leg where the
        #    flank meets the thigh, running from the point of hip down towards
        #    the stifle (also marks where the femur sits inside the body)
        _S([("torso", (-32, -16)), ("torso", (-27, -2)), ("torso", (-30, 13))],
           [(0.0, 2.2), (0.4, 1.8), (1.0, 0.4)], alpha=0.4, z=7, dry=0.35, rough=0.16, bristles=3, cap=0.1),
        # 4) the point of the shoulder: a short crease over the joint where
        #    the foreleg meets the chest, following the true line of the joint
        _S([("torso", (37, -14)), ("torso", (42, -2)), ("torso", (38, 10))],
           [(0.0, 2.2), (0.4, 1.6), (1.0, 0.4)], alpha=0.36, z=7, dry=0.35, rough=0.16, bristles=3, cap=0.1),
        # beard at the chin, ear below the horn base, short upturned tail
        _S([("head", (37, -30)), ("head", (39, -22)), ("head", (37, -12))], [(0.0, 3.4), (1.0, 0.4)],
           z=22, dry=0.3, rough=0.2, bristles=3),
        _S([("ear", (0, -1)), ("ear", (-10, -1)), ("ear", (-20, 4))], [(0.0, 4.2), (0.4, 3.4), (1.0, 0.8)],
           z=32, rough=0.12),
        _S([("tail", (0, 2)), ("tail", (-5, -4)), ("tail", (-9, -11))], [(0.0, 4.6), (1.0, 0.4)],
           z=19, dry=0.4, rough=0.2, bristles=3),
        # horns: rising from the poll behind the eyes and sweeping back
        _S([("horn_far", (0, 1)), ("horn_far", (-9, -13)), ("horn_far", (-23, -25)), ("horn_far", (-37, -31)),
            ("horn_far", (-48, -32))], [(0.0, 5.2), (0.25, 4.0), (1.0, 0.5)], role=B.OCHRE, alpha=0.5,
           z=29, dry=0.75, rough=0.12, ramp=(1.0, 0.55)),
        _S([("horn", (0, 1)), ("horn", (-9, -13)), ("horn", (-23, -25)), ("horn", (-37, -31)), ("horn", (-48, -32))],
           [(0.0, 6.4), (0.25, 4.8), (1.0, 0.5)], role=B.OCHRE, z=31, dry=0.75, rough=0.12, ramp=(1.0, 0.6)),
        # pack: strap and a woven basket
        _S([("strap", (0, -4)), ("strap", (0, 22))], [(0.0, 2.6), (1.0, 2.0)], alpha=0.8, z=24, rough=0.1),
    ]
    strokes += basket_strokes("basket", 25)
    dots = [Dot("head", (36, -43), 1.8, B.EYE, z=33)]
    body = [("torso", p) for p in ((-57, -13), (-32, -27), (-10, -26), (24, -28), (46, -18), (59, -4), (56, 10),
                                   (44, 20), (20, 23), (-10, 23), (-30, 19), (-50, 10), (-61, -3))]
    neck = [("head", p) for p in ((-14, -13), (-4, -25), (8, -38), (20, -47), (34, -51), (47, -42), (55, -34),
                                  (50, -30), (36, -29), (23, -27), (15, -10), (11, 10), (-8, 12))]
    washes = [Wash(tuple(body), B.BODY), Wash(tuple(neck), B.BODY),
              Wash(tuple(("basket", p) for p in ((-18, -17), (18, -17), (13, 6), (-13, 6))), B.OCHRE, 0.8, -9)]
    return strokes, dots, washes


class GoatInk(InkPuppet):
    """Goat legs solved from anatomy each frame (see ``anatomy``)."""

    def limb_marks(self, pose, world, seed):
        to_unit, to_screen = self.unit_frame(pose)
        torso = world["torso"]

        def unit(pt):
            return to_unit(torso.map(QtCore.QPointF(*pt)))

        scale = abs(float(pose.get("scale", 1.0)))
        shoulder, hip, pin = unit(N.GOAT_SHOULDER), unit(N.GOAT_HIP), unit(N.GOAT_PIN)
        flank = unit((-24.0, 19.0))
        out = []
        delta = float(pose.get("hind_delta", N.HIND_DELTA))
        for k, (leg, side) in enumerate((("ff", "far"), ("hf", "far"), ("fn", "near"), ("hn", "near"))):
            far = side == "far"
            z, alpha = (-20, 0.5) if far else (30, 1.0)
            off = np.array([3.5, -1.0]) if far else np.zeros(2)      # the far limbs sit a little behind
            sd = seed + 7919 * (k + 1)
            contact = np.array([float(pose.get(leg + "_x", 0.0)), float(pose.get(leg + "_y", 0.0))])
            pas = float(pose.get(leg + "_pas", N.PASTERN_STANCE))
            if leg[0] == "f":
                j = N.goat_fore(shoulder + off, contact + np.array([shoulder[0] + off[0], 0.0]),
                                float(pose.get(leg + "_hum", 116.0)), pas)
                e, c, f, cor = j["elbow"], j["carpus"], j["fetlock"], j["coronet"]
                # arm (triceps over the humerus), faint: point of shoulder -> elbow
                out.append(chain_mark([j["shoulder"], e], [4.6, 3.0], to_screen, scale, sd + 1,
                                      alpha=0.35 * alpha, z=z - 1, rough=0.15))
                # forearm (muscular, tapering) -> knobby carpus -> slender cannon -> fetlock -> pastern
                out.append(chain_mark([e, e + 0.3 * (c - e), e + 0.82 * (c - e), c, (c + f) / 2, f, cor],
                                      [4.8, 4.4, 3.0, 3.8, 2.4, 3.3, 2.6], to_screen, scale, sd + 2,
                                      alpha=alpha, z=z, rough=0.1, cap=0.05, ramp=(0.45, 1.0)))
            else:
                j = N.goat_hind(hip + off, contact + np.array([hip[0] + off[0], 0.0]), pas, delta)
                st, h, f, cor, pt = j["stifle"], j["hock"], j["fetlock"], j["coronet"], j["point"]
                # front of the thigh into the stifle
                if not far:
                    out.append(chain_mark([flank, st], [2.2, 3.0], to_screen, scale, sd + 1, alpha=0.55, z=z - 1,
                                          rough=0.15))
                # gaskin (tibia) -> hock -> cannon -> fetlock -> pastern
                out.append(chain_mark([st, st + 0.35 * (h - st), st + 0.82 * (h - st), h, (h + f) / 2, f, cor],
                                      [5.0, 4.4, 2.9, 3.7, 2.4, 3.3, 2.6], to_screen, scale, sd + 2,
                                      alpha=alpha, z=z, rough=0.1, cap=0.05, ramp=(0.45, 1.0)))
                # back of the thigh from the pin bone down the hamstrings into the
                # Achilles tendon at the point of the hock
                mid = pin + np.array([-2.0, 0.0]) + 0.55 * (pt - pin) + np.array([-3.0, 0.0])
                out.append(chain_mark([pin, mid, (mid + pt) / 2 + np.array([1.0, 0.0]), pt],
                                      [2.8, 2.6, 1.6, 2.2], to_screen, scale, sd + 3, alpha=0.75 * alpha,
                                      z=z - 1, rough=0.14))
            # hoof (cloven, seen from the side as one wedge) and a dewclaw behind the fetlock
            out.append(fill_mark(j["hoof"], to_screen, alpha=alpha, z=z + 1))
            cannon = f - (j["carpus"] if leg[0] == "f" else j["hock"])
            cu = cannon / max(1e-9, float(np.hypot(*cannon)))
            back = np.array([-cu[1], cu[0]])
            back = back if back[0] < 0 else -back
            dc = to_screen(f + back * 2.2 + cu * 1.2)[0]
            out.append(B.Mark(B.dab(dc[0], dc[1], 1.1 * scale, 0.8 * scale, 0, sd + 4, n=10), B.INK, alpha, z + 1))
        return [m for m in out if m is not None]


def basket_strokes(piece, z):
    """A woven basket in a few strokes (rim, sides, two rows of weave)."""
    return [
        _S([(piece, (-19, -17)), (piece, (0, -18)), (piece, (19, -17))], [(0.0, 3.2), (1.0, 2.6)], z=z + 1),
        _S([(piece, (-17, -15)), (piece, (-13, 6))], [(0.0, 2.6), (1.0, 2.0)], z=z + 1),
        _S([(piece, (17, -15)), (piece, (13, 6))], [(0.0, 2.6), (1.0, 2.0)], z=z + 1),
        _S([(piece, (-13, 6)), (piece, (13, 6))], [(0.0, 2.6), (1.0, 2.2)], z=z + 1, dry=0.6, bristles=3),
        _S([(piece, (-15, -9)), (piece, (15, -9))], [(0.0, 1.5), (1.0, 1.2)], alpha=0.55, z=z, dry=0.5,
           bristles=2),
        _S([(piece, (-14, -2)), (piece, (14, -2))], [(0.0, 1.5), (1.0, 1.2)], alpha=0.55, z=z, dry=0.5,
           bristles=2),
    ]


def make_goat():
    # legs are not pieces any more: GoatInk solves them from anatomy each frame
    pieces = [Piece("torso", _wool_torso(), "paper", None, (0, 0), 20, lift=0.8)]
    pieces += [
        Piece("tail", _goat_tail(), "paper", "torso", (-58, -12), 18, rest=-10, lift=0.6),
        Piece("strap", _strap(), "umber", "torso", (-6, -26), 24, lift=0.4, alt="pack"),
        Piece("basket", _basket(), "gold_soft", "torso", (-8, -27), 25, lift=1.2, alt="pack"),
        Piece("head", _goat_head(), "paper", "torso", (46, -14), 30, lift=0.8),
        Piece("horn_far", _goat_horn(), "gold:125", "head", (18, -50), 29, rest=-6, lift=0.3),
        Piece("horn", _goat_horn(), "gold", "head", (22, -50), 31, rest=-14, lift=0.4),
        Piece("ear", _goat_ear(), "paper", "head", (18, -42), 32, rest=4, lift=0.4),
        Piece("inner_ear", _goat_inner_ear(), "gold_soft", "ear", (0, 0), 33, lift=0.1),
    ]
    strokes, dots, washes = _goat_ink()
    return GoatInk("goat", pieces, GOAT_STAND, {"pack": None}, strokes, dots, washes)


# --------------------------------------------------------------------------
# The yellow-throated marten (黄喉貂).  Pieces = rig and wash; ink in _marten_ink().
# --------------------------------------------------------------------------
def _marten_chest():
    return Cut(outline([(-16, -4), (0, -7), (11, -7), (18, -3), (16, 3), (6, 5), (-10, 5), (-17, 1)]),
               amp=0.18, step=2.0, seed=21)


def _marten_hip():
    return Cut(outline([(4, -5), (-10, -7), (-24, -7), (-32, -4), (-33, 1), (-25, 5), (-10, 4), (4, 4)]),
               amp=0.18, step=2.0, seed=22)


def _marten_head():
    return Cut(outline([(-6, -2), (0, -9), (9, -10), (16, -6), (22, -2, 1), (16, 2), (8, 5), (-2, 5)]),
               amp=0.3, step=1.8, seed=23)


def _marten_cap():
    return Cut(outline([(-6, -2), (0, -9), (9, -10), (16, -6), (21, -2.5, 1), (12, -4), (4, -2), (-3, 1)]),
               amp=0.25, step=1.8, seed=24)


def _marten_bib():
    return Cut(outline([(9, -6), (16, -4), (19, 0), (16, 6), (10, 7), (8, 1)]), amp=0.25, step=1.8, seed=25)


def _marten_ear():
    return Cut(outline([(-4, 1), (-4, -4), (0, -7), (4, -4), (3, 1)]), amp=0.2, step=1.6, seed=26)


def _marten_tail():
    pts = [(2, -3), (-10, -5), (-24, -7), (-38, -7), (-50, -4), (-56, 0, 1), (-48, 4), (-36, 6),
           (-22, 6), (-10, 4), (2, 3)]
    return Cut(outline(pts), amp=0.18, step=2.0, seed=27)


def _marten_eye_open():
    return Cut(ellipse(12, -4.5, 1.5, 1.5), amp=0.0, seed=28)


def _marten_eye_closed():
    return Cut(outline([(9.5, -4.6, 1), (14.5, -4.6, 1), (14, -3.4, 1), (12, -2.7, 1), (10, -3.4, 1)]),
               amp=0.0, seed=29)


MARTEN_STAND = 16.5


def _marten_ink():
    """The marten: a quick back line, dark cap, dark legs and a bushy tail
    that runs out dry; body in a pale ochre wash, yellow at the throat."""
    strokes = [
        _S([("hip", (-32, -2)), ("hip", (-24, -6.5)), ("hip", (-8, -7.2)), ("chest", (2, -7)),
            ("chest", (12, -6.5)), ("head", (1, -8)), ("head", (10, -9.6)), ("head", (17, -5.5)),
            ("head", (22, -2))], [(0.0, 1.6), (0.2, 3.4), (0.6, 3.0), (0.85, 2.4), (1.0, 1.2)],
           alpha=0.9, z=24, rough=0.14),
        _S([("head", (17, 3)), ("chest", (14, 4)), ("chest", (0, 5)), ("hip", (-10, 4)), ("hip", (-28, 4))],
           [(0.0, 1.8), (1.0, 1.0)], alpha=0.6, z=23, dry=0.55, rough=0.2, bristles=2),
        _S([("head", (-4, -3)), ("head", (4, -8.5)), ("head", (12, -8)), ("head", (19, -4))],
           [(0.0, 3.4), (0.5, 4.2), (1.0, 1.6)], alpha=0.85, z=27, rough=0.14),
        _S([("tail", (2, 0)), ("tail", (-10, -3)), ("tail", (-24, -4.5)), ("tail", (-36, -3)), ("tail", (-42, -1))],
           [(0.0, 4.2), (0.15, 4.8), (0.7, 4.2), (1.0, 1.0)], alpha=0.92, z=14, dry=0.86, rough=0.14,
           bristles=4, cap=0.2, ramp=(0.6, 1.0)),
        _S([("eye_closed", (9.5, -4.4)), ("eye_closed", (12, -3.1)), ("eye_closed", (14.5, -4.4))],
           [(0.0, 1.2), (1.0, 0.8)], z=29),
    ]
    dots = [Dot("eye_open", (12, -4.5), 1.35, B.EYE, z=29), Dot("head", (22, -2.2), 1.0, B.INK, z=29)]
    top = [("hip", (-32, -2)), ("hip", (-24, -6.5)), ("hip", (-8, -7.2)), ("chest", (2, -7)), ("chest", (12, -6.5)),
           ("head", (1, -8)), ("head", (10, -9.6)), ("head", (17, -5.5)), ("head", (22, -2))]
    under = [("head", (17, 3)), ("chest", (14, 4.5)), ("chest", (0, 5.5)), ("hip", (-10, 4.5)), ("hip", (-28, 4))]
    ear = tuple(("ear", p) for p in ((-2.8, 0.8), (-2.4, -3.0), (0.2, -4.8), (2.6, -3.0), (2.8, 0.8)))
    washes = [Wash(ear, B.INK, 0.9, 30),          # ear: broad, short, round-tipped, black at the back
              Wash(tuple(top + under), B.OCHRE),
              Wash((("chest", (9, -5)), ("chest", (17, -3)), ("chest", (18, 3)), ("chest", (11, 5)),
                    ("chest", (8, 0))), B.THROAT, 1.0, -8)]
    return strokes, dots, washes


class MartenInk(InkPuppet):
    """Marten legs solved from anatomy each frame (see ``anatomy``)."""

    def limb_marks(self, pose, world, seed):
        to_unit, to_screen = self.unit_frame(pose)
        shoulder = to_unit(world["chest"].map(QtCore.QPointF(*N.MARTEN_SHOULDER)))
        hip = to_unit(world["hip"].map(QtCore.QPointF(*N.MARTEN_HIP)))
        scale = abs(float(pose.get("scale", 1.0)))
        out = []
        for k, (leg, far) in enumerate((("ff", True), ("hf", True), ("fn", False), ("hn", False))):
            z, alpha = (-20, 0.55) if far else (22, 0.95)
            off = np.array([2.0, -0.6]) if far else np.zeros(2)
            sd = seed + 6007 * (k + 1)
            ft = float(pose.get(leg + "_ft", 12.0 if leg[0] == "f" else 24.0))
            if leg[0] == "f":
                root = shoulder + off
                ball = np.array([root[0] + float(pose.get(leg + "_x", N.MARTEN_FORE_X)), float(pose.get(leg + "_y", 0.0))])
                j = N.marten_fore(root, ball, ft)
                e, w = j["elbow"], j["wrist"]
                out.append(chain_mark([j["shoulder"], e], [5.0, 3.6], to_screen, scale, sd + 1,
                                      alpha=0.4 * alpha, z=z - 1, rough=0.15))          # upper arm under the fur
                out.append(chain_mark([e, (e + w) / 2, w, j["ball"], j["toe"]], [3.4, 2.9, 2.4, 3.0, 1.3],
                                      to_screen, scale, sd + 2, alpha=alpha, z=z, rough=0.1, cap=0.05,
                                      ramp=(0.6, 1.0)))
            else:
                root = hip + off
                ball = np.array([root[0] + float(pose.get(leg + "_x", N.MARTEN_HIND_X)), float(pose.get(leg + "_y", 0.0))])
                j = N.marten_hind(root, ball, ft)
                kn, hl = j["knee"], j["heel"]
                out.append(chain_mark([j["hip"] + np.array([-1.5, -1.0]), kn], [6.0, 4.0], to_screen, scale, sd + 1,
                                      alpha=0.4 * alpha, z=z - 1, rough=0.15))          # thigh under the fur
                out.append(chain_mark([kn, (kn + hl) / 2, hl, j["ball"], j["toe"]], [3.8, 3.0, 2.3, 2.7, 1.2],
                                      to_screen, scale, sd + 2, alpha=alpha, z=z, rough=0.1, cap=0.05,
                                      ramp=(0.6, 1.0)))
        return [m for m in out if m is not None]


def make_marten():
    pieces = [
        Piece("chest", _marten_chest(), "gold", None, (0, 0), 20, lift=1.1),
        Piece("hip", _marten_hip(), "gold", "chest", (-12, 0), 18, lift=1.0),
        Piece("tail", _marten_tail(), "umber", "hip", (-30, -1), 14, rest=-6, lift=0.9),
        # legs are not pieces any more: MartenInk solves them from anatomy each frame
        Piece("bib", _marten_bib(), "seed", "chest", (0, 0), 21, lift=0.3),
        Piece("head", _marten_head(), "gold", "chest", (15, -3), 26, lift=1.0, size=0.86),
        Piece("cap", _marten_cap(), "umber", "head", (0, 0), 27, lift=0.2),
        Piece("ear", _marten_ear(), "umber", "head", (1, -8), 24, rest=-12, lift=0.4, size=1.15),
        Piece("eye_open", _marten_eye_open(), "shadow", "head", (0, 0), 28, lift=0.0, alt="eye"),
        Piece("eye_closed", _marten_eye_closed(), "gold_soft", "head", (0, 0), 28, lift=0.0, alt="eye"),
    ]
    strokes, dots, washes = _marten_ink()
    return MartenInk("marten", pieces, MARTEN_STAND, {"eye": "eye_open"}, strokes, dots, washes)


# --------------------------------------------------------------------------
# Props and scenery
# --------------------------------------------------------------------------
_SEED_CUT = None


def draw_seed(painter, mode, x, y, size=1.0, angle=0.0, alpha=1.0):
    """A gold seed (one batch of logged frames)."""
    global _SEED_CUT
    if _SEED_CUT is None:
        _SEED_CUT = outline([(-3, 0), (0, -2.2), (3.4, 0, 1), (0, 2.2)])
    c = PALETTES[mode]
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setOpacity(painter.opacity() * alpha)
    painter.translate(x, y)
    painter.rotate(angle)
    painter.scale(size, size)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(qcolor(c["shadow"], 110))
    painter.drawPath(_SEED_CUT.translated(0.7, 0.9))
    painter.setBrush(qcolor(c["seed"]))
    painter.drawPath(_SEED_CUT)
    painter.restore()


def star_path(r, points=4, inner=0.28):
    pts = []
    for i in range(points * 2):
        a = math.pi * i / points - math.pi / 2
        rr = r if i % 2 == 0 else r * inner
        pts.append((math.cos(a) * rr, math.sin(a) * rr, 1))
    return outline(pts)


def draw_star(painter, mode, x, y, r, alpha=1.0, angle=0.0):
    c = PALETTES[mode]
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.translate(x, y)
    painter.rotate(angle)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(qcolor(c["gold"], 255 * alpha))
    painter.drawPath(star_path(r))
    painter.restore()


def draw_moon(painter, mode, x, y, r, frame=0):
    """A paper moon with a crescent snipped from it."""
    c = PALETTES[mode]
    cut = _moon_cut(r)
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.translate(x, y)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(qcolor(c["shadow"], 90))
    painter.drawPath(cut.path(frame // 2).translated(1.2, 1.6))
    painter.setBrush(qcolor(c["paper"], 235) if mode == "dark" else qcolor(c["gold_soft"], 210))
    painter.drawPath(cut.path(frame // 2))
    painter.restore()


_MOONS = {}


def _moon_cut(r):
    key = int(round(r))
    if key not in _MOONS:
        disc = ellipse(0, 0, key, key)
        bite = ellipse(key * 0.42, -key * 0.28, key * 0.86, key * 0.86)
        _MOONS[key] = Cut(disc.subtracted(bite), amp=0.4, step=2.2, seed=40 + key)
    return _MOONS[key]


HILL_BASE = (0.38, 0.56, 0.78)
HILL_AMP = (0.20, 0.17, 0.12)
HILL_PHASE = (0.4, 2.3, 4.1)


def hill_crest(period, height, layer, x):
    """Crest height (y, within the layer) at ``x``; ignores the snipped grass tufts."""
    phase = HILL_PHASE[layer]
    return height * HILL_BASE[layer] - height * HILL_AMP[layer] * (
        0.66 * math.sin(2 * math.pi * x / period + phase)
        + 0.34 * math.sin(4 * math.pi * x / period + phase * 1.7))


def hill_cut(period, height, layer, seed=3):
    """One tileable layer of paper hills with a scissor-cut crest of grass tufts."""
    pts = [(-6, height * 2 + 4, 1)]
    count = int(period / 9)
    for i in range(-1, count + 2):
        x = period * i / count
        y = hill_crest(period, height, layer, x)
        # the end points are corners: a smooth tangent towards the far-away
        # bottom corner would overshoot into a spike at every tile seam
        pts.append((x, y, 1) if i in (-1, count + 1) else (x, y))
    pts.append((period + 6, height * 2 + 4, 1))
    return Cut(outline(pts), amp=0.3, step=3.0, seed=seed * 7 + layer)


_GLOW = {}


def hill_glow(period, height, layer, mode):
    """Stippled light along a hill crest, thinning with depth (as in the reference)."""
    key = (int(period), int(height), layer, mode)
    if key not in _GLOW:
        rng = np.random.default_rng(31 + layer)
        xs = np.arange(int(period), dtype=np.float32)
        crest = np.array([hill_crest(period, height, layer, float(x)) for x in xs], np.float32)
        yy = np.arange(int(height), dtype=np.float32)[:, None]
        depth = yy - crest[None, :]
        glow = np.clip(1.0 - depth / (height * 0.34), 0.0, 1.0) ** 2.6 * 0.26
        dots = (rng.random((int(height), int(period)), dtype=np.float32) < glow) & (depth >= 0)
        _GLOW[key] = _to_pixmap(_rgb(PALETTES[mode]["grain"]), dots.astype(np.float32) * (0.42 if mode == "dark" else 0.5))
    return _GLOW[key]


def _feather_path():
    p = QtGui.QPainterPath()
    p.moveTo(-112, 0)
    p.cubicTo(-80, -26, -20, -36, 30, -30)
    p.lineTo(26, -24)
    p.cubicTo(60, -26, 92, -16, 112, 0)
    p.cubicTo(96, 18, 62, 30, 34, 30)
    p.lineTo(38, 24)
    p.cubicTo(-10, 34, -74, 26, -112, 0)
    p.closeSubpath()
    return p


_FEATHER = _feather_path()


def draw_feather(painter, mode, x, y, scale=1.0, angle=0.0, alpha=1.0):
    """The gold feather of the opening."""
    c = PALETTES[mode]
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setOpacity(painter.opacity() * alpha)
    painter.translate(x, y)
    painter.rotate(angle)
    painter.scale(scale, scale)
    grad = QtGui.QLinearGradient(-112, 0, 112, 0)
    grad.setColorAt(0.0, qcolor(c["gold"], 0))
    grad.setColorAt(0.28, qcolor(c["gold"], 200))
    grad.setColorAt(1.0, qcolor(c["gold"], 255))
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(grad)
    painter.drawPath(_FEATHER)
    painter.setClipPath(_FEATHER)
    painter.setPen(QtGui.QPen(qcolor(c["paper"], 60), 0.6))
    for i in range(-22, 23):
        bx = i * 5.0
        painter.drawLine(QtCore.QPointF(bx, 0), QtCore.QPointF(bx - 16, -38))
        painter.drawLine(QtCore.QPointF(bx, 0), QtCore.QPointF(bx - 16, 38))
    painter.setOpacity(painter.opacity() * 0.5)
    painter.drawTiledPixmap(QtCore.QRect(-115, -40, 230, 80), _grain_tile(mode))
    painter.setClipping(False)
    painter.setOpacity(painter.opacity() * 2)
    rachis = QtGui.QPainterPath()
    rachis.moveTo(-96, 1)
    rachis.quadTo(10, 6, 142, -1)
    painter.setPen(QtGui.QPen(qcolor(c["paper"], 235), 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
    painter.setBrush(QtCore.Qt.NoBrush)
    painter.drawPath(rachis)
    painter.restore()


def draw_hills(painter, mode, cuts, rect, offsets, frame=0, tops=None, first_layer=0, boil=True, glow=True):
    """Paint hill layers (far to near) across ``rect``; ``offsets`` scroll each layer.

    ``boil=False`` keeps the first cut variant (scenery that holds still while the characters
    shake); ``glow=False`` leaves out the stippled light along the crest.
    """
    c = PALETTES[mode]
    keys = ("hill_far", "hill_mid", "hill_near")
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setPen(QtCore.Qt.NoPen)
    for i, (cut, period) in enumerate(cuts):
        layer = first_layer + i
        top = rect.top() + (tops[i] if tops else 0)
        path = cut.path((frame // 2 + layer) if boil else layer)
        start = rect.left() - (offsets[i] % period) - period
        # shadows first, then paper, so neighbouring tiles never shade each other
        for brush, dx, dy in ((qcolor(c["shadow"], 70 if mode == "dark" else 40), 0.8, -1.2),
                              (qcolor(c[keys[layer]]), 0.0, 0.0)):
            painter.setBrush(brush)
            x = start
            while x < rect.right():
                painter.drawPath(path.translated(x + dx, top + dy))
                x += period
        if glow:
            specks = hill_glow(period, rect.height(), layer, mode)
            x = start
            while x < rect.right():
                painter.drawPixmap(int(x), int(top), specks)
                x += period
    painter.restore()


def wind_ribbon_path(length, wave, thickness, phase):
    pts_top, pts_bot = [], []
    n = 12
    for i in range(n + 1):
        x = -length * i / n
        y = math.sin(phase + i * 0.7) * wave
        taper = thickness * (1 - i / (n + 2))
        pts_top.append((x, y - taper / 2))
        pts_bot.append((x, y + taper / 2))
    return outline(pts_top + pts_bot[::-1])


def draw_ink_basket(painter, mode, transform, scale, frame=0, alpha=1.0):
    """The basket on its own (tipped over in 散落); ``transform`` maps its unit space."""
    strokes = basket_strokes("basket", 0)

    def mapper(_name, at):
        pt = transform.map(QtCore.QPointF(float(at[0]), float(at[1])))
        return pt.x(), pt.y()

    c = PALETTES[mode]
    painter.save()
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(qcolor(c["gold"], 255 * 0.8 * _WASH_ALPHA[mode][B.OCHRE] * alpha))
    painter.drawPath(transform.map(_basket().path(int(frame) // 2)))
    painter.restore()
    draw_marks(painter, mode, stroke_marks(strokes, mapper, scale, 4242 + (int(frame) // 2) % BOIL_VARIANTS * 131),
               alpha)


def draw_seal(painter, mode, x, y, size, text="存", alpha=1.0, angle=-6.0):
    """A cinnabar seal stamped onto paper: red square, character left as paper."""
    c = PALETTES[mode]
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setOpacity(painter.opacity() * alpha)
    painter.translate(x, y)
    painter.rotate(angle)
    s = size
    square = QtGui.QPainterPath()
    square.addRoundedRect(QtCore.QRectF(-s / 2, -s / 2, s, s), s * 0.12, s * 0.12)
    font = QtGui.QFont()
    font.setFamilies(["Source Han Serif SC", "Noto Serif CJK SC", "STZhongsong", "SimSun", "Songti SC"])
    font.setPixelSize(max(6, int(s * 0.70)))
    font.setBold(True)
    glyph = QtGui.QPainterPath()
    glyph.addText(0, 0, font, text)
    br = glyph.boundingRect()
    glyph.translate(-br.center().x(), -br.center().y())
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(qcolor(c["cinnabar"]))
    painter.drawPath(square.subtracted(glyph))
    painter.restore()


def draw_stele(painter, mode, x, ground, h, lit=0.0, frame=0):
    """A small roadside stone tablet; ``lit`` 0..1 makes its face glow gold."""
    c = PALETTES[mode]
    w = h * 0.46
    shape = outline([(-w / 2, 0, 1), (-w / 2, -h * 0.82, 1), (-w * 0.3, -h, 1), (w * 0.3, -h, 1),
                     (w / 2, -h * 0.82, 1), (w / 2, 0, 1)])
    painter.save()
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.translate(x, ground)
    painter.setPen(QtCore.Qt.NoPen)
    if lit > 0:
        halo = QtGui.QRadialGradient(0, -h * 0.55, h * 0.9)
        halo.setColorAt(0.0, qcolor(c["gold"], 110 * lit))
        halo.setColorAt(1.0, qcolor(c["gold"], 0))
        painter.setBrush(halo)
        painter.drawEllipse(QtCore.QPointF(0, -h * 0.55), h * 0.9, h * 0.9)
    painter.setBrush(qcolor(c["shadow"], 110))
    painter.drawPath(shape.translated(1.0, 1.3))
    painter.setBrush(qcolor(c["hill_far"]).lighter(135 if mode == "dark" else 100))
    painter.drawPath(shape)
    face = QtCore.QRectF(-w * 0.28, -h * 0.80, w * 0.56, h * 0.62)
    painter.setBrush(qcolor(c["gold"], 70 + 185 * lit))
    painter.drawRect(face)
    painter.restore()
