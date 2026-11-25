# -*- coding: utf-8 -*-
"""Loss-aware 3-axis magnetic-vector synthesis renderer for E-Brush Studio.

The geometry is made from the ACTUAL synchronized WORLD-frame Bx/By/Bz
history already accepted by DirectionHistory. A point in this plot denotes
VECTORS IN COMPONENT SPACE, never a 3D sensor position or Maxwell field line.

For each observed B=(Bx,By,Bz) the head-to-tail composition is exactly
    0 -> (Bx,0,0) -> (Bx,By,0) -> (Bx,By,Bz).
All steps share a single mT scale across the whole snapshot; axes/components
are not individually normalized. Temporal tip traces connect adjacent *valid*
small changes only. No imaginary coils, magnetic vortices or field sources.

The stationary reference brush and gray paper square are illustrative 3-D
WORLD-frame landmarks. They never move with Hall samples or imply tracked
brush/paper pose. Backside dimming is camera-depth based, split precisely at
the camera equatorial plane for each line segment, and applied to all linework.

Pure Python + numpy, deliberately independent of Qt and Pillow.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
import numpy as np

try:
    from .hall_direction_field import (camera_matrix, project, unit,
                                       angular_distance_deg)
except ImportError:
    from hall_direction_field import (camera_matrix, project, unit,
                                      angular_distance_deg)

# X / Y / Z: cyan, cool blue, warm gold. Independent hues are essential.
COMPONENT_COLORS = ((91, 232, 204), (143, 175, 242), (251, 197, 119))
TRACE_COLORS = ((73, 203, 192), (160, 178, 238), (243, 222, 177))
BACK_RGB = 0.62
BACK_ALPHA = 0.42


@dataclass(frozen=True)
class AxisSynthesis:
    """Snapshot of uncompressed component-space geometry."""
    valid: bool
    xyz_mT: np.ndarray              # N x 3, unmodified numeric measurements
    scale_mT: float                 # one shared, explicitly displayed scale
    stage_xyz: np.ndarray          # N x 4 x 3 (0, X, XY, XYZ)
    independent_xyz: np.ndarray    # N x 3 x 3 (Bx-only, By-only, Bz-only)
    can_connect: np.ndarray        # N-1 Boolean measured-adjacency gate

    @property
    def newest_mT(self):
        return self.xyz_mT[-1] if len(self.xyz_mT) else None


def build_axis_synthesis(snapshot, *, scale_mT=None, max_history=120,
                         max_angle_step_deg=12.0, max_amplitude_step_ratio=0.25):
    """Make the visible additive construction while preserving Bx,By,Bz signs.

    scale_mT is an explicit, common visual normalization for all samples, not
    independent sample |B| normalization. The caller may hold it steady while
    the source is active; it expands to fit data rather than clipping samples.
    """
    if not snapshot.drawable:
        return AxisSynthesis(False,np.empty((0,3)),1.0,
                             np.empty((0,4,3)),np.empty((0,3,3)),
                             np.empty(0,dtype=bool))
    u=np.asarray(snapshot.directions[-max_history:],dtype=float)
    b=np.asarray(snapshot.magnitudes_mT[-max_history:],dtype=float)
    if len(u)!=len(b) or u.ndim!=2 or u.shape[1]!=3:
        raise ValueError('invalid direction-history shape')
    if not np.isfinite(u).all() or not np.isfinite(b).all():
        raise ValueError('nonfinite history values')
    xyz=u*b[:,None]
    maximum=float(np.max(np.linalg.norm(xyz,axis=1)))
    if maximum<=0:raise ValueError('zero magnitude history')
    scale=max(maximum*1.09, float(scale_mT) if scale_mT is not None else 0.0)
    if not math.isfinite(scale):raise ValueError('nonfinite display scale')
    q=xyz/scale
    o=np.zeros_like(q)
    x=np.column_stack((q[:,0],np.zeros(len(q)),np.zeros(len(q))))
    xy=np.column_stack((q[:,0],q[:,1],np.zeros(len(q))))
    stage=np.stack((o,x,xy,q),axis=1)
    independent=np.stack((x,
                          np.column_stack((o[:,0],q[:,1],o[:,2])),
                          np.column_stack((o[:,0],o[:,1],q[:,2]))),axis=1)
    if len(q)>1:
        step_angles=angular_distance_deg(u[:-1],u[1:])
        step_mags=np.linalg.norm(xyz[1:]-xyz[:-1],axis=1)/scale
        connect=(step_angles<=max_angle_step_deg)&(step_mags<=max_amplitude_step_ratio)
    else:
        connect=np.empty(0,dtype=bool)
    return AxisSynthesis(True,xyz.copy(),scale,stage,independent,connect)


@lru_cache(maxsize=24)
def _cached_camera(yaw_deg,pitch_deg):
    return camera_matrix(yaw_deg,pitch_deg)


def _project_fast(points,yaw_deg,pitch_deg,*,center,radius,perspective=4.4):
    arr=np.asarray(points,float)
    shp=arr.shape
    v=arr.reshape(-1,3) @ _cached_camera(yaw_deg,pitch_deg).T
    depth=v[:,2]
    factor=perspective/(perspective-depth)
    xy=np.stack((center[0]+radius*v[:,0]*factor,
                 center[1]-radius*v[:,1]*factor),axis=1)
    return xy.reshape(shp[:-1]+(2,)),depth.reshape(shp[:-1])


def project_ortho(points, yaw_deg, pitch_deg, *, center, radius):
    """True orthographic projection, intended for the paper reference square."""
    points=np.asarray(points,float)
    shape=points.shape
    camera=points.reshape(-1,3) @ _cached_camera(yaw_deg,pitch_deg).T
    xy=np.stack((center[0]+radius*camera[:,0],
                 center[1]-radius*camera[:,1]),axis=1)
    return xy.reshape(shape[:-1]+(2,)), camera[:,2].reshape(shape[:-1])


def split_front_back(a,b,camera_forward,eps=1e-10):
    """Split a 3D segment at z_camera == 0 (pixel-accurate on a straight edge).

    Each returned segment consists only of points on one side of the sphere's
    equatorial view plane. Color/opacity is applied per resulting pixel stroke.
    """
    a=np.asarray(a,float).reshape(3)
    b=np.asarray(b,float).reshape(3)
    forward=unit(np.asarray(camera_forward,float)).reshape(3)
    da=float(np.dot(a,forward)); db=float(np.dot(b,forward))
    if da < -eps and db > eps or da > eps and db < -eps:
        t=da/(da-db)
        hit=a+t*(b-a)
        return ((a,hit,da>=0),(hit,b,db>=0))
    # With one endpoint on the equator, use the interior to choose the half.
    return ((a,b,(da+db)>=0),)


def depth_color(rgb,alpha,front):
    """Dim both hue and alpha for the true back hemisphere, no fake overpaint."""
    rgb=np.asarray(rgb,float).reshape(3)
    if not front:
        rgb=rgb*BACK_RGB
        alpha=alpha*BACK_ALPHA
    return tuple(int(np.clip(v,0,255)) for v in rgb)+(int(np.clip(alpha,0,255)),)


def _add_line(scene, a,b, rgb,alpha,width, tag, yaw,pitch,center,radius,
              *, orthographic=False):
    basis=_cached_camera(yaw,pitch)[2]
    for aa,bb,front in split_front_back(a,b,basis):
        if np.linalg.norm(bb-aa)<1e-9:continue
        if orthographic:
            xy,z=project_ortho(np.stack((aa,bb)),yaw,pitch,center=center,radius=radius)
        else:
            xy,z=_project_fast(np.stack((aa,bb)),yaw,pitch,center=center,radius=radius)
        scene.append({'kind':'line','xy':xy,'depth':float(np.mean(z)),
                      'rgba':depth_color(rgb,alpha,front),'width':float(width),
                      'tag':tag,'back':not front, 'xyz':np.stack((aa,bb))})


def _add_dot(scene, xyz, rgb,alpha,diameter,tag,yaw,pitch,center,radius):
    pos,depth=_project_fast(xyz,yaw,pitch,center=center,radius=radius)
    front=bool(float(depth)>=0)
    scene.append({'kind':'dot','xy':pos,'depth':float(depth),
                  'rgba':depth_color(rgb,alpha,front),'width':float(diameter),
                  'tag':tag,'back':not front,'xyz':np.asarray(xyz,float)})


def _add_polygon(scene, xyz, rgba,tag,yaw,pitch,center,radius,
                 *, orthographic=False):
    poly=np.asarray(xyz,float)
    if orthographic:
        xy,z=project_ortho(poly,yaw,pitch,center=center,radius=radius)
    else:
        xy,z=_project_fast(poly,yaw,pitch,center=center,radius=radius)
    scene.append({'kind':'polygon','xy':xy,'depth':float(np.mean(z)),
                  'rgba':tuple(rgba),'width':0.,'tag':tag,'back':False,'xyz':poly})


def brush_reference_geometry():
    """Immutable landmarks in world axes: shaft along +Z; square in XY plane."""
    paper=np.array([[-.24,-.24,-.49],[.24,-.24,-.49],
                    [.24,.24,-.49],[-.24,.24,-.49]],dtype=float)
    shaft=np.array([[0.,0.,-.22],[0.,0.,.83]],dtype=float)
    tip=np.array([0.,0.,-.487])
    return {'paper':paper,'shaft':shaft,'tip':tip,
            'paper_normal':np.array([0.,0.,1.])}


def _build_reference(scene,yaw,pitch,center,radius):
    """Paper is orthographically projected; wooden pen is a shaded 3D tube."""
    ref=brush_reference_geometry()
    paper=ref['paper']
    _add_polygon(scene,paper,(119,132,138,198),'paper',yaw,pitch,center,radius,
                 orthographic=True)
    # Paper grid is a direction cue, not a sensing/trajectory grid.
    for t in (-.12,0.,.12):
        _add_line(scene,np.array([t,-.24,-.487]),np.array([t,.24,-.487]),
                  (174,187,188),76,.48,'paper-grid',yaw,pitch,center,radius,
                  orthographic=True)
        _add_line(scene,np.array([-.24,t,-.487]),np.array([.24,t,-.487]),
                  (174,187,188),76,.48,'paper-grid',yaw,pitch,center,radius,
                  orthographic=True)
    for j in range(4):
        _add_line(scene,paper[j],paper[(j+1)%4],(195,202,200),187,1.15,
                  'paper-edge',yaw,pitch,center,radius,orthographic=True)
    # Use a true cylindrical shaft: each ribbon is a 3D quadrilateral.
    def tube(z0,z1,r0,r1,n,base,tag):
        for i in range(n):
            a=i*2*math.pi/n;b=(i+1)*2*math.pi/n
            ca,sa=math.cos(a),math.sin(a)
            cb,sb=math.cos(b),math.sin(b)
            face=np.array([[r0*ca,r0*sa,z0],[r0*cb,r0*sb,z0],
                           [r1*cb,r1*sb,z1],[r1*ca,r1*sa,z1]])
            # Mild world-space lighting; not sample-dependent.
            light=.66+.34*max(0.,math.cos((a+b)/2.-1.0))
            rgb=tuple(int(c*light) for c in base)
            _add_polygon(scene,face,(*rgb,255),tag,yaw,pitch,center,radius,orthographic=True)
    tube(-.225,.765,.020,.019,14,(145,104,65),'brush-wood')
    tube(.765,.83,.023,.024,12,(192,158,96),'brush-cap')
    tube(-.248,-.21,.029,.028,12,(193,158,89),'brush-ferrule')
    tube(-.323,-.246,.032,.028,14,(191,180,146),'brush-bristles-upper')
    tube(-.450,-.323,.015,.032,14,(204,197,174),'brush-bristles-lower')
    tube(-.485,-.45,.0007,.015,14,(177,164,135),'brush-tip')
    # Subtle wood grain strokes follow shaft surfaces in 3D.
    for a in (.2,1.3,2.4,3.5,4.6,5.7):
        x=.0202*math.cos(a);y=.0202*math.sin(a)
        _add_line(scene,[x,y,-.19],[x,y,.74],(215,170,111),56,.64,
                  'brush-grain',yaw,pitch,center,radius,orthographic=True)
    return ref


def scene_primitives(data, *, yaw_deg=-35.,pitch_deg=28.,
                     center=(390.,260.),radius=215.,
                     show_history=True,show_brush=True,show_grid=True,
                     time_samples=120):
    """Generate one depth-sorted scene shared by Qt and Pillow.

    Every magnetic line derives from a known B sample in *component space*;
    sphere rings are muted reference-only geometry. The view never identifies
    a screen-space magnetic field source, conductor, streamline or location.
    """
    yaw,pitch=float(yaw_deg),float(pitch_deg)
    center=(float(center[0]),float(center[1]))
    radius=float(radius)
    scene=[]
    if show_grid:
        for plane in ('xy','xz','yz'):
            t=np.linspace(0.,2*math.pi,121)
            if plane=='xy': pts=np.column_stack((np.cos(t),np.sin(t),np.zeros_like(t)))
            elif plane=='xz': pts=np.column_stack((np.cos(t),np.zeros_like(t),np.sin(t)))
            else:pts=np.column_stack((np.zeros_like(t),np.cos(t),np.sin(t)))
            for j in range(len(pts)-1):
                _add_line(scene,pts[j]*.992,pts[j+1]*.992,
                          (60,137,136),76,.63,'sphere-grid',yaw,pitch,center,radius)
    # A 3D orthogonal reference triad, including both + and - hemispheres.
    for axis,rgb in enumerate(COMPONENT_COLORS):
        for sign in (-1,1):
            vec=np.eye(3)[axis]*sign
            _add_line(scene,[0,0,0],vec*.99,rgb,92 if sign>0 else 46,
                      .9,'axis-guide-'+str(axis),yaw,pitch,center,radius)
            _add_dot(scene,vec*.99,rgb,120 if sign>0 else 48,1.1,
                     'axis-tip',yaw,pitch,center,radius)
    # Each frame's construction is precisely additive: O -> X -> XY -> XYZ.
    if data.valid:
        frames=data.stage_xyz[-time_samples:]
        keep=len(frames)
        for i,pts in enumerate(frames):
            age=(i+1)/keep
            # Early samples remain visibly fine but not opaque.
            alpha=int(10+91*age**2.1)
            for k,rgb in enumerate(COMPONENT_COLORS):
                _add_line(scene,pts[k],pts[k+1],rgb,alpha,
                          .75+.85*age,'stage-'+('x','y','z')[k],
                          yaw,pitch,center,radius)
            if i%4==0 or i==keep-1:
                for k,rgb in enumerate(COMPONENT_COLORS):
                    _add_dot(scene,data.independent_xyz[-keep+i,k],rgb,
                             18+130*age**2,1.0+1.05*age,
                             'axis-sample-'+str(k),yaw,pitch,center,radius)
        # Temporal change of the partial sums at each synthesis stage. These
        # curves are sample-locus traces, NOT spatial field lines.
        if show_history:
            offset=len(data.stage_xyz)-keep
            for j in range(keep-1):
                if not data.can_connect[j+offset]:continue
                age=(j+2)/keep
                for stage,rgb in zip((1,2,3),TRACE_COLORS):
                    _add_line(scene,frames[j,stage],frames[j+1,stage],rgb,
                              29+170*age**2,1.1+1.25*age,
                              'temporal-tip-'+str(stage),yaw,pitch,center,radius)
        current=data.stage_xyz[-1]
        # The most recent X / Y / Z contributions remain separate and vivid.
        for k,rgb in enumerate(COMPONENT_COLORS):
            _add_line(scene,current[k],current[k+1],rgb,244,3.0,
                      'latest-component-'+str(k),yaw,pitch,center,radius)
            _add_dot(scene,current[k+1],rgb,242,3.3,
                     'latest-stage-'+str(k),yaw,pitch,center,radius)
        for k,rgb in enumerate(COMPONENT_COLORS):
            endpoint=data.independent_xyz[-1,k]
            if k>0:
                _add_line(scene,[0,0,0],endpoint,rgb,122,1.5,
                          'latest-independent-'+str(k),yaw,pitch,center,radius)
        _add_dot(scene,current[-1],(249,233,190),255,5.5,
                 'latest-result',yaw,pitch,center,radius)
    ref=_build_reference(scene,yaw,pitch,center,radius) if show_brush else None
    scene.sort(key=lambda item:item['depth'])
    return {'scene':scene,'scale_mT':data.scale_mT,
            'latest_mT':data.newest_mT,'reference':ref,
            'yaw_deg':yaw,'pitch_deg':pitch,'center':center,'radius':radius}
