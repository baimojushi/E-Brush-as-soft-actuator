"""Limb anatomy and gaits of the goat and the marten (numpy only, no Qt)."""
from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import anatomy as N  # noqa: E402

STAND = 69.0                                     # torso centre above the ground (papercut_art.GOAT_STAND)


def _ang(v):
    return math.degrees(math.atan2(v[1], v[0]))


def _goat(legs, drop=0.0):
    s = np.array(N.GOAT_SHOULDER) + [0, -STAND + drop]
    h = np.array(N.GOAT_HIP) + [0, -STAND + drop]
    fore = N.goat_fore(s, [s[0] + legs["fn_x"], legs["fn_y"]], legs["fn_hum"], legs["fn_pas"])
    hind = N.goat_hind(h, [h[0] + legs["hn_x"], legs["hn_y"]], legs["hn_pas"], legs["hind_delta"])
    return fore, hind


def _side(a, b, p):
    """> 0 when p lies ahead (+x side) of the line a->b for a downward line."""
    d, q = b - a, p - a
    return d[1] * q[0] - d[0] * q[1]


def test_standing_goat_has_ruminant_proportions():
    fore, hind = _goat(N.goat_stand_legs())
    assert 80 < _ang(fore["carpus"] - fore["elbow"]) < 95             # forearm near vertical
    assert 85 < _ang(fore["fetlock"] - fore["carpus"]) < 100           # fore cannon near vertical
    assert 60 < _ang(hind["stifle"] - hind["hip"]) < 80                # femur down and forward
    assert 115 < _ang(hind["hock"] - hind["stifle"]) < 135             # tibia down and back
    assert 85 < _ang(hind["fetlock"] - hind["hock"]) < 100             # hind cannon near vertical
    assert abs(hind["hock"][0] - N.GOAT_PIN[0]) < 6                    # pin bone over the hock
    assert 40 < -fore["elbow"][1] < 60 and 22 < -hind["hock"][1] < 36  # elbow at the chest floor, hock about 1/3


def test_carpus_juts_forward_and_hock_back_when_flexed():
    legs = N.goat_walk_legs(0.25 + 0.64 + 0.18)                       # near fore in mid swing
    fore, _ = _goat(legs)
    assert _side(fore["elbow"], fore["fetlock"], fore["carpus"]) > 0
    _, hind = _goat(N.goat_walk_legs(0.64 + 0.18))                    # near hind in mid swing
    assert _side(hind["hip"], hind["fetlock"], hind["stifle"]) > 0
    assert _side(hind["stifle"], hind["fetlock"], hind["hock"]) < 0
    assert hind["point"][0] < hind["hock"][0]                          # calcaneus behind the hock


def test_stifle_and_hock_flex_together():
    h = np.array(N.GOAT_HIP) + [0, -STAND]

    def interior(a, j, b):
        u, v = a - j, b - j
        return math.degrees(math.acos(float(np.dot(u, v) / np.linalg.norm(u) / np.linalg.norm(v))))

    st, hk = [], []
    for lift in (0.0, 6.0, 12.0):                                      # shorten the limb step by step
        j = N.goat_hind(h, [h[0] + N.GOAT_HIND_X, -lift])
        st.append(interior(j["hip"], j["stifle"], j["hock"]))
        hk.append(interior(j["stifle"], j["hock"], j["fetlock"]))
    assert st[0] > st[1] > st[2] and hk[0] > hk[1] > hk[2]             # both flex together


def test_walk_is_a_lateral_sequence_with_planted_hooves():
    touchdown = {}
    prev = N.goat_walk_legs(0.0)
    for k in range(1, 480):
        ph = 0.01 + k / 400
        cur = N.goat_walk_legs(ph)
        for leg in N.GOAT_LEGS:
            if prev[leg + "_y"] < -1e-6 and cur[leg + "_y"] == 0.0 and leg not in touchdown:
                touchdown[leg] = ph
        prev = cur
    order = sorted(touchdown, key=touchdown.get)
    i = order.index("hn")
    assert order[i:] + order[:i] == ["hn", "fn", "hf", "ff"]
    a, b = N.goat_walk_legs(0.10), N.goat_walk_legs(0.20)               # near hind planted in both
    assert a["hn_y"] == b["hn_y"] == 0.0
    assert abs((a["hn_x"] - b["hn_x"]) - N.GOAT_STRIDE * 0.10) < 1e-6  # moves back at the ground's speed


def test_recumbent_goat_folds_its_legs_on_the_ground():
    fore, hind = _goat(N.goat_lie_legs(), drop=42.0)
    for joints in (fore, hind):
        assert joints["hoof"][:, 1].max() < 1.0 and joints["hoof"][:, 1].max() > -3.0
    assert fore["carpus"][0] > fore["elbow"][0] + 10                   # carpus folded under the brisket
    assert fore["fetlock"][0] < fore["carpus"][0] - 10                 # cannon folded back
    assert hind["hock"][0] < hind["stifle"][0] - 15                    # hock behind, on the ground
    assert -hind["hock"][1] < 10


def test_marten_elbow_back_knee_forward_and_flat_feet_when_sitting():
    f = N.marten_fore([0.0, -15.0], [2.0, 0.0])
    assert f["elbow"][0] < 0.0
    h = N.marten_hind([0.0, -15.0], [4.0, 0.0], 24.0)
    assert _side(h["hip"], h["heel"], h["knee"]) > 0
    sit = N.marten_hind([0.0, -6.0], [5.0, 0.0], 2.0)
    assert abs(sit["heel"][1] - sit["ball"][1]) < 0.5                  # plantigrade on its haunches


def test_marten_bound_lands_fore_feet_then_hind_feet_with_the_back_arched():
    # fore feet land first (phase ~0), hind feet land later in the cycle,
    # closely spaced, the way a real half-bound works
    fore_touchdown = next(ph for ph in (i / 400 for i in range(400))
                          if N.marten_bound_legs(ph)[0]["fn_y"] == 0.0)
    hind_touchdown = next(ph for ph in (i / 400 for i in range(400))
                          if N.marten_bound_legs(ph)[0]["hn_y"] == 0.0)
    assert fore_touchdown < hind_touchdown < fore_touchdown + 0.6   # hind lands well after fore, same cycle

    # the spine does real work in this gait, not just the legs: the back is
    # at its most gathered just BEFORE the hind feet plant (they swing up
    # under a coiled loin and land), and is stretching out again by the time
    # the fore feet take the weight
    arches = [(i / 200, N.marten_bound_legs(i / 200)[1]) for i in range(200)]
    peak_phase = max(arches, key=lambda kv: kv[1])[0]
    lead = (hind_touchdown - peak_phase) % 1.0
    assert 0.0 < lead < 0.30, (peak_phase, hind_touchdown)
    assert N.marten_bound_legs(fore_touchdown)[1] < 0.0

    # across a full cycle the arch actually swings through both extremes
    values = [a for _ph, a in arches]
    assert max(values) > 0.95 and min(values) < -0.95


def test_unreachable_target_straightens_the_chain():
    j = N.ik2([0.0, 0.0], [0.0, 100.0], 10.0, 10.0, 1)
    assert np.allclose(j, [0.0, 10.0], atol=1e-2)
