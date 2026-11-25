# -*- coding: utf-8 -*-
"""World-frame Hall direction history, spherical KDE and TRUE 3-D geometry.

No hardware reads, no calibration changes, no invented spatial magnetic fields.
The rendered variable is the *direction distribution of observed B(t)* on S².
Contours are levels of a directional sample KDE, NOT magnetic field lines.

Requires only numpy. Qt/Pillow renderers use the same 3-D geometry.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import time
import numpy as np


MIN_HISTORY = 8
MAX_HISTORY = 120
KERNEL_DEG = 14.0  # visual smoothing, explicitly NOT sensor angular accuracy
STALE_SECONDS = 0.85
CONTOUR_LEVELS = (0.16, 0.31, 0.48, 0.66, 0.83)


def unit(vec):
    x = np.asarray(vec, dtype=float)
    length = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.maximum(length, 1e-12)


def angular_distance_deg(a, b):
    a, b = unit(a), unit(b)
    return np.rad2deg(np.arccos(np.clip(np.sum(a * b, axis=-1), -1., 1.)))


def slerp(a, b, steps=8):
    """Shortest great-circle interpolation: display interpolation, not samples."""
    a = unit(a).reshape(3)
    b = unit(b).reshape(3)
    cosine = float(np.clip(np.dot(a,b), -1, 1))
    omega = math.acos(cosine)
    t = np.linspace(0., 1., max(2,int(steps)))
    if omega < 1e-6:
        return np.repeat(a[None,:], len(t), axis=0)
    if omega > math.pi - 1e-4:
        # Antipodal data have no uniquely supported interpolation direction.
        return np.stack([a,b])
    si = math.sin(omega)
    return unit((np.sin((1.-t)*omega)/si)[:,None]*a +
                (np.sin(t*omega)/si)[:,None]*b)


@dataclass(frozen=True)
class DirectionSnapshot:
    status: str
    reason: str
    sample_count: int
    directions: np.ndarray
    magnitudes_mT: np.ndarray
    newest: np.ndarray | None
    mean_direction: np.ndarray | None
    mean_magnitude_mT: float | None
    angular_rms_deg: float | None
    concentration: float | None
    kernel_deg: float = KERNEL_DEG

    @property
    def drawable(self):
        return self.status == "ready" and self.sample_count >= MIN_HISTORY


class DirectionHistory:
    """Accept only individually identified, verified, fresh Hall-world frames.

    Repeated Qt ticks do not become additional sensor samples. This buffer is
    intentionally independent of hall_mount.history_world, which can contain
    samples from before a temporary bad Hall flag or reference reset.
    """
    def __init__(self, capacity=MAX_HISTORY, stale_seconds=STALE_SECONDS):
        self.capacity = int(capacity)
        self.stale_seconds = float(stale_seconds)
        self.entries = deque(maxlen=self.capacity)
        self.last_token = None
        self.last_numeric_token = None
        self.last_live_at = None
        self.source_key = None
        self.status = "waiting"
        self.reason = "等待已验证的 Hall 世界坐标数据"
        self._last_rejected_token = None

    def clear(self, status="waiting", reason="等待有效样本"):
        self.entries.clear()
        self.last_token = None
        self.last_numeric_token = None
        self.last_live_at = None
        self.source_key = None
        self.status = str(status)
        self.reason = str(reason)

    def _check(self, d):
        if not isinstance(d,dict) or not d.get("present",False):
            return "设备未提供可用 Hall 数据"
        if d.get("hall_valid") is not True:
            return "Hall 数据有效位未确认或已失效"
        if d.get("hall_stale") is not False:
            return "Hall 过期标志未确认或数据已过期"
        if not d.get("pose_locked"):
            return "IMU 世界参考尚未锁定"
        # The existing Hall extrinsic calibrator uses 30 ms as a pairing
        # limit. Reuse this threshold here; unknown synchronization cannot
        # silently become an allegedly measured world-direction history.
        try:
            th,ti=float(d.get("hall_time_us")),float(d.get("imu_time_us"))
        except (ValueError,TypeError):
            return "Hall/IMU 配对时间戳缺失"
        if not math.isfinite(th) or not math.isfinite(ti) or th<=0 or ti<=0:
            return "Hall/IMU 配对时间戳无效"
        if abs(th-ti)>30000.:
            return "Hall/IMU 时间差超过 30 ms"
        if d.get("mount_observability") != "multi_pose_static_validated":
            return "Hall→Brush 外参尚未通过多姿态独立验证"
        mapping = d.get("runtime_mapping")
        if not isinstance(mapping,dict) or not mapping.get("verified",False):
            return "当前 Hall 外参没有活动映射验证记录"
        if mapping.get("compatible") is not True:
            return "Hall 外参与当前 PoseMapper 不兼容"
        if d.get("frame_id") is None and d.get("sample_time_us") is None:
            return "缺少帧号/采样标识，不能安全去重"
        xyz = d.get("world_components_mT")
        if not isinstance(xyz,dict):
            return "缺少世界坐标磁场数据"
        try:
            vec = np.array([float(xyz[k]) for k in "xyz"], dtype=float)
        except (KeyError,TypeError,ValueError):
            return "世界坐标磁场分量不完整"
        if not np.isfinite(vec).all() or not (1e-8 < np.linalg.norm(vec) < 1e4):
            return "磁场分量包含非法或退化数值"
        return None

    def accept(self, d, *, now=None):
        """Return True only when the displayed state genuinely changes."""
        now = time.monotonic() if now is None else float(now)
        err = self._check(d)
        if err:
            changed = bool(self.entries) or self.status != "blocked" or self.reason != err
            if isinstance(d,dict):
                if d.get("frame_id") is not None:
                    self._last_rejected_token=("frame",str(d["frame_id"]))
                elif d.get("sample_time_us") is not None:
                    self._last_rejected_token=("sample_time_us",str(d["sample_time_us"]))
            self.clear("blocked",err)
            return changed
        token = d.get("frame_id")
        token_type = "frame" if token is not None else "sample_time_us"
        if token is None:
            token = d["sample_time_us"]
        token = (token_type,str(token))
        if token == self._last_rejected_token:
            return False
        self._last_rejected_token = None
        numeric = None
        try:
            numeric = int(token[1])
        except (TypeError,ValueError):
            pass
        source_key = (
            str(d.get("active_profile")),
            str(d.get("calibration_id")),
            str(d.get("reference_id")),
            str(d.get("method")),
        )
        if self.source_key is not None and source_key != self.source_key:
            self.clear("waiting","标定或参考配置改变，重新积累方向历史")
        if self.last_token == token:
            return self.expire(now=now)
        if (numeric is not None and self.last_numeric_token is not None
                and numeric <= self.last_numeric_token):
            self.clear("waiting","帧号回退，重新积累方向历史")
        vec = np.array([float(d["world_components_mT"][k]) for k in "xyz"],float)
        mag = float(np.linalg.norm(vec))
        self.entries.append((vec / mag, mag))
        self.source_key = source_key
        self.last_token = token
        self.last_numeric_token = numeric
        self.last_live_at = now
        self.status = "ready" if len(self.entries)>=MIN_HISTORY else "collecting"
        self.reason = ("有效三维方向历史" if self.status=="ready"
                       else f"积累有效样本 {len(self.entries)}/{MIN_HISTORY}")
        return True

    def expire(self, *, now=None):
        now = time.monotonic() if now is None else float(now)
        if self.last_live_at is not None and now-self.last_live_at>self.stale_seconds:
            # Keep the last token after timeout: repeated GUI ticks with the
            # same old device frame must NOT resurrect it as fresh data.
            self.entries.clear()
            self.last_live_at = None
            self.status = "blocked"
            self.reason = "未收到新 Hall 帧，禁止显示陈旧方向场"
            return True
        return False

    def snapshot(self):
        if not self.entries:
            return DirectionSnapshot(self.status,self.reason,0,
                 np.empty((0,3)),np.empty(0),None,None,None,None,None)
        dirs=np.asarray([direction for direction,_ in self.entries],float)
        mag=np.asarray([magnitude for _,magnitude in self.entries],float)
        avg=dirs.mean(axis=0)
        R=float(np.linalg.norm(avg))
        mean_dir=unit(avg) if R>1e-8 else None
        rms=(float(np.sqrt(np.mean(angular_distance_deg(dirs,mean_dir)**2)))
             if mean_dir is not None else None)
        return DirectionSnapshot(self.status,self.reason,len(dirs),
               dirs.copy(),mag.copy(),dirs[-1].copy(),mean_dir,
               float(mag.mean()),rms,R)


def icosphere(subdivisions=3):
    """Spherical triangle mesh (unit vectors) with exact 3D vertices."""
    t=(1.+math.sqrt(5.))/2.
    vertices=np.array([(-1,t,0),(1,t,0),(-1,-t,0),(1,-t,0),
       (0,-1,t),(0,1,t),(0,-1,-t),(0,1,-t),(t,0,-1),(t,0,1),
       (-t,0,-1),(-t,0,1)],float)
    vertices=unit(vertices)
    faces=np.array([(0,11,5),(0,5,1),(0,1,7),(0,7,10),(0,10,11),
        (1,5,9),(5,11,4),(11,10,2),(10,7,6),(7,1,8),
        (3,9,4),(3,4,2),(3,2,6),(3,6,8),(3,8,9),
        (4,9,5),(2,4,11),(6,2,10),(8,6,7),(9,8,1)],int).reshape((-1,3))
    for _ in range(int(subdivisions)):
        points=list(vertices)
        cache={}
        def midpoint(i,j):
            k=(min(i,j),max(i,j))
            if k not in cache:
                cache[k]=len(points)
                points.append(unit((vertices[i]+vertices[j])*0.5))
            return cache[k]
        new_faces=[]
        for a,b,c in faces:
            ab=midpoint(a,b);bc=midpoint(b,c);ca=midpoint(c,a)
            new_faces.extend([(a,ab,ca),(b,bc,ab),(c,ca,bc),(ab,bc,ca)])
        vertices=np.array(points,float)
        faces=np.asarray(new_faces,int)
    return unit(vertices),faces


def spherical_kde(vertices, directions, *, bandwidth_deg=KERNEL_DEG):
    """vMF-like KDE on the unit sphere. Returns relative [0,1] density.

    rho(n) = mean_i exp[(dot(n,u_i)-1)/(1-cos(bandwidth))]
    The bandwidth is for visualization and is NOT a sensor uncertainty claim.
    """
    directions=np.asarray(directions,float).reshape((-1,3))
    verts=unit(np.asarray(vertices,float))
    if not len(directions):
        return np.zeros(len(verts),float)
    bw=math.radians(float(bandwidth_deg))
    k=1.0/max(1e-6,(1.0-math.cos(bw)))
    dp=np.clip(verts @ unit(directions).T,-1.,1.)
    # float64 computation avoids display changes from platform-specific cast.
    kde=np.mean(np.exp(k*(dp-1.0)),axis=1)
    maximum=float(kde.max())
    return kde/max(maximum,1e-12)


def iso_segments(vertices, faces, values, levels=CONTOUR_LEVELS):
    """True 3D line segments at scalar levels on spherical triangle faces.

    The projected result remains geometrically attached to S².
    """
    vertices=np.asarray(vertices,float)
    faces=np.asarray(faces,int)
    values=np.asarray(values,float)
    result=[]
    idx=np.arange(len(faces))
    for lv in levels:
        fvals=values[faces]
        inside=fvals >= lv
        crosses=inside != np.roll(inside,-1,axis=1)
        sel=idx[np.sum(crosses,axis=1)==2]
        if len(sel)==0:
            result.append((lv,np.empty((0,2,3))))
            continue
        edges=np.argsort(~crosses[sel],axis=1)[:,:2]
        starts=faces[sel[:,None],edges]
        ends=faces[sel[:,None],(edges+1)%3]
        da=values[starts]
        db=values[ends]
        frac=np.clip((lv-da)/np.where(np.abs(db-da)>1e-12,db-da,1.),0.,1.)
        segments=unit(vertices[starts]*(1.-frac)[...,None] +
                      vertices[ends]*frac[...,None])
        result.append((float(lv),segments))
    return result


def geodesic_history(directions, threshold_deg=0.8, max_step_deg=12.0):
    """Only connect *observed consecutive* nearby directions.

    Large leaps are separate observations, not an invented great-circle path.
    """
    d=unit(np.asarray(directions,float).reshape((-1,3)))
    tracks=[]
    for i in range(len(d)-1):
        angle=float(angular_distance_deg(d[i],d[i+1]))
        if threshold_deg<=angle<=max_step_deg:
            steps=max(3,int(math.ceil(angle/2.0))+1)
            tracks.append((i,slerp(d[i],d[i+1],steps)))
    return tracks


@dataclass(frozen=True)
class DirectionGeometry:
    sphere: np.ndarray
    faces: np.ndarray
    density: np.ndarray
    contours: tuple
    history_paths: tuple
    observed: np.ndarray
    newest: np.ndarray | None


def build_geometry(snapshot, *, subdivisions=3, bandwidth_deg=KERNEL_DEG):
    vertices,faces=icosphere(subdivisions)
    if not snapshot.drawable:
        return DirectionGeometry(vertices,faces,np.zeros(len(vertices)),(),(),
                                 snapshot.directions,snapshot.newest)
    density=spherical_kde(vertices,snapshot.directions,bandwidth_deg=bandwidth_deg)
    contours=tuple(iso_segments(vertices,faces,density))
    paths=tuple(geodesic_history(snapshot.directions))
    return DirectionGeometry(vertices,faces,density,contours,paths,
                             snapshot.directions,snapshot.newest)


def camera_matrix(yaw_deg=-35., pitch_deg=21.):
    """Orthogonal camera basis for 3D perspective projection."""
    yaw,pitch=math.radians(yaw_deg),math.radians(pitch_deg)
    cy,sy=math.cos(yaw),math.sin(yaw)
    cp,sp=math.cos(pitch),math.sin(pitch)
    z=np.array([cp*cy,cp*sy,sp])
    x=unit(np.cross(np.array([0.,0.,1.]),z))
    if np.linalg.norm(x)<.5:
        x=np.array([1.,0.,0.])
    y=unit(np.cross(z,x))
    return np.stack([x,y,z],axis=0)


def project(points, yaw_deg, pitch_deg, *, center, radius, perspective=4.4):
    """Projection of genuine XYZ geometry, not 2D ring remapping."""
    pts=np.asarray(points,float)
    shp=pts.shape
    flat=pts.reshape(-1,3)
    v=flat @ camera_matrix(yaw_deg,pitch_deg).T
    depth=v[:,2]
    factor=perspective/(perspective-depth)
    xy=np.column_stack([center[0]+radius*v[:,0]*factor,
                        center[1]-radius*v[:,1]*factor])
    return xy.reshape(shp[:-1]+(2,)),depth.reshape(shp[:-1])


def build_primitives(geometry, *, yaw_deg=-35., pitch_deg=21.,
                     center=(400,300), radius=230., min_density=.01):
    """Platform-independent 3D draw commands for Qt and Pillow.

    Depth sorting, front/back contrast and 3D contours are based on actual
    spherical XYZ positions; there is no synthetic 3D magnetostatic model.
    """
    v=geometry.sphere
    den=geometry.density
    # Low-density sphere remains a subdued navigational reference; density
    # peaks grow outward in 3D, explicitly encoding HISTORICAL DIRECTIONAL KDE.
    r=0.87+0.24*np.sqrt(np.maximum(0,den))
    mesh=v*r[:,None]
    pos,depth=project(mesh,yaw_deg,pitch_deg,center=center,radius=radius)
    triangles=[]
    for face in geometry.faces:
        dd=float(np.mean(den[face]))
        z=float(np.mean(depth[face]))
        # Small quiet base sphere, luminous jade density patches.
        if dd<min_density:
            color=(10,41,48,170 if z>0 else 75)
        else:
            col=np.clip(dd,0,1)**0.82
            color=(int(10+45*col),int(43+132*col),int(47+104*col),
                   int(115+112*col) if z>0 else int(65+65*col))
        triangles.append((z,pos[face],color))
    triangles.sort(key=lambda item:item[0])
    # All segments attached to the spherical density relief. Back is dimmed.
    lines=[]
    for lvl,segments in geometry.contours:
        if not len(segments): continue
        rad=0.87+0.24*math.sqrt(max(0,lvl))
        xy,z=project(segments*rad,yaw_deg,pitch_deg,center=center,radius=radius)
        for i in range(len(segments)):
            front=float(np.mean(z[i]))
            strength=(lvl-CONTOUR_LEVELS[0])/(CONTOUR_LEVELS[-1]-CONTOUR_LEVELS[0])
            if front>=0:
                color=(int(106+140*strength),int(226-12*strength),
                       int(205-87*strength),int(105+120*strength))
            else:
                color=(61,119,116,38)
            lines.append((front,xy[i],color,1.15+1.55*strength))
    # Time tracks are data-backed spherical geodesic interpolants.
    trails=[]
    n=len(geometry.observed)
    for i,path in geometry.history_paths:
        xy,depth_path=project(path*1.145,yaw_deg,pitch_deg,
                               center=center,radius=radius)
        age=(i+1)/max(1,n)
        alpha=int(32+182*age**2)
        for j in range(len(path)-1):
            z=float((depth_path[j]+depth_path[j+1])/2)
            c=(int(65+172*age),int(168+45*age),
               int(150-44*age),alpha if z>=0 else int(alpha*.26))
            trails.append((z,xy[j:j+2],c,1.1+1.7*age))
    dots=[]
    # Show individual observed direction samples without pretending space positions.
    for i,p in enumerate(geometry.observed[-30:]):
        xy,z=project(p*1.152,yaw_deg,pitch_deg,center=center,radius=radius)
        age=(i+1)/min(30,len(geometry.observed))
        c=(225,204,141,int((38+165*age)*(1. if z>=0 else .28)))
        dots.append((z,xy,c,1.4+1.25*age))
    return {"triangles":triangles,"contours":lines,"trails":trails,"dots":dots,
            "center":center,"radius":radius}
