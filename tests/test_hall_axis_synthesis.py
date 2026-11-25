# -*- coding: utf-8 -*-
"""Scientific and visual contracts for component-preserving 3D synthesis.

No Qt, image model or live hardware is required.
"""
from __future__ import annotations
import importlib.util
from pathlib import Path
import sys
import numpy as np

STUDIO=Path(__file__).resolve().parents[1]/'studio'
sys.path.insert(0,str(STUDIO))
import hall_direction_field as d
import hall_axis_synthesis as a


def _snap(values):
    arr=np.asarray(values,float).reshape(-1,3)
    mags=np.linalg.norm(arr,axis=1)
    dirs=arr/mags[:,None]
    mu=d.unit(np.mean(dirs,axis=0))
    return d.DirectionSnapshot('ready','test synthetic',len(arr),dirs,mags,
        dirs[-1],mu,float(np.mean(mags)),
        float(np.mean(d.angular_distance_deg(dirs,mu))),
        float(np.linalg.norm(np.mean(dirs,axis=0))))


def _example(n=25):
    t=np.linspace(0,1,n)
    return np.stack((.041+.008*t,-.014+.005*np.sin(t*3.2),
                     .027+.006*np.cos(t*3.3)),axis=1)


def test_measurement_axes_not_normalized_independently():
    values=_example()
    geo=a.build_axis_synthesis(_snap(values),scale_mT=.1)
    assert np.allclose(geo.xyz_mT,values,rtol=0,atol=1e-12)
    assert np.allclose(geo.stage_xyz[:,1,0],values[:,0]/geo.scale_mT)
    assert np.allclose(geo.stage_xyz[:,2,1],values[:,1]/geo.scale_mT)
    assert np.allclose(geo.stage_xyz[:,3,2],values[:,2]/geo.scale_mT)
    assert geo.scale_mT==.1


def test_head_to_tail_synthesis_exact_for_signed_vectors():
    arr=np.tile([.04,-.03,.02],(9,1))
    m=a.build_axis_synthesis(_snap(arr),scale_mT=.09)
    steps=np.diff(m.stage_xyz,axis=1)
    for k in range(3):
        assert np.allclose(steps[:,k,k],arr[:,k]/.09)
        other=[i for i in range(3) if i!=k]
        assert np.all(steps[:,k,other]==0)
    assert np.allclose(m.stage_xyz[:,-1],arr/.09)
    assert np.allclose(m.independent_xyz[:,0,1:],0)
    assert np.allclose(m.independent_xyz[:,1,[0,2]],0)
    assert np.allclose(m.independent_xyz[:,2,:2],0)


def test_common_scale_preserves_relative_amplitude():
    base=np.array([.04,-.015,.025])
    vals=np.concatenate((np.repeat(base[None,:],9,axis=0),
                         np.repeat((base*1.7)[None,:],9,axis=0)))
    model=a.build_axis_synthesis(_snap(vals))
    lengths=np.linalg.norm(model.stage_xyz[:,-1],axis=1)
    assert abs(lengths[-1]/lengths[0]-1.7)<1e-12
    # Old model normalizes each sample to the same radius; this one does not.


def test_large_jump_does_not_join_temporal_tracks():
    vals=np.repeat(np.array([[.04,-.02,.01]]),10,axis=0)
    vals=np.concatenate((vals,-vals),axis=0)
    m=a.build_axis_synthesis(_snap(vals))
    assert not m.can_connect[9]
    scene=a.scene_primitives(m)
    assert not any(p['tag']=='temporal-tip-3' and
       np.linalg.norm(p['xyz'][1]-p['xyz'][0])>.5 for p in scene['scene'])


def test_fixed_brush_paper_stays_orthogonal_to_axis():
    ref=a.brush_reference_geometry()
    assert np.allclose(ref['shaft'][0,:2],[0,0])
    assert np.allclose(ref['shaft'][1,:2],[0,0])
    assert np.allclose(np.diff(ref['paper'][:,2]),0)
    assert np.allclose(ref['paper_normal'],[0,0,1])
    # Paper is rendered using an orthographic projection (parallel edges stay parallel).
    xy,depth=a.project_ortho(ref['paper'],-35,28,center=(350,240),radius=220)
    assert np.allclose(xy[1]-xy[0],-(xy[3]-xy[2]))
    assert np.allclose(xy[2]-xy[1],-(xy[0]-xy[3]))
    assert not np.allclose(xy[0],xy[1])


def test_stationary_reference_independent_of_measured_B():
    samples=_example(9)
    a1=a.scene_primitives(a.build_axis_synthesis(_snap(samples)))
    a2=a.scene_primitives(a.build_axis_synthesis(_snap(-samples)))
    def extract(s):
        return [(e['tag'],e['xy']) for e in s['scene']
                if e['tag'].startswith(('paper','brush'))]
    x1=extract(a1);x2=extract(a2)
    assert len(x1)==len(x2)>12
    for (tag1,v1),(tag2,v2) in zip(x1,x2):
        assert tag1==tag2
        assert np.allclose(v1,v2)


def test_depth_split_front_back_crosses_exactly_at_zero():
    cam=a._cached_camera(-35,28)[2]
    parts=a.split_front_back(-cam*.8,cam*.4,cam)
    assert len(parts)==2
    assert parts[0][2] is False and parts[1][2] is True
    assert abs(np.dot(parts[0][1],cam))<1e-12
    assert np.allclose(parts[0][1],parts[1][0])
    assert len(a.split_front_back(cam*.7,cam*.4,cam))==1


def test_back_pixels_are_darker_and_more_transparent():
    back=a.depth_color((91,232,204),200,False)
    front=a.depth_color((91,232,204),200,True)
    assert all(x<y for x,y in zip(back,front))
    cam=a._cached_camera(-35,28)[2]
    dat=a.build_axis_synthesis(_snap(np.repeat((-cam*.06)[None,:],8,axis=0)))
    scene=a.scene_primitives(dat)
    back_lines=[p for p in scene['scene'] if p['back'] and p['tag']=='latest-component-0']
    assert back_lines # back data must remain drawn, only dimmed
    assert all(p['rgba'][3]<120 for p in back_lines)


def test_rotating_camera_recomputes_backside_not_data():
    m=a.build_axis_synthesis(_snap(_example()))
    v1=a.scene_primitives(m,yaw_deg=-35,pitch_deg=28)
    v2=a.scene_primitives(m,yaw_deg=145,pitch_deg=-28)
    assert np.allclose(m.xyz_mT,_example(),atol=1e-14)
    tags=('stage-x','stage-y','stage-z','temporal-tip-3')
    a1=sum(p['back'] for p in v1['scene'] if p['tag'] in tags)
    a2=sum(p['back'] for p in v2['scene'] if p['tag'] in tags)
    assert a1!=a2
    assert not np.allclose(v1['reference']['paper'],np.zeros((4,3)))


def test_blocked_history_keeps_only_reference_not_fake_field():
    snap=d.DirectionHistory().snapshot()
    m=a.build_axis_synthesis(snap)
    scene=a.scene_primitives(m)
    assert not m.valid and len(m.xyz_mT)==0
    assert not any(p['tag'].startswith(('stage-', 'temporal-tip-', 'latest-'))
                   for p in scene['scene'])
    assert any(p['tag']=='brush-wood' for p in scene['scene'])
    assert any(p['tag']=='paper' for p in scene['scene'])
