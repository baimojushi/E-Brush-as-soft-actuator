# -*- coding: utf-8 -*-
"""Offline contract checks for the strict Hall world-direction renderer.

No Qt, physical hardware, Pillow, or vtk is required.
"""
from __future__ import annotations
import importlib.util
import math
from pathlib import Path
import sys
import numpy as np

MODEL = Path(__file__).resolve().parents[1] / "studio" / "hall_direction_field.py"
spec=importlib.util.spec_from_file_location("hall_direction_field_tested",MODEL)
m=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=m
spec.loader.exec_module(m)


def state(frame=1, vec=(.03,-.04,.02)):
    return {
        "present":True,
        "hall_valid":True,
        "hall_stale":False,
        "pose_locked":True,
        "mount_observability":"multi_pose_static_validated",
        "runtime_mapping":{"verified":True,"compatible":True},
        "frame_id":frame,
        "hall_time_us":(frame+1)*40000,
        "imu_time_us":(frame+1)*40000+180,
        "active_profile":"test_validated_profile",
        "calibration_id":1,
        "method":"multi_pose_static_validated",
        "world_components_mT":dict(zip("xyz",vec)),
    }


def filled_buffer(vectors, step=.03):
    hist=m.DirectionHistory()
    for i,vec in enumerate(vectors):
        hist.accept(state(i+1,vec),now=i*step)
    return hist


def test_gate_all_untrusted_conditions():
    for field,val in [
        ("hall_valid",False),("hall_stale",True),("pose_locked",False),
        ("imu_time_us",None),("imu_time_us",120000000),
        ("mount_observability","underconstrained_single_static_pose"),
        ("runtime_mapping",{"verified":False,"compatible":True}),
        ("runtime_mapping",{"verified":True,"compatible":False}),
        ("world_components_mT",{"x":1.0,"y":0.0,"z":float("nan")}),
        ("frame_id",None),
    ]:
        d=state()
        d[field]=val
        if field=="frame_id":d["sample_time_us"]=None
        h=m.DirectionHistory()
        assert h.accept(d,now=0.0)
        assert h.snapshot().status=="blocked",(field,h.reason)
        assert h.snapshot().sample_count==0


def test_frame_dedup_and_staleness_latch():
    h=m.DirectionHistory(stale_seconds=.7)
    d=state(7)
    assert h.accept(d,now=1.0)
    assert not h.accept(d,now=1.3)
    assert h.snapshot().sample_count==1
    assert h.expire(now=1.8)
    assert h.snapshot().status=="blocked"
    assert not h.accept(d,now=1.81) # old Qt tick cannot resurrect stale data
    assert h.snapshot().sample_count==0
    assert h.accept(state(8),now=2.0)
    assert h.snapshot().sample_count==1


def test_invalid_frame_resets_history_and_sources():
    h=filled_buffer([(.2,0,.05)]*12)
    assert h.snapshot().drawable
    d=state(13);d["hall_stale"]=True
    assert h.accept(d,now=1.0)
    assert not h.snapshot().drawable
    d=state(14)
    assert h.accept(d,now=1.1)
    assert h.snapshot().sample_count==1
    d=state(15);d["active_profile"]="different"
    h.accept(d,now=1.2)
    assert h.snapshot().sample_count==1


def test_static_direction_remains_single_peak():
    v,f=m.icosphere(3)
    rng=np.random.default_rng(44)
    base=m.unit([.4,-.25,.87])
    obs=m.unit(base[None,:]+rng.normal(0,.005,(90,3)))
    dens=m.spherical_kde(v,obs)
    close=np.dot(v,base)
    far=np.dot(v,-base)
    assert dens[np.argmax(close)]>.87
    assert dens[np.argmax(far)]<.005
    assert len(m.geodesic_history(obs,threshold_deg=1.5))<6
    h=filled_buffer(obs * .27)
    snap=h.snapshot()
    assert snap.drawable and snap.sample_count==90
    assert snap.concentration>.999
    assert snap.angular_rms_deg<1


def test_two_observed_modes_cause_two_density_lobes():
    v,f=m.icosphere(4)
    rng=np.random.default_rng(22)
    a=m.unit([.3,.9,.35]);b=m.unit([.75,-.4,.5])
    dirs=np.concatenate([m.unit(a+rng.normal(0,.01,(50,3))),
                         m.unit(b+rng.normal(0,.01,(50,3)))])
    density=m.spherical_kde(v,dirs)
    assert density[np.argmax(v@a)]>.7
    assert density[np.argmax(v@b)]>.7
    # Midway is substantially dimmer; two peaks are measured, not invented.
    mid=m.unit(a+b)
    assert density[np.argmax(v@mid)] < .55
    geo=m.build_geometry(filled_buffer(dirs*.3).snapshot(),subdivisions=4)
    assert geo.density.max()<=1+1e-12
    assert sum(len(x) for _,x in geo.contours)>0


def test_spherical_geometry_and_view_rotation():
    v,f=m.icosphere(3)
    assert v.shape==(642,3) and f.shape==(1280,3)
    assert np.max(np.abs(np.linalg.norm(v,axis=1)-1))<1e-12
    x,y,z=m.camera_matrix(17,35)
    mat=m.camera_matrix(17,35)
    assert np.max(np.abs(mat@mat.T-np.eye(3)))<1e-12
    xy1,_=m.project(v[:8],-20,30,center=(180,155),radius=100)
    xy2,_=m.project(v[:8],60,30,center=(180,155),radius=100)
    assert np.mean(np.linalg.norm(xy1-xy2,axis=1))>10


def test_density_contours_live_on_actual_3d_unit_sphere():
    v,f=m.icosphere(4)
    d=m.spherical_kde(v,np.repeat(m.unit([[.4,.5,.7]]),60,axis=0))
    curves=m.iso_segments(v,f,d)
    assert sum(len(seg) for _,seg in curves)>100
    for level,seg in curves:
        assert seg.shape[1:] == (2,3)
        if len(seg):
            assert np.max(np.abs(np.linalg.norm(seg,axis=-1)-1))<1e-12


def test_geodesic_does_not_invent_big_jump():
    a=m.unit([1,0,0]);b=m.unit([.99,.1,0]);c=m.unit([-1,0,0])
    curves=m.geodesic_history(np.stack([a,b,c]),threshold_deg=.5,max_step_deg=12)
    assert len(curves)==1
    assert np.allclose(curves[0][1][0],a)
    assert np.allclose(curves[0][1][-1],b)


def test_non_polar_magnitude_do_not_change_directional_density():
    v,_=m.icosphere(3)
    base=m.unit([.4,.2,.87])
    dirs=np.repeat(base[None,:],35,axis=0)
    density1=m.spherical_kde(v,dirs)
    density2=m.spherical_kde(v,dirs*8.5)
    assert np.allclose(density1,density2)


def test_legacy_hall_mount_keeps_math():
    # Only adding provenance fields is permitted: Hall->Brush->World maths
    # must remain unchanged from the supplied baseline source.
    mount=Path(__file__).resolve().parents[1]/"studio"/"hall_mount.py"
    src=mount.read_text(encoding="utf-8")
    assert "Bw=Rwb @ Bb" in src
    assert "self.R_brush_from_hall @ Bh" in src
    assert '"frame_id":brush.get("frame_id")' in src


def test_mount_provenance_passthrough(tmp_path):
    mount_path=Path(__file__).resolve().parents[1] / "studio" / "hall_mount.py"
    spec2=importlib.util.spec_from_file_location("hall_mount_patchtested",mount_path)
    mount_module=importlib.util.module_from_spec(spec2)
    sys.modules[spec2.name]=mount_module
    spec2.loader.exec_module(mount_module)
    (tmp_path/"config").mkdir()
    model=mount_module.HallMountModel(tmp_path)
    brush={"bx_mT":.032,"by_mT":-.014,"bz_mT":.029,
           "frame_id":41,"sample_time_us":420000,"calibration_id":3,
           "hall_time_us":420000,"imu_time_us":420120,
           "device_status_names":["hall_valid"],"drop_flag_names":[]}
    pose={"reference_locked":True,
          "brush_x_axis_x":1.,"brush_x_axis_y":0.,"brush_x_axis_z":0.,
          "brush_y_axis_x":0.,"brush_y_axis_y":1.,"brush_y_axis_z":0.,
          "brush_axis_x":0.,"brush_axis_y":0.,"brush_axis_z":1.}
    d=model.process(brush,pose)
    assert d["frame_id"]==41 and d["calibration_id"]==3
    assert d["hall_time_us"]==420000 and d["imu_time_us"]==420120
    assert d["hall_valid"] is True and d["hall_stale"] is False
    assert d["world_components_mT"]=={"x":.032,"y":-.014,"z":.029}
    assert d["mount_observability"]=="underconstrained_single_static_pose"
    # The initial seed MUST NOT unlock the directional UI even with valid raw Hall flags.
    h=m.DirectionHistory()
    h.accept(dict(d,runtime_mapping={"verified":False,"compatible":True}),now=1.0)
    assert not h.snapshot().drawable


if __name__=="__main__":
    methods=sorted(k for k in globals() if k.startswith("test_"))
    for name in methods:
        globals()[name]()
    print("PASS",len(methods),"offline tests")
