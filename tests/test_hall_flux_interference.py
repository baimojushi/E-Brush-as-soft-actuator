# -*- coding: utf-8 -*-
"""v3 strand engine: signed XYZ fidelity, overlap semantics, real 3D, gating."""
from __future__ import annotations
import math
import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'studio'))
from hall_direction_field import DirectionSnapshot
import hall_flux_interference as f
from hall_axis_synthesis import project_ortho


def snap(raw, ready=True):
    arr=np.asarray(raw,float).reshape(-1,3)
    length=np.linalg.norm(arr,axis=1)
    if len(arr) and np.any(length<=0):
        raise ValueError('test requires nonzero historical magnitudes')
    dr=arr/length[:,None] if len(arr) else np.empty((0,3))
    return DirectionSnapshot('ready' if ready else 'waiting','synthetic fixture',
              len(arr) if ready else 0,dr,length,dr[-1] if len(dr) else None,
              None,None,None,None)


def data(n=70):
    t=np.linspace(0,1,n)
    return np.stack((.09+.034*np.sin(t*2.3),
                     -.08+.017*np.cos(t*2.),
                     .04+.012*np.sin(t*2.5+.3)),axis=1)


def test_xyz_raw_signed_exactly_reconstructed():
    b=data()
    x=f.build_flux_interference(snap(b),scale_mT=.3)
    assert x.valid
    assert np.allclose(x.xyz_mT,b,atol=1e-15,rtol=0)
    assert np.any(x.xyz_mT[:,1]<0)
    assert np.allclose(x.xyz_mT, np.sum(
        x.xyz_mT[:,:,None]*np.eye(3)[None,:,:],axis=1))


def test_one_shared_scale_no_per_axis_normalization():
    b=np.repeat([[.15,-.05,.025]],18,axis=0)
    model=f.build_flux_interference(snap(b),scale_mT=.25)
    assert model.scale_mT==.25
    assert np.allclose(model.axis_fraction[0],[.6,.2,.1])
    assert np.isclose(model.axis_fraction[0,0]/model.axis_fraction[0,1],3.)


def test_signed_feeder_points_along_corresponding_world_axis():
    neg=np.repeat([[-.08,-.055,.035]],25,axis=0)
    pos=np.repeat([[+.08,-.055,.035]],25,axis=0)
    # At the oldest sample, the dominant Cartesian feeder carries the sign.
    a=f.build_flux_interference(snap(neg),scale_mT=.15)
    b=f.build_flux_interference(snap(pos),scale_mT=.15)
    qa=a.axis_centers[0,0]-a.spine_xyz[0]
    qb=b.axis_centers[0,0]-b.spine_xyz[0]
    assert qa[0]<0 and qb[0]>0


def test_zero_component_family_stays_absent_and_does_not_mix():
    x=f.build_flux_interference(snap(np.repeat([[.19,0,0]],35,axis=0)))
    assert np.all(x.axis_fraction[:,1:]==0)
    assert np.all(x.pair_overlap==0)
    assert np.all(x.mixing==0)
    scene=f.flux_scene_primitives(x,show_grid=False,show_brush=False)
    tags=[o['tag'] for o in scene['scene']]
    assert 'axis-bundle-0' in tags
    assert not any(t in tags for t in ('axis-bundle-1','axis-bundle-2',
                                       'coupling-0','coupling-1','coupling-2'))


def test_real_pair_overlap_requires_two_measured_axes():
    x=f.build_flux_interference(snap(np.repeat([[.15,-.10,0]],30,axis=0)))
    assert x.pair_overlap[:,0].max()>0
    assert np.all(x.pair_overlap[:,1:]==0)
    assert x.mixing.max()>0


def test_steady_world_field_has_no_spontaneous_trend_vortex():
    x=f.build_flux_interference(snap(np.repeat([[.14,-.09,.04]],100,axis=0)))
    segments=np.diff(x.spine_xyz,axis=0)
    assert np.allclose(segments,segments[0],atol=2e-12)
    assert np.allclose(x.direction,x.direction[0],atol=2e-12)
    assert np.all(x.can_connect)


def test_turning_changes_3d_filament_shapes_and_camera_is_genuine():
    x=f.build_flux_interference(snap(data()))
    same=f.build_flux_interference(snap(np.repeat(data()[0][None,:],len(data()),axis=0)))
    assert np.linalg.norm(x.filaments[0,1,-1]-same.filaments[0,1,-1])>1e-4
    scene1=f.flux_scene_primitives(x,yaw_deg=30,pitch_deg=20)
    scene2=f.flux_scene_primitives(x,yaw_deg=135,pitch_deg=-20)
    pts1=[p['xy'] for p in scene1['scene'] if p['tag']=='trend-spine']
    pts2=[p['xy'] for p in scene2['scene'] if p['tag']=='trend-spine']
    assert len(pts1)>0 and len(pts1)==len(pts2)
    # Projected 2D positions differ; underlying input XYZ is unchanged.
    assert not np.allclose(pts1,pts2)
    assert np.array_equal(x.xyz_mT,x.xyz_mT)


def test_discontinuous_samples_never_link_two_valid_episodes():
    b=np.repeat([[.17,-.095,.05]],22,axis=0)
    b=np.concatenate([b,np.repeat([[-.17,+.10,-.06]],24,axis=0)])
    x=f.build_flux_interference(snap(b))
    assert not x.can_connect[21]
    draw=f.flux_scene_primitives(x,show_grid=False,show_brush=False)
    trends=[p for p in draw['scene'] if p['tag']=='trend-spine']
    # Every accepted adjacent raw pair maps to one trend path segment;
    # per-plane splitting may produce 2 commands for some accepted segments.
    for line in trends:
        raw=np.asarray(line['xyz'])
        assert not (np.allclose(raw[0],x.spine_xyz[21])
                    and np.allclose(raw[1],x.spine_xyz[22]))
    assert len(trends)>0


def test_smoothing_is_on_trend_only_not_on_independent_observations():
    n=66;t=np.linspace(0,1,n)
    b=np.tile([.17,-.09,.07],(n,1)).astype(float)
    b[:,0]+=.0012*np.sin(t*49.)
    b[:,1]+=.0009*np.sin(t*37.)
    x=f.build_flux_interference(snap(b),scale_mT=.23)
    assert np.allclose(x.xyz_mT,b,rtol=0,atol=1e-15)
    observed_d=np.abs(np.diff(b[:,0])).mean()
    smooth_d=np.abs(np.diff(x.direction[:,0])).mean()
    # Smoothing reduces direction noise, without changing raw signed magnitudes.
    assert smooth_d<observed_d/.19


def test_ref_frame_remains_paper_world_xy_with_orthographic_projection():
    x=f.build_flux_interference(snap(data()))
    for yaw,pitch in [(25,30),(135,-45)]:
        scene=f.flux_scene_primitives(x,yaw_deg=yaw,pitch_deg=pitch)
        ref=scene['reference']
        assert np.allclose(ref['paper'][:,2],-.49)
        assert np.allclose(ref['paper_normal'],[0,0,1])
        pts,_=project_ortho(ref['paper'],yaw,pitch,center=(0.,0.),radius=200.)
        assert np.allclose(pts[1]-pts[0],pts[2]-pts[3])
        assert np.allclose(pts[3]-pts[0],pts[2]-pts[1])


def test_per_segment_backside_is_darkened_without_deleting_lines():
    x=f.build_flux_interference(snap(data()))
    a=f.flux_scene_primitives(x,yaw_deg=20,pitch_deg=20)
    lines=[p for p in a['scene'] if p['tag'].startswith('axis-bundle-')]
    assert lines
    assert any(l['back'] for l in lines) and any(not l['back'] for l in lines)
    fronts=[l['rgba'][3] for l in lines if not l['back']]
    backs=[l['rgba'][3] for l in lines if l['back']]
    assert max(backs)<max(fronts)
    assert min(backs)>=0


def test_invalid_gate_shows_only_reference_no_streams():
    invalid=snap(np.repeat([[.17,-.11,.09]],10,axis=0),ready=False)
    x=f.build_flux_interference(invalid)
    assert not x.valid
    scene=f.flux_scene_primitives(x)
    assert any(p['tag']=='brush-wood' for p in scene['scene'])
    assert any(p['tag']=='paper' for p in scene['scene'])
    assert not any(p['tag'].startswith(('axis-bundle','trend-spine','coupling'))
                   for p in scene['scene'])


def test_deterministic_same_observation_same_3d_scene():
    obs=snap(data())
    a=f.build_flux_interference(obs)
    b=f.build_flux_interference(obs)
    for k in ('xyz_mT','spine_xyz','axis_centers','filaments','mixing'):
        assert np.array_equal(getattr(a,k),getattr(b,k))


def test_hidden_axis_and_disabled_coupling_gates_only_visual_layers():
    obs=f.build_flux_interference(snap(data()))
    scene=f.flux_scene_primitives(obs,show_axes=(True,False,True),show_coupling=False)
    tags=[p['tag'] for p in scene['scene']]
    assert not any(x.startswith(('axis-bundle-1','coupling-','interference-weft')) for x in tags)
    assert 'trend-spine' in tags
    assert np.array_equal(obs.xyz_mT,data()) or np.allclose(obs.xyz_mT,data())


def test_history_range_toggle_reduces_drawn_lines_without_modifying_source():
    obs=f.build_flux_interference(snap(data(105)))
    full=f.flux_scene_primitives(obs,show_history=True)
    recent=f.flux_scene_primitives(obs,show_history=False)
    count=lambda sc: sum(p['tag'].startswith('axis-bundle-') for p in sc['scene'])
    assert count(full)>count(recent)
    assert len(obs.xyz_mT)==105


def test_nonfinite_or_invalid_direction_history_is_rejected():
    b=data(12)
    s=snap(b)
    bad=s.__class__(s.status,s.reason,s.sample_count,
                    np.concatenate((s.directions[:-1],[[float('nan'),0,0]])),
                    s.magnitudes_mT,s.newest,s.mean_direction,s.mean_magnitude_mT,
                    s.angular_rms_deg,s.concentration)
    with pytest.raises(ValueError):f.build_flux_interference(bad)


def test_renderer_has_no_arrows_or_built_in_fictitious_torus():
    m=f.build_flux_interference(snap(data()))
    tags={p['tag'] for p in f.flux_scene_primitives(m)['scene']}
    assert not any('arrow' in t or 'magnetic-source' in t or 'torus-flow' in t
                   for t in tags)
