# -*- coding: utf-8 -*-
"""E-Brush / Flux Interference v7 — visually verifiable three-axis organic inlets.

There are deliberately NO arrowheads, resultant-vector construction segments,
predefined ring vortices, wave phases, nor spatial Maxwell B(x,y,z) claims.

Three signed, amplitude-scaled Bx/By/Bz filament families are placed around a
*virtual history-integrated trend curve*.  This curve is a picture of measured
DIRECTION OVER TIME, not the path of a pen or magnetic field line in a room.

The world-axis inlets are a signed-axis spatial encoding, not measured
incoming magnetic field lines.  Their *source locations* are chosen display
locations, not observations of field origin or motion through space.

The 'interference' is explicitly GRAPHICAL: pairwise overlap of independent
families in their local display cross section produces interweaving threads and
an intensity modifier.  DC Hall axes have no measured optical/wave phase;
this overlap is NOT electromagnetic interference or measured field topology.

All geometry exists in real 3D; a stationary brush and XY paper provide an
illustrative frame; the 3D camera and per-segment back dimming come from v2.
No Qt import, pure NumPy and Python, deterministic for identical inputs.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import math
import numpy as np

try:
    from .hall_direction_field import unit, angular_distance_deg
    from .hall_axis_synthesis import (_add_line, _add_dot, _build_reference,
                                      _cached_camera, _project_fast, project_ortho,
                                      BACK_RGB, BACK_ALPHA)
except ImportError:
    from hall_direction_field import unit, angular_distance_deg
    from hall_axis_synthesis import (_add_line, _add_dot, _build_reference,
                                    _cached_camera, _project_fast, project_ortho,
                                    BACK_RGB, BACK_ALPHA)

AXIS_COLORS = ((65, 230, 201), (112, 166, 248), (250, 185, 96))
TREND_COLOR = (255, 240, 190)
MIX_COLOR = (204, 244, 211)
AXIS_NAMES = ('Bx', 'By', 'Bz')
AXIS_PAIRS = ((0, 1), (0, 2), (1, 2))
# Single source of truth for the three QWidget legend entries.
# Keep the labels bound to their measured-axis colors; do not mix camera
# yaw/pitch (floats) into a zip() iterable in the paint path.
AXIS_LEGEND_ITEMS = (
    ('X  Bx', AXIS_COLORS[0]),
    ('Y  By', AXIS_COLORS[1]),
    ('Z  Bz', AXIS_COLORS[2]),
)

# Paper-first azimuth: observer looks from -Y toward the world XY sheet.
# Camera right = world +X; screen depth of +Y goes upward (away on paper),
# while world +Z follows the fixed brush upward.  Keep this a CAMERA setting;
# never rotate the measured XYZ data or the brush/paper geometry.
DEFAULT_PAPER_YAW_DEG = -90.0
DEFAULT_PAPER_PITCH_DEG = 35.0



@dataclass(frozen=True)
class FluxInterference:
    valid: bool
    xyz_mT: np.ndarray           # N x 3: UNALTERED observed, signed world values
    scale_mT: float              # one fixed shared scale, never per-axis
    can_connect: np.ndarray     # N-1: ONLY real temporally contiguous intervals
    direction: np.ndarray       # N x 3: smoothed, not the raw measurement
    spine_xyz: np.ndarray       # N x 3: virtual history curve, never sensor pose
    axis_centers: np.ndarray    # N x 3 x 3: stream-family centerlines
    filaments: np.ndarray       # 3 x lanes x N x 3: actual 3D curves
    axis_fraction: np.ndarray   # N x 3: abs(Bk)/one common scale
    pair_overlap: np.ndarray    # N x 3: DATA-BASED graphical strand overlap
    mixing: np.ndarray          # N: visual, normalized graphical overlap
    trend_energy: np.ndarray    # N: |B|/one common scale
    inlet_ranges: tuple = ()         # (axis, start, stop) processed inlet windows
    inlet_signs: tuple = ()          # measured sign at inlet source, 0 when absent

    @property
    def newest_mT(self):
        return self.xyz_mT[-1] if len(self.xyz_mT) else None

    @property
    def lanes(self):
        return self.filaments.shape[1]


def _empty(lanes=11):
    return FluxInterference(False, np.empty((0, 3)), 1.,
                            np.empty((0,), dtype=bool),
                            np.empty((0, 3)), np.empty((0, 3)),
                            np.empty((0, 3, 3)), np.empty((3, lanes, 0, 3)),
                            np.empty((0, 3)), np.empty((0, 3)),
                            np.empty(0), np.empty(0))


def segments(gates, n):
    """Yield closed [start, stop) segments; no smoothing across gated gaps."""
    if n < 1:
        return
    a = 0
    for i, can in enumerate(gates):
        if not can:
            yield a, i+1
            a = i+1
    yield a, n


def _smooth_without_bridges(values, gate, sigma=2.2):
    out = np.empty_like(values)
    for start, stop in segments(gate, len(values)):
        v = values[start:stop]
        n = len(v)
        for i in range(n):
            lo=max(0, i-7); hi=min(n, i+8)
            dx=np.arange(lo,hi,dtype=float)-i
            w=np.exp(-.5*(dx/sigma)**2)
            out[start+i]=(w[:,None]*v[lo:hi]).sum(axis=0)/w.sum()
    return out


def _parallel_transport_frame(tangents):
    """No fixed sinusoidal twist: the local frame turns ONLY when data turns."""
    n=len(tangents)
    u=np.empty((n,3),float);v=np.empty((n,3),float)
    first=tangents[0]
    target=np.eye(3)[int(np.argmin(np.abs(first)))]
    u[0]=unit(target-np.dot(target,first)*first)
    v[0]=unit(np.cross(first,u[0]))
    for i in range(1,n):
        ti=tangents[i]
        candidate=u[i-1]-np.dot(u[i-1],ti)*ti
        if np.linalg.norm(candidate)<1e-7:
            candidate=np.cross(v[i-1],ti)
        u[i]=unit(candidate)
        if np.dot(u[i],u[i-1])<0:
            u[i]*=-1
        v[i]=unit(np.cross(ti,u[i]))
    return u,v



def _bezier7(ctrl, count):
    """Degree-7 Bézier in 3D, with exact endpoint tangent & acceleration."""
    from math import comb
    u=np.linspace(0.,1.,int(count))
    out=np.zeros((len(u),3),float)
    for j in range(8):
        out+= (comb(7,j)*u**j*(1.-u)**(7-j))[:,None]*ctrl[j]
    return out


def _organic_axis_inlets(baseline_centers, baseline_filaments, xyz, common_scale,
                         gates, *, min_run=24, window_fraction=.39,
                         required_fraction=.018):
    """Synthesize three *visible* signed world-axis inlets into a v3.1 flow.

    Unlike the v6 subpixel tangent graft, each family gets an independently
    oriented 3D curved entrance. These inlet curves occupy ~40% of each valid
    history episode and preserve every original v3.1 vertex after the join.
    All 11 filament lanes share the correct signed INITIAL world-axis tangent,
    not just their invisible centerline.  Endpoint value/1st/2nd derivative
    are matched to the original historical centerline, and lane offsets blend
    back to the ORIGINAL material with a zero-slope transition.

    This is an explicit DATA-TO-VISUAL mapping, not real spatial B(x,y,z).
    """
    n=len(xyz); lanes=baseline_filaments.shape[1]
    centers=np.array(baseline_centers,dtype=float,copy=True)
    filaments=np.array(baseline_filaments,dtype=float,copy=True)
    basis=np.eye(3)
    windows=[]; measured_sign=[0,0,0]
    for start,stop in segments(gates,n):
        if stop-start<min_run: continue
        for k in range(3):
            active=np.flatnonzero(np.abs(xyz[start:stop,k])/common_scale>=required_fraction)
            if not len(active):continue
            a=start+int(active[0]); available=stop-a
            if available<min_run:continue
            j=a+min(52,max(22,int(round(available*window_fraction))))
            if j>=stop-3: j=stop-4
            if j-a<20:continue
            m=j-a
            sign=1 if xyz[a,k]>0 else -1
            axis=basis[k]*sign
            mean_fraction=float(np.mean(np.clip(np.abs(xyz[a:j+1,k])/common_scale,0.,1.)))
            length=.40+.32*np.sqrt(mean_fraction)
            E=baseline_centers[j,k]
            # Distributed axis-end location, with a small measured-history
            # transverse memory to avoid a stiff cartesian pipe. It does NOT
            # change the inlet tangent which remains sign(Bk)*world_axis_k.
            old_start=baseline_centers[a,k]
            transverse=(old_start-E)-np.dot(old_start-E,axis)*axis
            S=E-length*axis+.16*transverse
            q=np.empty((8,3),float)
            q[0]=S
            # Equal first 2 control-polygon edges => zero initial curvature.
            start_speed=1.10*length
            q[1]=S+axis*(start_speed/7.)
            q[2]=S+axis*(2*start_speed/7.)
            # Match end derivative and acceleration of ORIGINAL 3D geometry.
            D=m*(baseline_centers[j,k]-baseline_centers[j-1,k])
            DD=m*m*(baseline_centers[j,k]-2*baseline_centers[j-1,k]+baseline_centers[j-2,k])
            q[7]=E
            q[6]=q[7]-D/7.
            q[5]=DD/42.-q[7]+2*q[6]
            # Historic path exerts gentle nonperiodic attraction, while the
            # 3-axis end conditions still control entrance and join.
            linear3=q[2]+.34*(q[5]-q[2])
            linear4=q[2]+.69*(q[5]-q[2])
            q[3]=.87*linear3+.13*baseline_centers[a+m//3,k]
            q[4]=.87*linear4+.13*baseline_centers[a+2*m//3,k]
            curve=_bezier7(q,m+1)
            # FIRST DISCRETE SEGMENT must also be EXACTLY axis-aligned.
            first_step=np.dot(curve[1]-curve[0],axis)
            assert first_step>0
            curve[1]=curve[0]+first_step*axis
            # Keep anchor / 1st / 2nd derivatives coherent with baseline.
            assert np.linalg.norm(curve[-1]-E)<1e-10
            centers[a:j+1,k]=curve
            # Parallel-transport cross-section backward from the v3.1 merge.
            tangent=np.gradient(curve,axis=0)
            tangent=tangent/np.maximum(np.linalg.norm(tangent,axis=1,keepdims=True),1e-12)
            tangent[0]=axis;tangent[1]=axis
            tangent[-1]=D/max(np.linalg.norm(D),1e-12)
            first_lane=baseline_filaments[k,0,j]-baseline_centers[j,k]
            sec=first_lane-np.dot(first_lane,tangent[-1])*tangent[-1]
            if np.linalg.norm(sec)<1e-8:
                ref=basis[(k+1)%3];sec=ref-np.dot(ref,tangent[-1])*tangent[-1]
            us=np.empty((m+1,3),float);vs=np.empty((m+1,3),float)
            us[-1]=sec/np.linalg.norm(sec)
            vs[-1]=np.cross(tangent[-1],us[-1]); vs[-1]/=np.linalg.norm(vs[-1])
            for jj in range(m-1,-1,-1):
                v=us[jj+1]-np.dot(us[jj+1],tangent[jj])*tangent[jj]
                if np.linalg.norm(v)<1e-7: v=np.cross(vs[jj+1],tangent[jj])
                us[jj]=v/np.linalg.norm(v)
                vs[jj]=np.cross(tangent[jj],us[jj]);vs[jj]/=np.linalg.norm(vs[jj])
            # Spreads remain tied to the original per-axis, shared-scale Hall
            # magnitude; only the entrance orientation is replaced.
            for lane in range(lanes):
                # Original lane phase at the join (v3.1 preserved thereafter).
                orig=baseline_filaments[k,lane,j]-E
                phase=np.arctan2(np.dot(orig,vs[-1]),np.dot(orig,us[-1]))
                radius=np.linalg.norm(baseline_filaments[k,lane,a:j+1]-baseline_centers[a:j+1,k],axis=1)
                # Constant-radius first two samples => exact signed tangent
                # for *every filament*, not just centerline.
                radius[:min(3,len(radius))]=radius[0]
                offsets=radius[:,None]*(np.cos(phase)*us+np.sin(phase)*vs)
                off_old=baseline_filaments[k,lane,a:j+1]-baseline_centers[a:j+1,k]
                qfade=np.clip((np.linspace(0.,1.,m+1)-.70)/.30,0.,1.)
                smooth=qfade*qfade*qfade*(10.+qfade*(-15.+6*qfade))
                offsets=(1.-smooth[:,None])*offsets+smooth[:,None]*off_old
                offsets[1]=offsets[0] # exact projected direction at first sample
                filaments[k,lane,a:j+1]=curve+offsets
            windows.append((k,a,j))
            measured_sign[k]=sign
    return centers,filaments,tuple(windows),tuple(measured_sign)

def build_flux_interference(snapshot, *, scale_mT=None, max_history=120,
                            lanes=11, step_angle_deg=12.0,
                            step_amplitude_ratio=.25, smoothing=2.2,
                            axis_correction=True):
    """Build rich 3D geometry from valid Hall/IMU time samples.

    The v3.1 natural trend and 11-lane MAIN organic body are untouched after
    each inlet join. Independent signed world-axis C2 entrance streamlets are
    added as integrated beginning sections, including all real filament lanes.
    axis_correction=False reproduces the v3.1 baseline exactly.
    """
    if not snapshot.drawable:
        return _empty(lanes)
    if lanes < 3 or lanes > 32:
        raise ValueError('lanes must be in [3, 32]')
    dirs=np.asarray(snapshot.directions[-max_history:],dtype=float)
    mags=np.asarray(snapshot.magnitudes_mT[-max_history:],dtype=float)
    if dirs.ndim!=2 or dirs.shape[1]!=3 or mags.ndim!=1 or len(dirs)!=len(mags):
        raise ValueError('invalid world-direction history dimensions')
    if len(dirs)<2 or not np.isfinite(dirs).all() or not np.isfinite(mags).all():
        raise ValueError('invalid or non-finite world-history')
    if np.any(mags < 0) or np.any(np.linalg.norm(dirs,axis=1)<.99):
        raise ValueError('invalid signed magnitude or missing unit direction')
    if np.any(np.abs(np.linalg.norm(dirs,axis=1)-1.) > .01):
        raise ValueError('world directions are not unit length')
    xyz=dirs*mags[:,None]                # exact reconstruction, never per-axis normalization
    if np.max(mags)<=1e-10:
        return _empty(lanes)
    actual_max=float(np.max(np.linalg.norm(xyz,axis=1)))
    scale=max(actual_max*1.10, float(scale_mT) if scale_mT is not None else 0.)
    if not np.isfinite(scale) or scale <= 0.:
        raise ValueError('invalid shared display scale')
    gate=(angular_distance_deg(dirs[:-1],dirs[1:])<=step_angle_deg)&(
         np.linalg.norm(np.diff(xyz,axis=0),axis=1)/scale<=step_amplitude_ratio)

    # Only DIRECTION is filtered for trend extraction, separately per continuous run.
    smooth_xyz=_smooth_without_bridges(xyz,gate,sigma=smoothing)
    # Near cancellation in a segment, use the observed direction at that sample.
    smag=np.linalg.norm(smooth_xyz,axis=1)
    tangent=np.where((smag>1e-12)[:,None],
                     smooth_xyz / np.maximum(smag[:,None],1e-12), dirs)
    tangent=unit(tangent)
    uu,vv=_parallel_transport_frame(tangent)
    n=len(xyz)

    # A 3D integral curve of B(t)'s smoothed direction. This is an aesthetic
    # virtual history path, with dimensionless distance, NOT a spatial scan.
    # Equal sample spacing does not claim uniform sensor sampling intervals.
    increment=1.48/max(n-1,1)
    path=np.zeros((n,3),float)
    for i in range(1,n):
        mid=tangent[i-1]+tangent[i]
        direction=unit(mid) if np.linalg.norm(mid)>1e-8 else tangent[i]
        path[i]=path[i-1]+increment*direction
    if bool(np.all(gate)):
        # Preserve the v3.1 visual result bit-for-bit on continuous history.
        path-=.5*(path[0]+path[-1])
        path+=np.array([-.115,.095,.055])
    else:
        # A discontinuity is NOT a vector-step linking two Hall episodes.
        # Rebuild each run in its own independent virtual display anchor.
        # In particular, changing a later run cannot translate or rescale an
        # earlier run; no future samples leak into older stream geometry.
        for run_idx,(a,b) in enumerate(segments(gate,n)):
            local=np.zeros((b-a,3),float)
            for j in range(1,b-a):
                mid=tangent[a+j-1]+tangent[a+j]
                direction=unit(mid) if np.linalg.norm(mid)>1e-8 else tangent[a+j]
                local[j]=local[j-1]+increment*direction
            local-=.5*(local[0]+local[-1])
            local+=np.array([-.115+.12*run_idx,
                              .095-.08*run_idx,
                              .055+.035*run_idx])
            path[a:b]=local

    magnitude=np.linalg.norm(xyz,axis=1)
    frac=np.abs(xyz)/scale
    # Project the *real Cartesian axis directions* onto the local plane normal
    # to the trend, preserving signs in a signed lateral displacement.
    radial=np.empty((n,3,3),float)
    identity=np.eye(3)
    for i in range(n):
        for k in range(3):
            q=identity[k]-np.dot(identity[k],tangent[i])*tangent[i]
            if np.linalg.norm(q)<.15:
                phi=2*math.pi*k/3
                q=uu[i]*math.cos(phi)+vv[i]*math.sin(phi)
            radial[i,k]=unit(q)

    # A DISPLAY-SPACE synthesis progression: at older samples each color has
    # a separate Cartesian-axis feeder; near the newest sample they approach
    # the one joint trend curve. This is a graphical construction, NOT evidence
    # of three spatial magnetic streams converging around the brush.
    fraction_time=np.linspace(0.,1.,n)
    feeder_envelope=(1.-fraction_time)**1.12
    axial_feeder=.83*feeder_envelope[:,None,None]*(xyz/scale)[:,:,None]*identity[None,:,:]
    signed_radial=.23*(xyz/scale)[:,:,None]*radial
    axis_centers=path[:,None,:]+axial_feeder+signed_radial

    # Turning a real direction rotates the section of each strand family;
    # there is no arbitrary oscillation or time-varying 'wave phase'. For
    # stable B, the section orientation is constant. Strong turning creates
    # organic crossings that remain directly traceable to the source history.
    heading=np.unwrap(np.arctan2(tangent[:,1],tangent[:,0]))
    pitch_angle=np.arctan2(tangent[:,2],np.linalg.norm(tangent[:,:2],axis=1))
    visual_turn=.82*(heading-heading[0])+.42*(pitch_angle-pitch_angle[0])
    filaments=np.empty((3,lanes,n,3),float)
    for k in range(3):
        spread=(.008+.166*np.sqrt(frac[:,k]))*(.80+.20*feeder_envelope)
        for lane in range(lanes):
            angle=2.*math.pi*(lane+.5)/lanes+visual_turn
            lateral=np.cos(angle)[:,None]*uu+np.sin(angle)[:,None]*vv
            filaments[k,lane]=axis_centers[:,k]+spread[:,None]*lateral

    inlet_ranges=();inlet_signs=()
    if axis_correction:
        axis_centers,filaments,inlet_ranges,inlet_signs = _organic_axis_inlets(
            axis_centers,filaments,xyz,scale,gate)

    overlap=np.zeros((n,3),float)
    # Pairwise Gaussian OVERLAP in real 3D of axis family cross sections.
    # It is a GRAPHICAL interference proxy, not electromagnetic wave phase.
    sigma_overlap=.29
    for pair_idx,(j,k) in enumerate(AXIS_PAIRS):
        separation=np.linalg.norm(axis_centers[:,j]-axis_centers[:,k],axis=1)
        overlap[:,pair_idx]=np.sqrt(frac[:,j]*frac[:,k])*np.exp(
            -.5*(separation/sigma_overlap)**2)
    mix=np.clip(overlap.sum(axis=1)/1.25,0,1)

    return FluxInterference(True,xyz.copy(),scale,gate,tangent,path,
                            axis_centers,filaments,frac,overlap,mix,
                            magnitude/scale,inlet_ranges,inlet_signs)


def _line(scene, a,b,rgb,alpha,width,tag,yaw,pitch,center,radius):
    _add_line(scene,a,b,rgb,alpha,width,tag,yaw,pitch,center,radius)


def _polyline(scene, xyz, gates, rgb, alpha, width, tag,
              yaw, pitch, center, radius):
    """Batch project real 3D segments and split at camera depth=0 exactly.

    Unlike a Qt 2D approximation, the output is depth-sorted true 3D segment
    commands with one per-piece front/back shading. Batch projection avoids a
    per-segment camera matrix/many NumPy allocations; preserves EVERY sample.
    """
    pts=np.asarray(xyz,float)
    if len(pts)<2:return
    mask=np.asarray(gates,bool)
    if len(mask)!=len(pts)-1:raise ValueError('polyline gate length mismatch')
    if not np.any(mask):return
    alpha_arr=np.broadcast_to(np.asarray(alpha,float),len(mask))[mask]
    width_arr=np.broadcast_to(np.asarray(width,float),len(mask))[mask]
    a=pts[:-1][mask];b=pts[1:][mask]
    camera=_cached_camera(float(yaw),float(pitch))
    va=a@camera.T;vb=b@camera.T
    da=va[:,2];db=vb[:,2]
    cross=((da < -1e-10)&(db > 1e-10))|((da > 1e-10)&(db < -1e-10))
    frac=np.zeros(len(a),float)
    frac[cross]=da[cross]/(da[cross]-db[cross])
    mid=a+frac[:,None]*(b-a)
    vm=va+frac[:,None]*(vb-va)
    def screen(q):
        persp=4.4/(4.4-q[2])
        return np.array([center[0]+radius*q[0]*persp,
                         center[1]-radius*q[1]*persp],float)
    front_rgb=tuple(int(np.clip(c,0,255)) for c in rgb)
    back_rgb=tuple(int(np.clip(c*BACK_RGB,0,255)) for c in rgb)
    for i in range(len(a)):
        if not cross[i]:
            if np.linalg.norm(b[i]-a[i])<1e-9:continue
            front=da[i]+db[i]>=0.
            rgba=(front_rgb if front else back_rgb)+(
                int(np.clip(alpha_arr[i]*(1 if front else BACK_ALPHA),0,255)),)
            scene.append({'kind':'line','xy':np.stack((screen(va[i]),screen(vb[i]))),
                'depth':float((da[i]+db[i])*.5),'rgba':rgba,'width':float(width_arr[i]),
                'tag':tag,'back':not front,'xyz':np.stack((a[i],b[i]))})
        else:
            for ax,bx,pa,pb,front in ((a[i],mid[i],va[i],vm[i],da[i]>=0),
                                      (mid[i],b[i],vm[i],vb[i],db[i]>=0)):
                if np.linalg.norm(bx-ax)<1e-9:continue
                rgba=(front_rgb if front else back_rgb)+(
                    int(np.clip(alpha_arr[i]*(1 if front else BACK_ALPHA),0,255)),)
                scene.append({'kind':'line','xy':np.stack((screen(pa),screen(pb))),
                    'depth':float((pa[2]+pb[2])*.5),'rgba':rgba,
                    'width':float(width_arr[i]),'tag':tag,
                    'back':not front,'xyz':np.stack((ax,bx))})


def _guide_rings(scene,yaw,pitch,center,radius):
    # The transparent rings are STATIC axis-orientation cues, not field lines.
    theta=np.linspace(0,2*math.pi,73)
    for plane,scale in (('xy',.98),('xz',.98),('yz',.98)):
        if plane=='xy':
            pts=np.stack((scale*np.cos(theta),scale*np.sin(theta),theta*0),axis=1)
        elif plane=='xz':
            pts=np.stack((scale*np.cos(theta),theta*0,scale*np.sin(theta)),axis=1)
        else:
            pts=np.stack((theta*0,scale*np.cos(theta),scale*np.sin(theta)),axis=1)
        for a,b in zip(pts[:-1],pts[1:]):
            _line(scene,a,b,(37,112,106),50,.53,'reference-sphere',yaw,pitch,center,radius)


def flux_scene_primitives(data, *, yaw_deg=DEFAULT_PAPER_YAW_DEG,
                          pitch_deg=DEFAULT_PAPER_PITCH_DEG,
                          center=(430.,290.), radius=235.,
                          show_history=True, show_brush=True,
                          show_grid=True, show_coupling=True,
                          show_axes=(True,True,True), max_samples=120):
    """Depth-sorted painter commands. Front/back per 3D LINE SEGMENT.

    `xyz` coordinates are dimensionless history-display coordinates. The
    stationary paper uses the same world XYZ direction basis but is illustrative.
    """
    yaw,pitch=float(yaw_deg),float(pitch_deg)
    scene=[]
    if show_grid:
        _guide_rings(scene,yaw,pitch,center,radius)
    if data.valid:
        n=len(data.xyz_mT)
        first=max(0,n-(max_samples if show_history else min(28,max_samples)))
        # Add continuous component filament paths; across discontinuities keep
        # the two sides separate, never smuggle in a fake bridge.
        age=(np.arange(n-1)+1)/n
        for k,rgb in enumerate(AXIS_COLORS):
            if not show_axes[k]:
                continue
            strength=np.minimum(data.axis_fraction[:-1,k],data.axis_fraction[1:,k])
            mask=data.can_connect.copy()
            mask[:first]=False
            mask &= strength>=.0025   # no phantom family for absent components
            alpha=np.minimum(245,(46+195*age**.72)*(
                .34+.85*np.sqrt(strength)))
            # Entry must be perceptible in the real camera, not mathematically
            # correct but hidden in nearly invisible oldest history pixels.
            for inlet_k,a,j in data.inlet_ranges:
                if inlet_k==k:
                    ids=np.arange(n-1)
                    entry=(ids>=a)&(ids<j)
                    # Slightly enhanced, soft feathering (not opaque pipes).
                    fade=np.clip((j-ids)/max(1.,j-a),0.,1.)
                    alpha=np.where(entry,np.maximum(alpha,
                              (127+55*np.sqrt(strength))*fade**.38 +
                              alpha*(1.-fade**.38)),alpha)
            for lane in range(data.lanes):
                width=(.8+.83*strength)*(1.04 if lane==0 else .91)
                _polyline(scene,data.filaments[k,lane],mask,rgb,alpha,width,
                          'axis-bundle-'+str(k),yaw,pitch,center,radius)
            # Subtle crest from the newest 16 actual samples; no arrowheads.
            crest=mask.copy()
            crest[:max(first,n-17)]=False
            _polyline(scene,data.axis_centers[:,k],crest,rgb,
                      80+140*data.axis_fraction[:-1,k],1.45,
                      'axis-crest-'+str(k),yaw,pitch,center,radius)
            # A precise visible central thread traces the signed, 3D inlet,
            # with its real camera back-dimming still applied.
            for inlet_k,a,j in data.inlet_ranges:
                if inlet_k != k:continue
                entry=mask.copy();entry[:a]=False;entry[j:]=False
                _polyline(scene,data.axis_centers[:,k],entry,rgb,
                          135+72*data.axis_fraction[:-1,k],1.38,
                          'axis-inlet-'+str(k),yaw,pitch,center,radius)

        if show_coupling:
            for ip,(j,k) in enumerate(AXIS_PAIRS):
                if not (show_axes[j] and show_axes[k]):continue
                # Three paired braided threads; their shared center-of-mass
                # is determined by the *measured* relative axis amplitudes.
                # If one axis changes relative dominance, these threads
                # visibly exchange sides; for constant B they stay untwisted.
                # This is a visual interference pattern, not Hall phase data.
                pair_color=tuple(int(.54*AXIS_COLORS[j][c]+.46*AXIS_COLORS[k][c])
                                for c in range(3))
                relative=(data.axis_fraction[:,j]-data.axis_fraction[:,k]) / (
                    data.axis_fraction[:,j]+data.axis_fraction[:,k]+1e-9)
                balance=.50+.32*np.tanh(2.7*relative)
                strength=np.minimum(data.pair_overlap[:-1,ip],
                                    data.pair_overlap[1:,ip])
                mixmask=data.can_connect.copy()
                mixmask[:first]=False
                mixmask &= strength>=.029
                intensity=np.minimum(1.,strength/.19)
                for lane_shift in (-.24,0.,.24):
                    blend=np.clip(balance+lane_shift,.055,.945)
                    strand=((1-blend[:,None])*data.axis_centers[:,j]+
                            blend[:,None]*data.axis_centers[:,k])
                    _polyline(scene,strand,mixmask,pair_color,
                              70+159*np.sqrt(intensity),1.05+.58*intensity,
                              'coupling-'+str(ip),yaw,pitch,center,radius)
                # Real geometric cross-weft marks regions of overlapping
                # measured contributions. Density/intensity is overlap driven.
                for i in range(first+2,n,5):
                    if not (data.can_connect[i-1] and data.can_connect[i-2]):continue
                    strength=data.pair_overlap[i,ip]
                    if strength<.035:continue
                    intensity=min(1.,strength/.19)
                    alpha=round(38+147*intensity)
                    aa=data.axis_centers[i,j]
                    bb=data.axis_centers[i,k]
                    middle=.41*aa+.41*bb+.18*data.spine_xyz[i]
                    _line(scene,aa,middle,MIX_COLOR,alpha,1.0,
                          'interference-weft',yaw,pitch,center,radius)
                    _line(scene,middle,bb,MIX_COLOR,alpha,1.0,
                          'interference-weft',yaw,pitch,center,radius)

        # One continuous (per valid run) TREND SPINE, visually dominant.
        # Its path is defined by the smoothed measured WORLD XYZ directions.
        trendmask=data.can_connect.copy()
        trendmask[:first]=False
        energy=.5*(data.trend_energy[:-1]+data.trend_energy[1:])
        mix=.5*(data.mixing[:-1]+data.mixing[1:])
        # Glow and precision spine share IDENTICAL projected 3D coordinates.
        glow=(38+116*mix)*(.58+.42*age)
        core=np.minimum(255,(166+88*age)*(.56+.55*energy))
        _polyline(scene,data.spine_xyz,trendmask,(123,231,194),
                  glow,8.2+5.1*mix,'trend-halo',yaw,pitch,center,radius)
        _polyline(scene,data.spine_xyz,trendmask,TREND_COLOR,
                  core,2.5+2.5*mix,'trend-spine',yaw,pitch,center,radius)
        # Highlight the latest actual observation, on the trend path only;
        # never an arrowhead or fabricated direction source.
        _add_dot(scene,data.spine_xyz[-1],TREND_COLOR,238,3.2,
                 'trend-current',yaw,pitch,center,radius)
    ref=_build_reference(scene,yaw,pitch,center,radius) if show_brush else None
    paper_orientation=None
    if ref is not None:
        # The fixed -Y side of the sheet faces the camera in DEFAULT view.
        # It is a spatial landmark, NOT an axis-vector arrow or Hall sample.
        # Keep the paper reference readable even when it lies behind the
        # sphere equator; dimming still applies to ALL magnetic data strokes.
        paper=np.asarray(ref['paper'],float)
        near_edge=paper[:2]
        near_xy,near_depth=project_ortho(near_edge,yaw,pitch,center=center,radius=radius)
        scene.append({'kind':'line','xy':near_xy,
                      'depth':float(np.mean(near_depth))+.0003,
                      'rgba':(211,217,201,248),'width':2.55,
                      'tag':'paper-front-rim','back':False,'xyz':near_edge.copy()})
        # Orthographic anchors let Qt and offline previews draw identical
        # direction labels at the appropriate physical landmarks.
        anchors=np.asarray([paper[:2].mean(axis=0), # near center: -Y
                            paper[2:].mean(axis=0), # far center: +Y
                            paper[1],               # near right: +X
                            [0.,0.,.83]],float)    # top of brush: +Z
        anchor_xy,anchor_depth=project_ortho(anchors,yaw,pitch,
                                             center=center,radius=radius)
        paper_orientation={
            'front_edge_xy':near_xy,
            'anchors_xy':anchor_xy,
            'anchors_depth':anchor_depth,
            'world_labels':('near -Y','far +Y','right +X','up +Z'),
            'front_side_world': '-Y',
            'default_aligned':(abs((yaw-DEFAULT_PAPER_YAW_DEG+180.)%360.-180.)<1e-6
                                and abs(pitch-DEFAULT_PAPER_PITCH_DEG)<1e-6),
        }
    # Screen-readable provenance anchors: these are LABEL metadata, not
    # magnetic arrowheads or extra field-line geometry. The two points used
    # for each label come directly from the 3D inlet centerline vertices.
    inlet_annotations=[]
    if data.valid and show_history:
        for k,a,j in data.inlet_ranges:
            if not show_axes[k]:continue
            sample=min(a+7,j)
            pts=np.stack([data.axis_centers[a,k],data.axis_centers[sample,k]])
            projected,depth=project_ortho(pts,yaw,pitch,center=center,radius=radius)
            sign=data.inlet_signs[k] if k<len(data.inlet_signs) else 0
            inlet_annotations.append({
                'axis':k,'axis_name':AXIS_NAMES[k],
                'world_axis':('+' if sign>0 else '-')+'XYZ'[k],
                'source_xy':projected[0],'direction_xy':projected[1]-projected[0],
                'source_depth':float(depth[0]),'source_xyz':pts[0].copy()})
    scene.sort(key=lambda item:item['depth'])
    return {'scene':scene,'reference':ref,'paper_orientation':paper_orientation,
            'inlet_annotations':tuple(inlet_annotations),
            'latest_mT':data.newest_mT,
            'scale_mT':data.scale_mT,'axis_inlets':data.inlet_ranges,'yaw_deg':yaw,'pitch_deg':pitch,
            'center':center,'radius':radius,
            'scientific_semantics':'time-integrated virtual direction trend; graphical strand overlap, not spatial magnetic B(x,y,z)'}
