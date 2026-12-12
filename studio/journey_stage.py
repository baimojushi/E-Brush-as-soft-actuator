"""Staging the journey: which pose each joint of the two ink figures takes in each chapter.

No widgets and no timers.  ``JourneyStage.paint`` draws one frame of the
header scene for a :class:`journey.JourneyView`; ``OpeningScene.paint`` draws
one frame of the opening.  Both quantise time to 12 frames per second (动画
"一拍二" on film's 24), which is what makes paper read as paper.

Everything that carries a number takes it from the view, never from the clock:
seeds in the basket and on the tag come from logged frames, the stele lights
when the minimum frame count is reached, the path strip shows how much of the
safety time limit is used, and the walking pace follows the measured rate.
"""
from __future__ import annotations

import math
import random

from PySide6 import QtCore, QtGui

import journey as J
import anatomy as N
import emblem
import papercut_art as A
from material_theme import PALETTES, SERIF_FAMILIES

# The strip is painted with software rasterisation on the GUI thread (~24 ms
# per frame here), so the cadence is the cost. 6 fps still reads as stop-motion
# papercut and leaves the tick the room it needs for live data.
FPS = 6
BLEND_S = 0.5            # chapter change: paper pieces are moved over to the new pose
NUMERALS = "一二三四五六七八九十"


def frame_of(t):
    return int(math.floor(t * FPS))


def quantise(t):
    return frame_of(t) / FPS


def _span(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a))) if b > a else float(t >= b)


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def serif(pixel_size, bold=True, spacing=0.0):
    font = QtGui.QFont()
    font.setFamilies(list(SERIF_FAMILIES))
    font.setPixelSize(max(6, int(pixel_size)))
    font.setBold(bold)
    if spacing:
        font.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, spacing)
    return font


# --------------------------------------------------------------------------
# Pose library.  Angles are degrees, clockwise; unit space of papercut_art.
# --------------------------------------------------------------------------
def goat_walk(phase, lean=0.0, head=0.0, stride=1.0):
    """Walking goat; ``phase`` counts strides (1.0 = a full cycle).  The legs
    follow a lateral-sequence walk (anatomy.goat_walk_legs); the body dips a
    little twice per cycle as each hind leg takes the weight, the head nods
    with the fore-limb steps."""
    a = 2 * math.pi * phase
    pose = {"tilt": lean + 0.8 * math.sin(2 * a), "lift": 1.2 * (1 - abs(math.cos(2 * a))) * stride,
            "head": head - 3.0 * math.sin(2 * a + 0.6), "tail": 8 * math.sin(2 * a), "ear": 4 * math.sin(2 * a)}
    pose.update(N.goat_walk_legs(phase, stride))
    return pose


def goat_stand(head=0.0):
    pose = {"tilt": 0.0, "lift": 0.0, "head": head, "tail": 0.0, "ear": 0.0}
    pose.update(N.goat_stand_legs())
    return pose


def goat_lie(breath=0.0, head=-12.0):
    """Lying on the brisket (as in the reference): fore limbs folded under the
    chest, hind limbs folded with the hocks behind."""
    drop = A.GOAT_STAND - 27
    pose = {"lift": drop - breath, "tilt": -1.5, "head": head, "tail": 18, "ear": 6}
    pose.update(N.goat_lie_legs())
    return pose


def marten_run(phase, speed=1.0):
    """Half-bound: the whole spine takes part, the way a real mustelid's does.
    Gathered (arch -> +1, hind feet swinging up under the body): the hip
    joint folds the loin under sharply, the chest joint curls down to meet it,
    the body's centre lifts and shortens, head tucks down and in, tail drops.
    Stretched (arch -> -1, just after the hind feet push off): loin and chest
    both open the other way, the body lengthens and drops low over the
    ground, head reaches forward, tail flares up and back for balance."""
    legs, arch = N.marten_bound_legs(phase)
    gathered, stretched = max(0.0, arch), max(0.0, -arch)
    pose = {"chest": 20 * gathered - 16 * stretched,
            "hip": -46 * gathered + 22 * stretched,
            "head": -22 * gathered + 14 * stretched,
            "tail": -34 * stretched + 20 * gathered,
            "lift": -6.0 * stretched + 4.0 * gathered,
            "ear": 10 * gathered}
    pose.update(legs)
    return pose


def marten_sit(look=0.0, tail_sway=0.0):
    """Sitting up on the haunches: hind feet flat (plantigrade), fore feet
    planted in front."""
    pose = {"tilt": -58, "hip": 56, "head": 46 + look, "tail": 58 + tail_sway, "lift": 3.0}
    pose.update({"fn_x": 3.0, "ff_x": 1.0, "fn_y": 0.0, "ff_y": 0.0, "fn_ft": 18.0, "ff_ft": 18.0,
                 "hn_x": 7.0, "hf_x": 5.0, "hn_y": 0.0, "hf_y": 0.0, "hn_ft": 2.0, "hf_ft": 2.0})
    return pose


def marten_curl():
    """Asleep, curled up, tail wrapped round to the nose, feet tucked in."""
    pose = {"tilt": 2, "hip": -8, "head": 22, "tail": 171, "lift": 7.5, "ear": 14, "show": {"eye": "eye_closed"}}
    pose.update(N.marten_tuck_legs(4.0, 9.0))
    return pose


def marten_flat(flutter=0.0):
    """Pressed flat on the goat's back, holding on against the wind: fore feet
    reaching forward, hind feet braced back."""
    pose = {"tilt": 3, "hip": -4, "head": 10, "tail": -22 + flutter, "lift": 7.5, "ear": 18}
    pose.update(N.marten_tuck_legs(8.0, -4.0))
    for leg in ("hn", "hf"):
        pose[leg + "_ft"] = 10.0
    return pose


def marten_pick(depth=1.0):
    pose = {"tilt": 22 * depth, "hip": -24 * depth, "head": 34 * depth, "tail": -18, "lift": 0.0}
    pose.update(N.marten_stand_legs())
    for leg in ("fn", "ff"):
        pose[leg + "_x"] += 4 * depth
    return pose


def marten_greet(rear=1.0):
    """Reared up on the hind legs, front paws off the ground, head tipped up
    and back -- a held, stable portrait pose (unlike marten_toss, which is a
    brief mid-motion frame keyed to throwing a seed)."""
    pose = {"tilt": -72 * rear, "hip": 70 * rear, "head": 34 * rear, "tail": 46 * rear, "lift": 1.0 * rear}
    pose.update(N.marten_stand_legs())
    for leg in ("fn", "ff"):
        pose[leg + "_x"] += 2.0 * rear
        pose[leg + "_y"] = -9.0 * rear
        pose[leg + "_ft"] = 12.0 + 90.0 * rear
    for leg in ("hn", "hf"):
        pose[leg + "_ft"] = 2.0
    return pose


def marten_toss(k):
    """Rearing up to toss a seed (k: 0 -> 1): fore feet leave the ground."""
    up = math.sin(math.pi * min(1.0, k * 1.2))
    pose = {"tilt": -40 * up, "hip": 38 * up, "head": 10 - 40 * up, "tail": 30 * up, "lift": 0.0}
    pose.update(N.marten_stand_legs())
    for leg in ("fn", "ff"):
        pose[leg + "_x"] += 4 * up
        pose[leg + "_y"] = -7 * up
        pose[leg + "_ft"] = 12 + 70 * up
    for leg in ("hn", "hf"):
        pose[leg + "_x"] += 3 * up
        pose[leg + "_ft"] = 24 - 14 * up
    return pose


# --------------------------------------------------------------------------
# Header stage
# --------------------------------------------------------------------------
class JourneyStage:
    """Draws the journey into a band such as the 92 px window header."""

    def __init__(self):
        self.goat = A.make_goat()
        self.marten = A.make_marten()
        self._hill_cache = {}
        self._dist = 0.0
        self._last_t = None
        self._view = None
        self._prev_view = None
        self._changed_at = -10.0
        self._span_lr = (0.0, 1.0)
        self._ground_at = lambda x: 0.0
        rng = random.Random(17)
        self._stars = [(rng.random(), rng.random() * 0.55, rng.uniform(1.6, 3.4), rng.uniform(0, 6.28))
                       for _ in range(14)]
        self._ribbons = [(rng.random(), rng.uniform(0.15, 0.85), rng.uniform(0.7, 1.3), rng.uniform(0, 6.28))
                         for _ in range(6)]
        self._scatter = [(rng.uniform(-1, 1), rng.uniform(0.2, 1.0), rng.uniform(0, 360)) for _ in range(9)]

    # ---- state -----------------------------------------------------------
    @property
    def view(self):
        return self._view

    def set_view(self, view, t):
        """Adopt a new :class:`journey.JourneyView`; ``t`` is the stage clock."""
        if view is None:
            return
        if self._view is None:
            self._view = view
            return
        if view.chapter != self._view.chapter:
            self._prev_view = self._view
            self._changed_at = t
        self._view = view

    def _hills(self, mode, height):
        key = (mode, int(height))
        if key not in self._hill_cache:
            period = 520
            self._hill_cache[key] = [(A.hill_cut(period, height, layer, seed=5), period) for layer in range(3)]
        return self._hill_cache[key]

    # ---- one frame ---------------------------------------------------------
    def paint(self, p, rect, mode, t, animate=True, tag=True, focus=None):
        """Draw the scene into ``rect`` (QRectF).  With ``animate`` False the
        chapter is shown as a still picture (reduced motion).  ``focus`` is the
        (left, right) span where the characters, moon and tag should stand;
        scenery always fills the whole ``rect``."""
        view = self._view or J.JourneyView(J.REST, 0.0, None)
        tq = quantise(t) if animate else 0.0
        frame = frame_of(t) if animate else 0
        if self._last_t is None or not animate:
            dt = 0.0
        else:
            dt = max(0.0, min(0.25, tq - self._last_t))
        self._last_t = tq
        moving = view.chapter in (J.WALK, J.HEADWIND, J.GATHER)
        pace = view.speed if moving else 0.0
        self._dist += dt * pace

        h = rect.height()
        s = h * 0.0050                                    # unit -> px
        ground = rect.bottom() - h * 0.12
        fl, fr = focus if focus else (rect.left(), rect.right())
        fw = max(1.0, fr - fl)
        self._span_lr = (fl, fw)
        gx = self._goat_x(view.chapter)

        p.save()
        p.setClipRect(rect)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        self._sky(p, rect, mode, tq, view, fl, fw)
        hills = self._hills(mode, h * 0.62)
        # the near layer must keep pace with the goat's feet; the far two drift slower so the
        # backdrop calms down (they used to move at 0.25 / 0.55)
        offs = [self._dist * v * s * 60 for v in (0.12, 0.30, 1.0)]
        A.draw_hills(p, mode, hills, QtCore.QRectF(rect.left(), rect.top() + h * 0.38, rect.width(), h * 0.62),
                     offs, frame, tops=(0, 0, 0), boil=False, glow=False)
        hill_top, near_period = rect.top() + h * 0.38, hills[2][1]
        self._ground_at = lambda x: hill_top + A.hill_crest(near_period, h * 0.62, 2,
                                                            (x - rect.left() + offs[2]) % near_period) + 1.0 * s

        k = _ease(_span(t, self._changed_at, self._changed_at + BLEND_S)) if animate else 1.0
        cur = self._compose(view, tq, gx, ground, s, frame, offs[2])
        if self._prev_view is not None and k < 1.0:
            old = self._compose(self._prev_view, tq, gx, ground, s, frame, offs[2])
            goat_pose = A.blend_pose(old["goat"], cur["goat"], k)
            marten_pose = A.blend_pose(old["marten"], cur["marten"], k)
            if old.get("mount") or cur.get("mount"):
                marten_pose = self._remount(old, cur, goat_pose, marten_pose, k)
        else:
            goat_pose, marten_pose = cur["goat"], cur["marten"]

        goat_pose = self._plant(goat_pose, s, N.GOAT_SHOULDER[0], N.GOAT_HIP[0])
        if not cur.get("mount"):
            marten_pose = self._plant(marten_pose, s, N.MARTEN_SHOULDER[0], -12.0 + N.MARTEN_HIP[0])
        for fn in cur.get("behind", ()):
            fn(p, mode, frame)
        world = self.goat.draw(p, mode, goat_pose, frame)
        self._basket_seeds(p, mode, goat_pose, world, view, frame)
        if cur.get("marten_behind_props"):
            for fn in cur.get("front", ()):
                fn(p, mode, frame)
        self.marten.draw(p, mode, marten_pose, frame + 1)
        if not cur.get("marten_behind_props"):
            for fn in cur.get("front", ()):
                fn(p, mode, frame)
        if view.chapter == J.ARRIVE:
            self._seal(p, mode, world, goat_pose, t - view.entered_at if animate else 9.0, s)
        if tag:
            self._tag(p, QtCore.QRectF(fl, rect.top(), fw, h), mode, view, t, animate)
        p.restore()

    # ---- composition -------------------------------------------------------
    def _plant(self, pose, s, fore_x, hind_x):
        """Stand each foot on the hill under it (not on the ground under the body)."""
        pose = dict(pose)
        x, y = pose.get("x", 0.0), pose.get("y", 0.0)
        sc = pose.get("scale", s)
        sx = sc * pose.get("flip", 1.0)
        for leg in ("fn", "ff", "hn", "hf"):
            if leg + "_x" not in pose:
                continue
            ux = (fore_x if leg[0] == "f" else hind_x) + pose[leg + "_x"]
            pose[leg + "_y"] = pose.get(leg + "_y", 0.0) + (self._ground_at(x + ux * sx) - y) / max(1e-6, sc)
        return pose

    def _mount_point(self, goat_pose, along=-4.0):
        """Where the marten sits: the top of the goat's back, in screen space."""
        world = self.goat.transforms(goat_pose)
        pt = world["torso"].map(QtCore.QPointF(along, -24))
        return pt.x(), pt.y()

    def _remount(self, old, cur, goat_pose, marten_pose, k):
        # keep a riding marten glued to the blended goat
        if old.get("mount") and cur.get("mount"):
            x, y = self._mount_point(goat_pose, cur["mount"])
            marten_pose["x"], marten_pose["y"] = x, y
        return marten_pose

    def _goat_x(self, chapter):
        fl, fw = self._span_lr
        # while foraging the marten runs ahead, so the goat walks further left
        return fl + fw * (0.40 if chapter == J.GATHER else 0.52)

    def _compose(self, view, tq, gx, ground, s, frame, near_scroll):
        ch = view.chapter
        gx = self._goat_x(ch)
        ground = self._ground_at(gx)
        out = {"goat": None, "marten": None, "behind": [], "front": []}
        base = {"x": gx, "y": ground, "scale": s}
        if ch == J.REST:
            breath = 0.9 * math.sin(tq * 1.7)
            out["goat"] = {**base, **goat_lie(breath, head=-14 + 1.5 * math.sin(tq * 0.6))}
            out["mount"] = 2.0
            x, y = self._mount_point(out["goat"], 2.0)
            out["marten"] = {"x": x, "y": y, "scale": s, **marten_curl(),
                             "chest": 1.2 * math.sin(tq * 1.7)}
        elif ch == J.WAKE:
            out["goat"] = {**base, **goat_lie(0.0, head=-22 + 6 * math.sin(tq * 0.9))}
            out["goat"]["ear"] = -8 if frame % 30 < 3 else 6
            out["mount"] = -4.0
            x, y = self._mount_point(out["goat"], -4.0)
            beat = int(tq / 1.6)
            flip_t = tq - beat * 1.6
            facing = 1 if beat % 2 == 0 else -1
            flip = facing * (1 if flip_t > 0.17 else (-0.3 if flip_t < 0.09 else 0.3))
            out["marten"] = {"x": x, "y": y, "scale": s, "flip": flip,
                             **marten_sit(look=-8 * math.sin(tq * 3.0), tail_sway=6 * math.sin(tq * 2.0))}
            out["marten"]["ear"] = -20 if frame % 18 < 2 else 0
        elif ch in (J.WALK, J.HEADWIND):
            wind = ch == J.HEADWIND
            phase = self._dist * 1.25
            out["goat"] = {**base, **goat_walk(phase, lean=4.0 if wind else 0.0, head=26 if wind else 0.0,
                                               stride=0.7 if wind else 1.0)}
            if wind:
                out["goat"]["ear"] = 30
                out["goat"]["tail"] = -30
            out["mount"] = -2.0
            x, y = self._mount_point(out["goat"], -2.0)
            if wind:
                out["marten"] = {"x": x, "y": y, "scale": s, **marten_flat(16 * math.sin(tq * 9.0))}
                out["front"].append(lambda p, mode, f, tq=tq, gx=gx, ground=ground, s=s:
                                    self._wind(p, mode, tq, gx, ground, s))
            else:
                sway = 8 * math.sin(2 * math.pi * phase)
                out["marten"] = {"x": x, "y": y, "scale": s, **marten_sit(look=-10, tail_sway=sway)}
                out["marten"]["tilt"] = -58 + 3 * math.sin(4 * math.pi * phase)
        elif ch == J.GATHER:
            phase = self._dist * 1.25
            out["goat"] = {**base, **goat_walk(phase), "show": {"pack": "all"}}
            out["marten"], seed_fx = self._gatherer(view, tq, gx, ground, s, phase)
            out["front"].append(seed_fx)
            g = view.gather
            if g is not None:
                out["behind"].append(lambda p, mode, f, g=g: self._stele(p, mode, g, gx, ground, s, f))
                out["behind"].append(lambda p, mode, f, g=g: self._trail(p, mode, g, gx, ground, s))
        elif ch == J.ARRIVE:
            out["goat"] = {**base, **goat_stand(head=-6), "show": {"pack": "all"}}
            et = tq - view.entered_at if view.entered_at <= tq else 9.0
            hop = math.sin(math.pi * _span(et, 0.9, 1.4)) * 12
            out["marten"] = {"x": gx + 112 * s, "y": self._ground_at(gx + 112 * s), "scale": s,
                             **marten_sit(look=-28),
                             "lift": -hop}
        elif ch == J.SCATTER:
            out["goat"] = {**base, **goat_stand(head=34), "flip": -1, "show": {"pack": "strap"}}
            bx = gx - 82 * s
            out["behind"].append(lambda p, mode, f: self._spill(p, mode, bx, self._ground_at(bx), s, f))
            out["marten"] = {"x": bx + 30 * s, "y": self._ground_at(bx + 30 * s), "scale": s, "flip": -1,
                             **marten_pick(0.5 + 0.2 * math.sin(tq * 1.4))}
            out["marten"]["ear"] = 30
        else:
            out["goat"] = {**base, **goat_stand()}
            out["marten"] = {"x": gx + 70 * s, "y": ground, "scale": s}
        return out

    def _gatherer(self, view, tq, gx, ground, s, phase):
        """Marten forages ahead of the goat and tosses each seed into the basket."""
        cycle = 2.2 / max(0.4, view.speed or 0.8)
        u = (tq % cycle) / cycle
        ahead = 128 * s
        # run ahead (0..0.4), stop and pick (0.4..0.62, drifts back with the ground), toss (0.62..0.9)
        if u < 0.4:
            rel = ahead + 34 * s * _ease(u / 0.4)
            pose = marten_run(tq * 3.2)
        elif u < 0.62:
            rel = ahead + 34 * s - 20 * s * (u - 0.4) / 0.22
            pose = marten_pick(math.sin(math.pi * (u - 0.4) / 0.22))
        else:
            rel = ahead + 14 * s - 14 * s * (u - 0.62) / 0.38
            pose = marten_toss((u - 0.62) / 0.28) if u < 0.9 else marten_run(tq * 3.2)
        mx = gx + rel
        marten = {"x": mx, "y": self._ground_at(mx), "scale": s, **pose}

        def seed_fx(p, mode, frame, u=u, mx=mx):
            if u < 0.5:                                     # a seed lies in the grass ahead
                A.draw_seed(p, mode, mx + 26 * s, ground - 1.5 * s, size=s * 1.4, angle=-20)
            elif 0.66 <= u < 0.92:                          # ... and flies into the basket
                k = (u - 0.66) / 0.26
                x0, y0 = mx + 14 * s, ground - 22 * s
                x1, y1 = gx - 8 * s, ground - (A.GOAT_STAND + 46) * s
                x = x0 + (x1 - x0) * k
                y = y0 + (y1 - y0) * k - math.sin(math.pi * k) * 34 * s
                A.draw_seed(p, mode, x, y, size=s * 1.5, angle=k * 540)
        return marten, seed_fx

    # ---- props -------------------------------------------------------------
    def _basket_seeds(self, p, mode, pose, world, view, frame):
        if pose.get("show", {}).get("pack") != "all" or "basket" not in world:
            return
        n = 0
        if view.gather is not None:
            n = view.gather.seeds
        elif view.chapter == J.ARRIVE:
            n = max(1, int(view.outcome.get("frames", 0)) // J.FRAMES_PER_SEED)
        visible = min(9, n)
        t = world["basket"]
        sc = abs(pose.get("scale", 1.0))
        for i in range(visible):
            row = i // 5
            col = i % 5
            pt = t.map(QtCore.QPointF(-12 + col * 6 + row * 3, -20 - row * 3.2))
            A.draw_seed(p, mode, pt.x(), pt.y(), size=sc * 1.25, angle=(i * 47) % 180 - 90)

    def _seal(self, p, mode, world, pose, et, s):
        if "basket" not in world:
            return
        k = _span(et, 0.3, 0.75)
        if k <= 0:
            return
        pt = world["basket"].map(QtCore.QPointF(0, -4))
        size = 22 * s * (1 + 1.4 * (1 - _ease(k)))
        alpha = min(1.0, k * 2.5)
        A.draw_seal(p, mode, pt.x(), pt.y(), size, "存", alpha=alpha, angle=-8 + 10 * (1 - k))

    def _stele(self, p, mode, g, gx, ground, s, frame):
        reach = min(1.0, g.frames / max(1, g.minimum_frames))
        x = gx + 40 * s + (1 - reach) * 150 * s
        if g.enough:                                        # passed: it falls behind, then stays there
            extra = (g.frames - g.minimum_frames) / max(1, g.minimum_frames)
            x -= min(1.0, extra) * 120 * s
        A.draw_stele(p, mode, x, ground + 2 * s, 30 * s, lit=1.0 if g.enough else 0.15 * reach, frame=frame)

    def _trail(self, p, mode, g, gx, ground, s):
        c = PALETTES[mode]
        y = ground + 7 * s
        x0, x1 = gx - 120 * s, gx + 150 * s
        p.save()
        p.setPen(QtCore.Qt.NoPen)
        steps = 26
        for i in range(steps):
            x = x0 + (x1 - x0) * i / steps
            used = i / steps < g.trip
            p.setBrush(A.qcolor(c["gold"] if used else c["paper"], 220 if used else 70))
            p.drawRect(QtCore.QRectF(x, y, (x1 - x0) / steps * 0.6, 1.8 * max(1.0, s * 1.5)))
        p.restore()

    def _spill(self, p, mode, bx, ground, s, frame):
        t = QtGui.QTransform()
        t.translate(bx, ground - 7 * s)
        t.rotate(-104)
        t.scale(s, s)
        A.draw_ink_basket(p, mode, t, s, frame)
        for dx, dist, ang in self._scatter:
            A.draw_seed(p, mode, bx - 14 * s - dist * 44 * s + dx * 6 * s, ground - 1.2 * s - abs(dx) * 2 * s,
                        size=s * 1.35, angle=ang)

    def _wind(self, p, mode, tq, gx, ground, s):
        c = PALETTES[mode]
        p.save()
        p.setPen(QtCore.Qt.NoPen)
        for fx, fy, size, ph in self._ribbons:
            x = gx + 260 * s - ((tq * 220 * size * s + fx * 560 * s) % (560 * s))
            y = ground - fy * 130 * s
            path = A.wind_ribbon_path(70 * s * size, 5 * s, 4.2 * s, ph + tq * 6)
            p.setBrush(A.qcolor(c["shadow"], 100))
            p.drawPath(path.translated(x + 1.2, y + 1.5))
            p.setBrush(A.qcolor(c["paper"], 215) if mode == "dark" else A.qcolor(c["hill_near"], 190))
            p.drawPath(path.translated(x, y))
        p.restore()

    def _sky(self, p, rect, mode, tq, view, fl, fw):
        w, h = rect.width(), rect.height()
        night = view.chapter in (J.REST, J.WAKE)
        if mode != "dark":      # on the night palette the shaft was a flat grey wedge
            A.draw_light_shaft(p, mode, fl + fw * 0.52, rect.top() - 4, rect.bottom(), h * 2.2, alpha=1.0)
        for i, (fx, fy, size, ph) in enumerate(self._stars):
            if not night and i % 2:
                continue
            on = 0.5 + 0.5 * math.sin(tq * 1.6 + ph)
            A.draw_star(p, mode, rect.left() + fx * w, rect.top() + 4 + fy * h, size * 0.42 * max(0.8, h / 92) * on,
                        alpha=0.35 + 0.45 * on)
        # gold ribbons drifting slowly across the sky
        for k, (fx, fy, size, ph) in enumerate(self._ribbons[:3]):
            length = fw * (0.16 + 0.06 * size)
            x = fl + fw * 0.05 + ((fx * fw + tq * (3.5 + 2 * size)) % (fw * 1.3)) - fw * 0.1
            y = rect.top() + h * (0.08 + fy * 0.22)
            A.draw_ribbon(p, mode, x, y, length, -8 + 6 * math.sin(tq * 0.3 + ph), ph + tq * 0.35,
                          alpha=0.55, wave=h * 0.05, thickness=h * 0.05)

    def _tag(self, p, rect, mode, view, t, animate):
        """A paper slip that drops in on each chapter: 第三回 · 上路."""
        c = PALETTES[mode]
        h = rect.height()
        et = (t - view.entered_at) if animate else 9.0
        k = _ease(_span(quantise(max(0.0, et)), 0.0, 0.42))
        swing = math.sin(et * 9) * 6 * (1 - _span(et, 0.0, 1.2)) if animate else 0.0
        idx = J.ORDER.index(view.chapter)
        title = view.title
        sub = _tag_line(view)
        c = PALETTES[mode]
        w = max(64.0, h * 0.9)
        x = rect.left() + 10
        p.save()
        p.setOpacity(p.opacity() * k)
        p.translate(x, rect.top() + h * 0.16 - (1 - k) * 6)
        p.setPen(A.qcolor(c["gold"]))
        p.setFont(serif(h * 0.11, False, spacing=3))
        p.drawText(QtCore.QRectF(0, 0, w, h * 0.14), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, f"第{NUMERALS[idx]}回")
        p.setPen(A.qcolor(c["paper"] if mode == "dark" else c["text"]))
        p.setFont(serif(h * 0.24, True, spacing=4))
        p.drawText(QtCore.QRectF(0, h * 0.14, w, h * 0.30), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, title)
        p.setPen(QtGui.QPen(A.qcolor(c["gold"], 170), 1))
        p.drawLine(QtCore.QPointF(0, h * 0.48), QtCore.QPointF(w * 0.6 * k, h * 0.48))
        p.setPen(A.qcolor(c["gold_soft"]))
        p.setFont(serif(h * 0.115, False))
        p.drawText(QtCore.QRectF(0, h * 0.50, w, h * 0.16), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, sub)
        del swing
        p.restore()


def _tag_line(view):
    if view.chapter == J.GATHER and view.gather is not None:
        return f"{view.gather.seeds} 粒 · {view.gather.frames} 帧"
    if view.chapter == J.ARRIVE:
        return f"{int(view.outcome.get('frames', 0))} 帧 · 已存"
    return J.CHAPTERS[view.chapter]["status"]


# --------------------------------------------------------------------------
# Opening (about 4.6 s): the hills are laid down, the goat walks in and lies
# down, the marten scampers over and curls up on its back, the goat lifts its
# head to the stars, and the title is stamped.
# --------------------------------------------------------------------------
class OpeningScene:
    """The opening page.

    It presents the painted emblem (``studio/assets/emblem_*.png`` through
    :mod:`emblem`) -- the project's own hand-drawn logo, regraded to the studio
    palette -- rather than anything generated from the puppet rig: this is the
    first thing anyone sees, so it should be the finished drawing.

    The motion around it is deliberately quiet and in the tool's own language:
    the paper settles in, the seal is brushed in, the title is laid on, and a
    cinnabar chop is stamped beside it.  The travelling goat-and-marten
    animation still runs in the window header all session long
    (:class:`JourneyStage`); the opening does not repeat it.
    """

    DURATION = 4.6
    EMBLEM_IN = (0.35, 1.70)      # the seal fades and settles into place
    TITLE_IN = (1.95, 2.60)
    SEAL_AT = (2.75, 3.10)

    def __init__(self):
        self._grounds = {}
        rng = random.Random(5)
        self._stars = [(rng.random(), rng.random() * 0.55, rng.uniform(2.0, 5.5), rng.uniform(0, 6.28),
                        rng.uniform(0.15, 1.2)) for _ in range(34)]

    def _ground(self, mode):
        if mode not in self._grounds:
            self._grounds[mode] = A.stipple_ground(440, 440, mode, cell=220, strength=0.3)
        return self._grounds[mode]

    def paint(self, p, rect, mode, t, title="E·BRUSH STUDIO", subtitle="山羊与黄貂 · 一程采集"):
        c = PALETTES[mode]
        tq = quantise(t)
        w, h = rect.width(), rect.height()
        s = max(0.9, min(2.6, h / 330.0))
        cx = rect.left() + w * 0.5
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)

        sky = QtGui.QLinearGradient(0, rect.top(), 0, rect.bottom())
        sky.setColorAt(0.0, A.qcolor(c["ink_deep"]))
        sky.setColorAt(0.65, A.qcolor(c["sky_top"]))
        sky.setColorAt(1.0, A.qcolor(c["sky_bottom"]))
        p.fillRect(rect, sky)

        # paper grain settles in first
        p.setOpacity(0.38 * _ease(_span(tq, 0.0, 0.9)))
        p.drawTiledPixmap(rect.toRect(), self._ground(mode))
        p.setOpacity(1.0)

        # a few stars pinned up behind, as in the night header
        if mode == "dark":
            for fx, fy, size, ph, at in self._stars:
                if tq < at:
                    continue
                on = 0.6 + 0.4 * math.sin(tq * 2.2 + ph)
                A.draw_star(p, mode, rect.left() + fx * w, rect.top() + h * 0.04 + fy * h * 0.55,
                            size * s * 0.55 * on, alpha=on * 0.8)

        # the emblem: the painted artwork, brushed in and settling a touch
        k = _ease(_span(tq, *self.EMBLEM_IN))
        if k > 0:
            lift = (1 - k) * h * 0.035
            emblem.draw(p, QtCore.QRectF(rect.left(), rect.top() - h * 0.055, w, h * 0.86), mode,
                        scale=0.80 + 0.055 * k, alpha=min(1.0, k * 1.25), dy=lift)

        # title is laid on, then the chop is stamped beside it
        ta = _span(tq, *self.TITLE_IN)
        if ta > 0:
            base = rect.top() + h * 0.88
            p.setOpacity(p.opacity() * ta)
            p.setFont(serif(26 * s * 0.55 + 10, True, spacing=8 * s * 0.6 + (1 - ta) * 12))
            p.setPen(A.qcolor(c["paper"] if mode == "dark" else c["text"]))
            p.drawText(QtCore.QRectF(rect.left(), base - 24 * s, w, 34 * s), QtCore.Qt.AlignCenter, title)
            p.setFont(serif(9 * s * 0.6 + 7, False, spacing=5))
            p.setPen(A.qcolor(c["gold"]))
            p.drawText(QtCore.QRectF(rect.left(), base + 8 * s, w, 22 * s), QtCore.Qt.AlignCenter, subtitle)
            p.setOpacity(1.0)
        sk = _span(tq, *self.SEAL_AT)
        if sk > 0:
            size = 20 * s * (1 + 1.2 * (1 - _ease(sk)))
            fm = QtGui.QFontMetricsF(serif(26 * s * 0.55 + 10, True, spacing=8 * s * 0.6))
            tx = cx + fm.horizontalAdvance(title) / 2 + 18 * s
            A.draw_seal(p, mode, tx, rect.top() + h * 0.88 - 8 * s, size, "笔", alpha=min(1.0, sk * 3), angle=-8)
        p.restore()
