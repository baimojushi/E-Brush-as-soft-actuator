# -*- coding: utf-8 -*-
"""v7 acceptance: visible measured-axis inlet + faithfully preserved v3.1 body.

Synthetic single-point triaxial Hall world history; geometry is a *visual
encoding*, never measured spatial flux or Maxwell B(x,y,z).  The key v6
failure to prevent is an accurate hidden CENTER tangent with unchanged
SCREEN pixels and unconstrained individual strand directions.
"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'studio'))
sys.path.insert(0,str(ROOT/'tools'))
from hall_direction_field import DirectionSnapshot
from hall_flux_interference import (build_flux_interference,
          flux_scene_primitives,DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG)
from hall_axis_synthesis import project_ortho
from preview_flux_interference import demo, background, layer_image


def snap(b):
    b=np.asarray(b,dtype=float)
    m=np.linalg.norm(b,axis=1)
    assert np.all(m>1e-9)
    d=b/m[:,None]
    return DirectionSnapshot('ready','synthetic',len(b),d,m,d[-1],
                              None,None,None,None)


def visual_scene(model, *, w=960,h=700):
    sc=flux_scene_primitives(model,
        yaw_deg=DEFAULT_PAPER_YAW_DEG,
        pitch_deg=DEFAULT_PAPER_PITCH_DEG,
        center=(w/2.,h/2.-7.),radius=270.)
    canvas=background(w,h)
    glow,sharp=layer_image(canvas.size,sc)
    canvas.alpha_composite(glow)
    canvas.alpha_composite(sharp)
    return np.asarray(canvas.convert('RGB'),dtype=np.int16)

@pytest.mark.parametrize('name',['stable','turn','intertwine'])
def test_main_v31_shape_is_bit_exact_beyond_each_axis_join(name):
    source=demo(name)
    baseline=build_flux_interference(source,axis_correction=False)
    new=build_flux_interference(source)
    assert np.array_equal(baseline.xyz_mT,new.xyz_mT)
    assert np.array_equal(baseline.can_connect,new.can_connect)
    assert np.array_equal(baseline.spine_xyz,new.spine_xyz)
    assert np.array_equal(baseline.direction,new.direction)
    assert np.array_equal(baseline.axis_fraction,new.axis_fraction)
    assert np.array_equal(baseline.trend_energy,new.trend_energy)
    assert baseline.lanes==new.lanes==11
    assert len(new.inlet_ranges)==3
    for k,a,j in new.inlet_ranges:
        assert 20<=j-a<=52
        assert np.array_equal(baseline.axis_centers[j:,k,:],new.axis_centers[j:,k,:])
        assert np.array_equal(baseline.filaments[k,:,j:,:],new.filaments[k,:,j:,:])
        # A real, visible difference, not subpixel v6 perturbation.
        changes=np.linalg.norm(new.axis_centers[a:j,k]-baseline.axis_centers[a:j,k],axis=1)
        assert float(changes.max())>.15
        # C2 endpoint join: finite-difference mismatch stays tiny in plot units.
        dnew=new.axis_centers[j,k]-new.axis_centers[j-1,k]
        dold=baseline.axis_centers[j,k]-baseline.axis_centers[j-1,k]
        assert np.linalg.norm(dnew-dold)<.001
        secondnew=new.axis_centers[j,k]-2*new.axis_centers[j-1,k]+new.axis_centers[j-2,k]
        secondold=baseline.axis_centers[j,k]-2*baseline.axis_centers[j-1,k]+baseline.axis_centers[j-2,k]
        assert np.linalg.norm(secondnew-secondold)<.001
    assert np.array_equal(baseline.axis_centers[-1],new.axis_centers[-1])
    # Latest frame still associates with latest trend index: no v5 hub defect.
    assert np.linalg.norm(new.axis_centers[-1].mean(axis=0)-new.spine_xyz[-1])<.05

@pytest.mark.parametrize('sign',[-1.,1.])
def test_every_one_of_11_real_filaments_has_exact_signed_axis_entry(sign):
    b=np.tile([sign*.183,-sign*.127,sign*.094],(112,1))
    model=build_flux_interference(snap(b),scale_mT=.30)
    assert len(model.inlet_ranges)==3
    for k,a,j in model.inlet_ranges:
        expected=np.sign(b[a,k])*np.eye(3)[k]
        center=model.axis_centers[a+1,k]-model.axis_centers[a,k]
        assert np.linalg.norm(center)>.004
        assert np.dot(center/np.linalg.norm(center),expected)>1-1e-12
        for lane in range(model.lanes):
            delta=model.filaments[k,lane,a+1]-model.filaments[k,lane,a]
            assert np.linalg.norm(delta)>.004
            assert np.dot(delta/np.linalg.norm(delta),expected)>1-1e-12
        # The entrance direction is sustained long enough to be discernible;
        # an exact first 1px segment alone is NOT an acceptable inlet.
        chord=model.axis_centers[a+7,k]-model.axis_centers[a,k]
        cosine=np.dot(chord/np.linalg.norm(chord),expected)
        assert cosine>.995

@pytest.mark.parametrize('name',['stable','turn','intertwine'])
def test_actual_render_pixels_not_merely_internal_tangent_change(name):
    source=demo(name)
    before=visual_scene(build_flux_interference(source,axis_correction=False))
    after=visual_scene(build_flux_interference(source))
    delta=np.max(np.abs(before-after),axis=2)
    # User-facing visibility gate: v6's ~0.08% would fail this by >7x.
    assert float(np.mean(delta>16))>.006
    assert float(np.mean(delta>30))>.0025


def test_each_axis_has_legible_default_projection_and_separate_source():
    source=demo('intertwine');model=build_flux_interference(source)
    sc=flux_scene_primitives(model,center=(500.,350.),radius=250.)
    marks=sc['inlet_annotations']
    assert len(marks)==3
    anchors=[]
    for k,mark in enumerate(marks):
        assert mark['axis']==k
        assert mark['axis_name']==('Bx','By','Bz')[k]
        assert mark['world_axis']==('+' if model.inlet_signs[k]>0 else '-')+'XYZ'[k]
        dx=np.asarray(mark['direction_xy'])
        assert np.linalg.norm(dx)>12.0
        k0,a,j=model.inlet_ranges[k]
        expected=np.sign(model.xyz_mT[a,k])*np.eye(3)[k]
        xy,_=project_ortho([model.axis_centers[a,k],model.axis_centers[a,k]+expected],
                 DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG,
                 center=(500.,350.),radius=250.)
        world_2d=xy[1]-xy[0]
        assert np.dot(dx,world_2d)/(np.linalg.norm(dx)*np.linalg.norm(world_2d))>.995
        anchors.append(np.asarray(mark['source_xy']))
    # This sample has X-left, -Y-depth and +Z-up entry landmarks.
    assert min(np.linalg.norm(a-b) for i,a in enumerate(anchors) for b in anchors[i+1:])>30.

@pytest.mark.parametrize('k,sign',[(k,sgn) for k in range(3) for sgn in (-1.,1.)])
def test_single_axis_no_phantom_bundles_or_couplings(k,sign):
    b=np.zeros((112,3));b[:,k]=.2*sign
    model=build_flux_interference(snap(b))
    assert len(model.inlet_ranges)==1 and model.inlet_ranges[0][0]==k
    assert model.inlet_signs[k]==sign
    assert np.all(model.axis_fraction[:,[t for t in range(3) if t!=k]]==0.)
    assert np.all(model.pair_overlap==0.)
    sc=flux_scene_primitives(model,show_brush=False,show_grid=False)
    tags={x['tag'] for x in sc['scene']}
    for other in range(3):
        if other!=k:
            assert 'axis-bundle-'+str(other) not in tags
            assert 'axis-inlet-'+str(other) not in tags
    assert not any(t.startswith(('coupling-','interference-weft')) for t in tags)


def test_no_component_measurement_means_no_fake_inlet():
    b=np.tile([.20,0.,.09],(112,1))
    model=build_flux_interference(snap(b))
    assert tuple(k for k,a,j in model.inlet_ranges)==(0,2)
    sc=flux_scene_primitives(model)
    assert not any(t['tag']=='axis-inlet-1' for t in sc['scene'])


def test_disconnected_future_never_changes_previous_segment_even_with_new_inlet():
    early=np.tile([.15,-.085,.06],(35,1))
    later1=np.tile([.2,.0,.0],(80,1))
    later2=np.tile([.0,.2,.0],(80,1))
    a=build_flux_interference(snap(np.vstack([early,later1])),scale_mT=.8)
    b=build_flux_interference(snap(np.vstack([early,later2])),scale_mT=.8)
    assert not a.can_connect[34] and not b.can_connect[34]
    for attr in ['axis_centers','spine_xyz','xyz_mT','pair_overlap']:
        assert np.array_equal(getattr(a,attr)[:35],getattr(b,attr)[:35])
    assert np.array_equal(a.filaments[:,:,:35],b.filaments[:,:,:35])


def test_short_disconnected_episode_does_not_fabricate_an_inlet():
    b=np.tile([.15,-.09,.08],(7,1))
    new=build_flux_interference(snap(b))
    old=build_flux_interference(snap(b),axis_correction=False)
    assert new.inlet_ranges==()
    assert np.array_equal(new.axis_centers,old.axis_centers)
    assert np.array_equal(new.filaments,old.filaments)


def test_paper_brush_depth_and_oblique_camera_preserved():
    m=build_flux_interference(demo('intertwine'))
    front=flux_scene_primitives(m)
    oblique=flux_scene_primitives(m,yaw_deg=-42,pitch_deg=27)
    assert np.array_equal(front['reference']['paper'],oblique['reference']['paper'])
    assert np.array_equal(front['reference']['shaft'],oblique['reference']['shaft'])
    edge=front['paper_orientation']['front_edge_xy']
    assert abs(edge[0,1]-edge[1,1])<1e-10
    lines=[p for p in oblique['scene'] if p['tag'].startswith('axis-bundle')]
    assert any(p['back'] for p in lines) and any(not p['back'] for p in lines)
    assert 'not spatial magnetic B(x,y,z)' in front['scientific_semantics']
