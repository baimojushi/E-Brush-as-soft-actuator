# -*- coding: utf-8 -*-
"""Review gates for E-Brush v7: render identical numeric inputs, never AI art.

This is an engineering QA visualization. The underlying flow is a spatial
presentation of one sensor's time series, not a spatial Maxwell flux map.
"""
from __future__ import annotations
from pathlib import Path
import sys,json,hashlib,math
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'studio'))
sys.path.insert(0,str(ROOT/'tools'))
from preview_flux_interference import demo, background,render_scene,drawtxt,rounded,layer_image,GOLD,MUTED,CLOUD
from hall_flux_interference import build_flux_interference,flux_scene_primitives,AXIS_COLORS,DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG
OUT=ROOT/'preview_v7';OUT.mkdir(exist_ok=True)


def compare(name='intertwine'):
    snap=demo(name);before=build_flux_interference(snap,axis_correction=False);after=build_flux_interference(snap)
    w,h=2010,980
    canvas=background(w,h)
    d=ImageDraw.Draw(canvas,'RGBA')
    drawtxt(d,(35,19),'v3.1 NATURAL BASELINE   /   v7 TRUE XYZ ORGANIC INLETS',27,GOLD,'en')
    drawtxt(d,(35,61),'Identical synthetic 112-frame Hall XYZ, world camera, fixed paper/brush, and 11 lanes',16,MUTED,'en')
    for i,(model,label,sub) in enumerate([
        (before,'v3.1 · ORIGINAL ORGANIC FLOW','History-driven spine + three colored families'),
        (after,'v7 · SIGNED WORLD-AXIS INLETS','Three visible 3D entrance streams; original flowing body preserved'),
    ]):
        x0=20+i*990; x1=x0+975
        rounded(d,(x0,112,x1,914),(5,37,42,227),(65,142,124,150),16)
        drawtxt(d,(x0+22,132),label,20,GOLD,'en')
        drawtxt(d,(x0+22,164),sub,13,MUTED,'en')
        render_scene(canvas,model,(x0+18,195,x1-18,869))
        d=ImageDraw.Draw(canvas,'RGBA')
        xx=x0+28
        for k,(axis_title,col) in enumerate(zip(['Bx / X','By / Y','Bz / Z'],AXIS_COLORS)):
            d.line((xx+210*k,888,xx+210*k+30,888),fill=(*col,235),width=3)
            drawtxt(d,(xx+210*k+39,878),axis_title,14,CLOUD,'en')
        drawtxt(d,(x0+705,878),'TREND',14,GOLD,'en')
    drawtxt(d,(37,942),'Comparison: left and right are direct renderings from the respective real 3D geometry',15,MUTED,'en')
    path=OUT/f'V7_v31_vs_v7_{name}.png'
    canvas.convert('RGB').save(path)
    return path


def crossview():
    model=build_flux_interference(demo('intertwine'))
    w,h=1740,855
    c=background(w,h);d=ImageDraw.Draw(c,'RGBA')
    drawtxt(d,(28,18),'XYZ ORGANIC INLETS    /    SAME 3D GEOMETRY, TWO CAMERAS',26,GOLD,'en')
    drawtxt(d,(30,62),'Main view retains the horizontal front paper edge; oblique view resolves the Y / Z projection ambiguity.',15,MUTED,'en')
    for i,(x0,x1,yaw,pitch,title) in enumerate([(20,855,-90.,35.,'FRONT PAPER VIEW · yaw −90°'),(880,1715,-42.,27.,'OBLIQUE CHECK · yaw −42°')]):
        rounded(d,(x0,122,x1,804),(5,42,43,235),(80,150,125,160),16)
        render_scene(c,model,(x0+16,168,x1-16,767),yaw=yaw,pitch=pitch)
        drawtxt(ImageDraw.Draw(c,'RGBA'),(x0+20,134),title,17,GOLD,'en')
    path=OUT/'V7_Camera_TwoViews.png';c.convert('RGB').save(path)
    return path


def pure_proof():
    from hall_direction_field import DirectionSnapshot
    w,h=1900,730
    c=background(w,h);d=ImageDraw.Draw(c,'RGBA')
    drawtxt(d,(33,20),'PURE AXIS CHECK    /    ACTUAL 3D STRAND FAMILIES',27,GOLD,'en')
    drawtxt(d,(36,62),'Single-axis synthetic input: absent axes must have zero filaments or coupling. Signs are real world-coordinate signs.',16,MUTED,'en')
    for k,(val,label) in enumerate([([.2,0,0],'Bx +X ONLY'),([0,-.2,0],'By −Y ONLY'),([0,0,.2],'Bz +Z ONLY')]):
        n=112
        b=np.tile(val,(n,1)).astype(float)
        mag=np.linalg.norm(b,axis=1);vec=b/mag[:,None]
        s=DirectionSnapshot('ready','synthetic axis proof',n,vec,mag,vec[-1],None,None,None,None)
        model=build_flux_interference(s)
        x0=21+k*628;x1=x0+608
        rounded(d,(x0,116,x1,691),(4,40,42,232),(73,143,125,165),14)
        render_scene(c,model,(x0+10,155,x1-10,645),show_coupling=False,show_axes=tuple(i==k for i in range(3)),show_grid=False)
        drawtxt(ImageDraw.Draw(c,'RGBA'),(x0+18,129),label,18,AXIS_COLORS[k],'en')
        q=model.inlet_ranges[0]
        xx=model.filaments[k,:,q[1]+1]-model.filaments[k,:,q[1]]
        unit=np.sign(b[0,k])*np.eye(3)[k]
        cosines=np.sum(xx*unit,axis=1)/np.linalg.norm(xx,axis=1)
        drawtxt(ImageDraw.Draw(c,'RGBA'),(x0+18,657),f'All {model.lanes} lanes: cos(theta) = {min(cosines):.6f}',14,MUTED,'en')
    path=OUT/'V7_PureAxes_Proof.png';c.convert('RGB').save(path)
    return path


def bare_render(model,w=960,h=700):
    sc=flux_scene_primitives(model,yaw_deg=-90,pitch_deg=35,center=(w/2,h/2-7),radius=270)
    img=background(w,h);blur,sharp=layer_image(img.size,sc)
    img.alpha_composite(blur);img.alpha_composite(sharp)
    return np.asarray(img.convert('RGB'),np.int16)


def acceptance_metrics():
    data={'model':'v7 axis-inlet organic geometry','semantics':'synthetic world Hall XYZ; NOT measured spatial B(x,y,z)',
          'checks':{},'scenarios':{}}
    for name in ('stable','turn','intertwine'):
        s=demo(name)
        base=build_flux_interference(s,axis_correction=False)
        v=build_flux_interference(s)
        df=np.max(np.abs(bare_render(base)-bare_render(v)),axis=2)
        p=[];lanes=[];source2d=[]
        sc=flux_scene_primitives(v,center=(500,350),radius=250)
        for k,a,j in v.inlet_ranges:
            exp=np.sign(v.xyz_mT[a,k])*np.eye(3)[k]
            delta=v.filaments[k,:,a+1]-v.filaments[k,:,a]
            coss=np.sum(delta*exp,axis=1)/np.linalg.norm(delta,axis=1)
            p.append({'axis':'XYZ'[k],'sign':int(np.sign(v.xyz_mT[a,k])),
                      'inlet_samples':int(j-a+1),'min_lane_direction_cosine':float(coss.min()),
                      'max_entry_shift_display':float(np.linalg.norm(v.axis_centers[a:j,k]-base.axis_centers[a:j,k],axis=1).max()),
                      'v31_body_exact_after_join':bool(np.array_equal(v.filaments[k,:,j:],base.filaments[k,:,j:]))})
            lanes.append(float(coss.min()))
        for mark in sc['inlet_annotations']:
            source2d.append({'axis':mark['axis_name'],'world_direction':mark['world_axis'],
                    'projected_7_frame_span_px':float(np.linalg.norm(mark['direction_xy']))})
        data['scenarios'][name]={
            'world_xyz_exact':bool(np.array_equal(base.xyz_mT,v.xyz_mT)),
            'trend_exact':bool(np.array_equal(base.spine_xyz,v.spine_xyz)),
            'eleven_lanes_per_axis':v.lanes==11,
            'sign_verified_real_filament_min_cosine':float(min(lanes)),
            'visible_changed_pixels_over_16_percent':float((df>16).mean()*100),
            'visible_changed_pixels_over_30_percent':float((df>30).mean()*100),
            'inlets':p,'projected_sources':source2d,
        }
    gates=data['checks']
    gates['minimum_changed_pixels_gt16_each_case']=all(x['visible_changed_pixels_over_16_percent']>.6 for x in data['scenarios'].values())
    gates['minimum_3d_lane_cosine_each_case']=all(x['sign_verified_real_filament_min_cosine']>.99999999 for x in data['scenarios'].values())
    gates['unchanged_original_spine_each_case']=all(x['trend_exact'] for x in data['scenarios'].values())
    gates['unchanged_original_organic_body_after_join']=all(all(q['v31_body_exact_after_join'] for q in x['inlets']) for x in data['scenarios'].values())
    gates['visibly_projected_axis_sources_each_case']=all(all(p['projected_7_frame_span_px']>10 for p in x['projected_sources']) for x in data['scenarios'].values())
    data['passed']=all(gates.values())
    p=OUT/'V7_ACCEPTANCE_METRICS.json';p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
    assert data['passed'],gates
    return p,data


def main():
    for name in ('intertwine','stable','turn'):
        print(compare(name))
    print(crossview())
    print(pure_proof())
    path,metrics=acceptance_metrics()
    print(path,'PASSED',metrics['passed'])

if __name__=='__main__':main()
