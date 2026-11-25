"""Limb anatomy and gaits of the goat (山羊) and the yellow-throated marten (黄喉貂).

Pure numpy, no Qt.  The legs are no longer pinned paper pieces swinging by a
single angle; each is a chain of real segments solved so that the foot stands
where the gait puts it.  Units are the puppets' unit space (y down, facing
right, ground at y = 0).

Goat (ruminant, unguligrade), after veterinary anatomy:

* fore limb: shoulder joint -> humerus (inside the body) -> elbow (points
  back) -> radius -> carpus (the "knee"; when it flexes it juts forward and the
  cannon folds back) -> fused metacarpal III/IV (cannon) -> fetlock with two
  dewclaws behind -> short, almost upright pastern -> hoof;
* hind limb: hip joint -> femur (inside the body) -> stifle (true knee, points
  forward) -> tibia (gaskin) -> hock (calcaneus juts back as the point of the
  hock) -> cannon -> fetlock -> pastern -> hoof.  Ruminants have the reciprocal
  apparatus (peroneus tertius in front, superficial digital flexor behind):
  stifle and hock always flex and extend together.  Here this is a fixed
  relation between the femur and cannon directions, which also turns the
  three-bone hind leg into a two-bone problem;
* standing square, the cannon of the hind leg is near vertical under the pin
  bone (tuber ischii) and the fore leg is an almost straight column;
* walk: lateral sequence (left hind, left fore, right hind, right fore, a
  quarter cycle apart), duty factor about 0.64; in swing the carpus and the
  fetlock flex and the hoof is carried tucked back.

Marten (mustelid, semi-plantigrade): long body, short strong legs, broad feet.

* fore limb: shoulder -> humerus -> elbow (points back) -> forearm -> wrist ->
  broad forefoot, wrist slightly raised;
* hind limb: hip -> femur -> knee (points forward) -> tibia -> heel (raised a
  little when moving, flat on the ground when sitting) -> long hind foot;
* gait: a half-bound / lope; the forefeet land one just after the other, the
  hind feet come forward to land close behind them while the back arches, then
  the hind legs push and the body extends.

Foot targets in a pose are given relative to the limb girdle (shoulder or hip
joint) in x and to the ground in y, so a pose stays valid whatever the body
does above it.
"""
from __future__ import annotations

import math

import numpy as np


def _dir(deg):
    a = math.radians(deg)
    return np.array([math.cos(a), math.sin(a)])


def _rot(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s], [s, c]])


def _ang(v):
    return math.degrees(math.atan2(v[1], v[0]))


def ik2(root, target, l1, l2, bend):
    """Middle joint of a two-bone chain from ``root`` towards ``target``.

    ``bend`` +1 puts the joint on the side of +(dy, -dx) of the root->target
    direction: for a leg pointing down that is forward (+x); -1 is backward.
    An unreachable target straightens the chain towards it."""
    root = np.asarray(root, float)
    d = np.asarray(target, float) - root
    dist = float(np.hypot(*d))
    u = d / dist if dist > 1e-9 else np.array([0.0, 1.0])
    dist = min(max(dist, abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    perp = np.array([u[1], -u[0]])
    return root + u * a + perp * h * bend


# --------------------------------------------------------------------------
# Goat
# --------------------------------------------------------------------------
# Landmarks in the torso piece's own space (papercut_art: torso centre 69 units
# above the ground, x forward, y down).  Withers height about 97 units.
GOAT_SHOULDER = (54.0, 2.0)        # point of shoulder (humeral head)
GOAT_HIP = (-46.0, -2.0)           # hip joint (coxofemoral), below the middle of the pelvis
GOAT_PIN = (-59.0, -5.0)           # pin bone / point of buttock (tuber ischii)
GOAT_WITHERS = (30.0, -28.0)
GOAT_COXAE = (-32.0, -27.0)        # point of hip (tuber coxae)

GF = {"humerus": 16.0, "radius": 27.0, "cannon": 17.0, "pastern": 5.0}
GH = {"femur": 20.0, "tibia": 29.0, "cannon": 19.5, "pastern": 5.0}
HOOF = np.array([[-1.3, 0.0], [1.7, 0.0], [4.9, 4.3], [-0.7, 4.3]])   # coronet back/front, toe, heel
HOOF_CONTACT = np.array([2.1, 4.3])         # middle of the sole, in the stance frame
PASTERN_STANCE = 66.0                       # pastern slope standing (short and nearly upright)
HIND_DELTA = 22.0                           # cannon direction minus femur direction (reciprocal apparatus)


def _hoof(contact, pastern_deg):
    """Coronet and hoof outline for a sole point and a pastern direction."""
    R = _rot(pastern_deg - PASTERN_STANCE)
    coronet = np.asarray(contact, float) - R @ HOOF_CONTACT
    return coronet, coronet + HOOF @ R.T


def goat_fore(shoulder, contact, humerus_deg=116.0, pastern_deg=PASTERN_STANCE):
    """Joints of a goat fore limb (unit space)."""
    shoulder = np.asarray(shoulder, float)
    elbow = shoulder + GF["humerus"] * _dir(humerus_deg)
    coronet, hoof = _hoof(contact, pastern_deg)
    fetlock = coronet - GF["pastern"] * _dir(pastern_deg)
    carpus = ik2(elbow, fetlock, GF["radius"], GF["cannon"], +1)
    return {"shoulder": shoulder, "elbow": elbow, "carpus": carpus, "fetlock": fetlock,
            "coronet": coronet, "hoof": hoof}


def goat_hind(hip, contact, pastern_deg=PASTERN_STANCE, delta=HIND_DELTA):
    """Joints of a goat hind limb with stifle and hock coupled (unit space)."""
    hip = np.asarray(hip, float)
    coronet, hoof = _hoof(contact, pastern_deg)
    fetlock = coronet - GH["pastern"] * _dir(pastern_deg)
    # femur + cannon act as one rigid "bone" because their angles are tied
    combo = GH["femur"] * _dir(0.0) + GH["cannon"] * _dir(delta)
    l1, gamma = float(np.hypot(*combo)), _ang(combo)
    best = None
    for bend in (1, -1):
        j = ik2(hip, fetlock, l1, GH["tibia"], bend)
        theta = _ang(j - hip) - gamma
        stifle = hip + GH["femur"] * _dir(theta)
        hock = stifle + (fetlock - j)
        score = (stifle[0] - hock[0]) + 0.2 * (stifle[0] - hip[0])     # stifle forward, hock behind
        if best is None or score > best[0]:
            best = (score, stifle, hock)
    _s, stifle, hock = best
    tib = hock - stifle
    tib_u = tib / max(1e-9, float(np.hypot(*tib)))
    back = np.array([-tib_u[1], tib_u[0]])
    if back[0] > 0:
        back = -back
    # the calcaneus juts out behind and a little above the hock (point of the hock)
    point = hock + back * 3.2 - tib_u * 1.5
    return {"hip": hip, "stifle": stifle, "hock": hock, "point": point, "fetlock": fetlock,
            "coronet": coronet, "hoof": hoof}


# Neutral stance: foot contact x relative to the girdle joint.
GOAT_FORE_X = -3.0
GOAT_HIND_X = -6.4
GOAT_LEGS = ("fn", "ff", "hn", "hf")          # fore near / far, hind near / far


def goat_stand_legs(spread=1.0):
    pose = {}
    for leg, dx in (("fn", 2.0), ("ff", -2.0), ("hn", -1.5), ("hf", 1.5)):
        front = leg[0] == "f"
        pose[leg + "_x"] = (GOAT_FORE_X if front else GOAT_HIND_X) + dx * spread
        pose[leg + "_y"] = 0.0
        pose[leg + "_pas"] = PASTERN_STANCE
        if front:
            pose[leg + "_hum"] = 116.0
    pose["hind_delta"] = HIND_DELTA
    return pose


# lateral-sequence walk: left hind 0, left fore 0.25, right hind 0.5, right fore 0.75
GOAT_PHASE = {"hn": 0.0, "fn": 0.25, "hf": 0.5, "ff": 0.75}
GOAT_DUTY = 0.64
GOAT_STRIDE = 48.0             # units per cycle (matches the stage's ground scroll)


def goat_walk_legs(phase, stride=1.0):
    """Hoof targets for a walk; the planted hoof moves back exactly one stride
    per cycle, so it does not slide against the scrolling ground."""
    pose = goat_stand_legs()
    half = GOAT_STRIDE * stride * GOAT_DUTY / 2
    for leg, off in GOAT_PHASE.items():
        front = leg[0] == "f"
        base = GOAT_FORE_X if front else GOAT_HIND_X
        u = (phase - off) % 1.0
        if u < GOAT_DUTY:                                  # stance: hoof planted, body passes over it
            q = u / GOAT_DUTY
            x, y = base + half - 2 * half * q, 0.0
            pas = PASTERN_STANCE + 8 * (q - 0.5)           # pastern sinks a little mid-stance
            hum = 106.0 + 20.0 * q                         # humerus retracts
        else:                                              # swing: lift, fold, reach
            q = (u - GOAT_DUTY) / (1 - GOAT_DUTY)
            e = q * q * (3 - 2 * q)
            x = base - half + 2 * half * e
            lift = (11.0 if front else 8.0) * stride
            y = -lift * math.sin(math.pi * q) ** 1.3          # lifted high early, set down at the end
            fold = math.sin(math.pi * q)
            pas = PASTERN_STANCE + (95.0 if front else 70.0) * fold    # fetlock flexes, hoof tucked back
            hum = 126.0 - 22.0 * e                         # humerus protracts
        pose[leg + "_x"], pose[leg + "_y"], pose[leg + "_pas"] = x, y, pas
        if front:
            pose[leg + "_hum"] = hum
    return pose


def goat_lie_legs():
    """Sternal recumbency: the elbow rides up beside the chest, the forearm runs
    forward and down, the carpus folds under the front of the brisket and the
    cannon lies folded back with the hoof pointing back.  Hind limbs: stifle
    forward, hock on the ground behind, cannon lying forward under the belly
    (stifle and hock both deeply flexed, as the reciprocal apparatus requires)."""
    pose = {"hind_delta": -22.0}
    for leg, dx in (("fn", 0.0), ("ff", -3.0)):
        pose[leg + "_x"], pose[leg + "_y"] = -17.0 + dx, -2.4      # the turned hoof's toe rests on the ground
        pose[leg + "_pas"] = 176.0
        pose[leg + "_hum"] = 150.0
    for leg, dx in (("hn", 0.0), ("hf", -4.0)):
        pose[leg + "_x"], pose[leg + "_y"] = 17.0 + dx, -2.2
        pose[leg + "_pas"] = 6.0
    return pose


# --------------------------------------------------------------------------
# Marten
# --------------------------------------------------------------------------
# Landmarks in the chest / hip pieces' own space (papercut_art: chest centre
# 16.5 units above the ground).
MARTEN_SHOULDER = (8.0, 1.0)       # in the chest piece
MARTEN_HIP = (-24.0, 0.0)          # in the hip piece

MF = {"humerus": 7.5, "forearm": 7.0, "foot": 4.4}
MH = {"femur": 8.5, "tibia": 9.0, "foot": 6.4, "toes": 2.6}
MARTEN_LEGS = ("fn", "ff", "hn", "hf")


def marten_fore(shoulder, ball, foot_deg=12.0):
    """Shoulder, elbow, wrist, ball of the foot and toe tip (unit space).
    ``foot_deg`` is the forefoot direction from wrist to ball (small = flat)."""
    shoulder = np.asarray(shoulder, float)
    ball = np.asarray(ball, float)
    wrist = ball - MF["foot"] * _dir(foot_deg)
    elbow = ik2(shoulder, wrist, MF["humerus"], MF["forearm"], -1)
    toe = ball + 1.8 * _dir(foot_deg * 0.4)
    return {"shoulder": shoulder, "elbow": elbow, "wrist": wrist, "ball": ball, "toe": toe}


def marten_hind(hip, ball, meta_deg=24.0):
    """Hip, knee, heel, ball and toe tip; ``meta_deg`` is the hind-foot slope
    from heel to ball (0 = flat, as when sitting; ~25 when moving)."""
    hip = np.asarray(hip, float)
    ball = np.asarray(ball, float)
    heel = ball - MH["foot"] * _dir(meta_deg)
    knee = ik2(hip, heel, MH["femur"], MH["tibia"], +1)
    toe = ball + MH["toes"] * _dir(meta_deg * 0.3)
    return {"hip": hip, "knee": knee, "heel": heel, "ball": ball, "toe": toe}


MARTEN_FORE_X = 2.0
MARTEN_HIND_X = 4.0


def marten_stand_legs():
    pose = {}
    for leg, dx in (("fn", 1.0), ("ff", -1.0), ("hn", 1.0), ("hf", -1.0)):
        front = leg[0] == "f"
        pose[leg + "_x"] = (MARTEN_FORE_X if front else MARTEN_HIND_X) + dx
        pose[leg + "_y"] = 0.0
        pose[leg + "_ft"] = 12.0 if front else 24.0
    return pose


def marten_bound_legs(phase):
    """Half-bound (the gait Mustelinae actually use): the two fore feet reach
    out and land one just after the other, the body and back arch to gather
    the hind feet up level with the fore feet's landing spot, then both hind
    feet plant together and drive the body into a long stretched flight phase
    before the fore feet reach out again.  Returns the spine arch too
    (+1 fully gathered, -1 fully stretched) so the body/neck/tail can follow it.

    Reach is generous (real martens cover several times their body length per
    bound): the hind feet travel from well behind the body to in front of
    where the fore feet just landed, and lift well clear of the ground, so the
    silhouette reads unmistakably as a bound and not a trot or a shuffle."""
    pose = {}
    for leg, off, duty, reach, back, lift in (
        ("fn", 0.00, 0.30, 15.0, -11.0, 7.0),
        ("ff", 0.07, 0.30, 12.0, -14.0, 7.5),
        ("hn", 0.52, 0.26, 20.0, -16.0, 11.0),
        ("hf", 0.58, 0.26, 17.0, -19.0, 11.5),
    ):
        front = leg[0] == "f"
        u = (phase - off) % 1.0
        if u < duty:                                            # stance: foot plants, body drives over/past it
            q = u / duty
            e = q * q * (3 - 2 * q)
            x = reach - (reach - back) * e
            y = 0.0
            ft = (12.0 if front else 26.0) + 20.0 * e            # rolls off the toes
        else:                                                    # flight: swung far forward and lifted clear
            q = (u - duty) / (1 - duty)
            e = q * q * (3 - 2 * q)
            x = back + (reach - back) * e
            y = -lift * math.sin(math.pi * q) ** 0.8
            ft = (12.0 if front else 26.0) + (100.0 if front else 85.0) * math.sin(math.pi * q)
        pose[leg + "_x"] = (MARTEN_FORE_X if front else MARTEN_HIND_X) + x
        pose[leg + "_y"] = y
        pose[leg + "_ft"] = ft
    # the back is most gathered (arch = +1) as the hind feet swing under and
    # past the fore feet, most stretched (arch = -1) during flight after the
    # hind feet push off, matching the footfall timing above
    arch = math.cos(2 * math.pi * (phase - 0.33))
    return pose, arch


def marten_tuck_legs(front_dx=3.0, hind_dx=8.0, spread=1.0):
    """Lying down: feet drawn in under the body, soles flat."""
    pose = {}
    for leg, dx in (("fn", 1.0), ("ff", -1.5), ("hn", 1.0), ("hf", -2.0)):
        front = leg[0] == "f"
        pose[leg + "_x"] = (front_dx if front else hind_dx) + dx * spread
        pose[leg + "_y"] = 0.0
        pose[leg + "_ft"] = 4.0 if front else 2.0
    return pose
