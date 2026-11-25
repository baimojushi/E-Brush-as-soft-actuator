# -*- coding: utf-8 -*-
"""Regression tests for the actual widget source and camera/legend contract.

These tests are intentionally Qt-independent, since the original v3.1 bug
was only in paintEvent() and escaped pure geometric projection tests.
"""
from __future__ import annotations
import ast
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'studio'))
from hall_flux_interference import (
    AXIS_LEGEND_ITEMS, AXIS_COLORS,
    DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG,
    flux_scene_primitives, build_flux_interference,
)
from hall_axis_synthesis import brush_reference_geometry, project_ortho
from hall_direction_field import DirectionSnapshot


def test_three_legend_entries_have_axis_colors_not_camera_angles():
    assert len(AXIS_LEGEND_ITEMS) == 3
    assert tuple(n for n,_ in AXIS_LEGEND_ITEMS) == ('X  Bx','Y  By','Z  Bz')
    for (_,color), expected in zip(AXIS_LEGEND_ITEMS, AXIS_COLORS):
        assert color == expected
        assert len(color) == 3
        assert all(type(x) is int and 0 <= x <= 255 for x in color)


def test_paint_legend_iterates_only_over_legend_data():
    source=(ROOT/'studio'/'hall_direction_widget.py').read_text(encoding='utf-8')
    tree=ast.parse(source)
    loops=[n for n in ast.walk(tree) if isinstance(n,ast.For)
           and isinstance(n.iter,ast.Call)
           and isinstance(n.iter.func,ast.Name)
           and n.iter.func.id=='enumerate'
           and any(isinstance(arg,ast.Name) and arg.id=='AXIS_LEGEND_ITEMS'
                   for arg in n.iter.args)]
    assert len(loops)==1, 'paintEvent legend must consume the prevalidated list'
    # Don't silently regress to zip(labels, colors, float_yaw, float_pitch).
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='zip':
            assert not any(isinstance(a,ast.Name) and a.id.startswith('DEFAULT_PAPER_')
                           for a in n.args)


def test_camera_default_is_screen_facing_without_transforming_xyz_data():
    paper=brush_reference_geometry()['paper']
    xy,z=project_ortho(paper,DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG,
                       center=(0.,0.),radius=250.)
    assert np.isclose(xy[0,1],xy[1,1],atol=1e-10)
    assert xy[1,0]>xy[0,0]  # +X: screen right
    assert np.mean(xy[:2,1])>np.mean(xy[2:,1])  # -Y side: near / below
    assert np.mean(z[:2])>np.mean(z[2:])  # -Y side: camera-facing
    assert abs(xy[0,1]-xy[3,1])>40  # square has visible screen depth


def test_stream_data_identical_under_different_view_cameras():
    t=np.linspace(0.,1.,36)
    b=np.column_stack((.15+.03*t,-.12+.02*t,.08+.01*np.sin(t*3)))
    norms=np.linalg.norm(b,axis=1)
    unit=b/norms[:,None]
    snap=DirectionSnapshot('ready','synthetic',len(b),unit,norms,
                           unit[-1],None,None,None,None)
    model=build_flux_interference(snap)
    a=flux_scene_primitives(model)
    c=flux_scene_primitives(model,yaw_deg=12,pitch_deg=24)
    assert np.allclose(model.xyz_mT,b,rtol=0,atol=1e-15)
    assert np.array_equal(a['reference']['paper'],c['reference']['paper'])
    assert np.array_equal(a['reference']['shaft'],c['reference']['shaft'])
    assert np.array_equal(a['latest_mT'],c['latest_mT'])
    assert a['paper_orientation']['default_aligned']
    assert not c['paper_orientation']['default_aligned']
