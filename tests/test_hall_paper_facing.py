# -*- coding: utf-8 -*-
"""v3.1: fixed XY paper edge faces screen in the default virtual camera.

A camera-only UX change. World Bx/By/Bz and the fixed reference coordinates
remain invariant, and free-orbit is still supported.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'studio'))
from hall_axis_synthesis import brush_reference_geometry, project_ortho
from hall_direction_field import DirectionSnapshot
from hall_flux_interference import (
    DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG,
    build_flux_interference, flux_scene_primitives,
)


def fixture():
    t = np.linspace(0, 1, 40)
    xyz = np.column_stack((.15+.02*t, -.1+.01*np.sin(t*2), .08+.01*t))
    lengths = np.linalg.norm(xyz, axis=1)
    directions = xyz / lengths[:, None]
    snap=DirectionSnapshot('ready', 'synthetic', len(xyz), directions, lengths,
                           directions[-1], None, None, None, None)
    return xyz, build_flux_interference(snap)


def default_sheet():
    paper=brush_reference_geometry()['paper']
    xy,depth=project_ortho(paper, DEFAULT_PAPER_YAW_DEG,
                            DEFAULT_PAPER_PITCH_DEG,
                            center=(0., 0.), radius=250.)
    return xy, depth


def test_default_azimuth_makes_paper_front_edge_exactly_horizontal():
    xy, _ = default_sheet()
    # The world -Y edge corresponds to paper corners 0->1.
    assert abs(xy[1,1] - xy[0,1]) < 1e-10
    assert xy[1,0] > xy[0,0]
    assert abs(xy[2,1] - xy[3,1]) < 1e-10
    assert abs(xy[1,0] - xy[0,0]) > 100.


def test_near_edge_is_lower_and_closer_than_far_edge():
    xy, depth=default_sheet()
    assert np.mean(xy[:2,1]) > np.mean(xy[2:,1]) + 45.
    assert np.mean(depth[:2]) > np.mean(depth[2:])
    # An oblique view gives the sheet a visible depth; it is not edge-on.
    assert abs(xy[0,1] - xy[3,1]) > 40.


def test_world_positive_x_is_right_y_recedes_and_z_is_up():
    pts=np.array([[0.,0.,-.49],[.1,0.,-.49],[0.,.1,-.49],
                  [0.,0.,-.39]])
    xy,_=project_ortho(pts,DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG,
                       center=(0.,0.),radius=250.)
    assert xy[1,0]>xy[0,0]  # +X to viewer's right
    assert xy[2,1]<xy[0,1]  # +Y into paper, upward on screen
    assert xy[3,1]<xy[0,1]  # +Z along brush, upward on screen


def test_scene_has_orthographic_front_rim_and_projected_direction_anchors():
    _,model=fixture()
    sc=flux_scene_primitives(model)
    front=[p for p in sc['scene'] if p['tag']=='paper-front-rim']
    assert len(front)==1
    rim=front[0]
    assert np.isclose(rim['xy'][0,1],rim['xy'][1,1])
    assert rim['rgba'][3]>=230
    assert np.allclose(rim['xyz'],sc['reference']['paper'][:2])
    anchors=sc['paper_orientation']
    assert anchors['default_aligned']
    assert anchors['front_side_world']=='-Y'
    assert len(anchors['anchors_xy'])==4


def test_dragged_camera_is_free_but_reference_never_rotates_in_world():
    raw,model=fixture()
    a=flux_scene_primitives(model)
    b=flux_scene_primitives(model,yaw_deg=30.,pitch_deg=40.)
    assert not b['paper_orientation']['default_aligned']
    assert np.array_equal(a['reference']['paper'],b['reference']['paper'])
    assert np.array_equal(a['reference']['shaft'],b['reference']['shaft'])
    assert np.allclose(raw,model.xyz_mT,atol=1e-15,rtol=0)
    assert not np.array_equal(a['paper_orientation']['anchors_xy'],
                              b['paper_orientation']['anchors_xy'])


def test_disable_reference_removes_paper_without_affecting_field():
    _,model=fixture()
    scene=flux_scene_primitives(model,show_brush=False)
    assert scene['paper_orientation'] is None
    assert scene['reference'] is None
    assert not [c for c in scene['scene'] if c['tag']=='paper-front-rim']
    assert [c for c in scene['scene'] if c['tag']=='trend-spine']


def test_depth_dimming_remains_for_magnetic_streams():
    _,model=fixture()
    sc=flux_scene_primitives(model)
    axes=[s for s in sc['scene'] if s['tag'].startswith('axis-bundle-')]
    assert axes
    assert any(s['back'] for s in axes)
    assert any(not s['back'] for s in axes)
