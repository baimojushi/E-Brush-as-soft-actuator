# -*- coding: utf-8 -*-
"""Render v7 using the SAME numpy 3D geometry and projection as Qt.

Synthetic scenarios are explicitly labeled: this is not measured B(x,y,z).
No AI generated imagery; the stream line vertices come from build_flux_interference.
"""
from __future__ import annotations
from pathlib import Path
import math
import sys
import numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageFont
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'studio'))
from hall_direction_field import DirectionSnapshot
from hall_flux_interference import (build_flux_interference,flux_scene_primitives,
                                    AXIS_COLORS, AXIS_NAMES, TREND_COLOR,
                                    DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG)

OUT=ROOT/'preview_v7'
OUT.mkdir(exist_ok=True)
GOLD=(244,204,139);CLOUD=(188,218,209);MUTED=(129,173,164)
FONTS={
 'sans':'/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
 'bold':'/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
 'en':'/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
}


def font(size=16,face='sans'):
    try:return ImageFont.truetype(FONTS[face],int(size))
    except OSError:return ImageFont.load_default()


def drawtxt(d,xy,text,size=16,col=CLOUD,face='sans',anchor=None):
    d.text(tuple(map(int,xy)),str(text),font=font(size,face),fill=(*col,255),anchor=anchor)


def rounded(d, box, fill, line=None, radius=14, width=1):
    d.rounded_rectangle(box,radius,fill=fill,outline=line,width=width)


def demo(name='turn'):
    n=112;t=np.linspace(0,1,n)
    if name=='stable':
        b=np.repeat(np.array([[.183,-.127,.094]],float),n,axis=0)
    elif name=='turn':
        # Illustrative sustained measured-looking turn, NOT real device data.
        a=-1.10+2.65*t
        b=np.stack((.177*np.cos(a)+.025, -.18*np.sin(a)+.012,
                    .10*np.cos(a*.79-.42)+.075),axis=1)
    elif name=='intertwine':
        a=-1.2+2.85*t
        b=np.stack((.125+.092*np.sin(a*1.4),
                    -.078+.094*np.cos(a*2.2),
                    .095+.084*np.sin(a*1.72+1.3)),axis=1)
    elif name=='break':
        b=np.repeat(np.array([[.18,-.12,.09]]),n,axis=0).astype(float)
        b[57:]=[-.12,.13,-.02]    # jump must NOT be connected
    elif name=='off':
        return DirectionSnapshot('waiting','invalid Hall world reference',0,
                                 np.empty((0,3)),np.empty(0),None,None,None,None,None)
    else: raise ValueError(name)
    mags=np.linalg.norm(b,axis=1)
    d=b/mags[:,None]
    return DirectionSnapshot('ready','synthetic demonstration',n,d,mags,
                              d[-1],d.mean(axis=0)/np.linalg.norm(d.mean(axis=0)),
                              float(mags.mean()),None,None)


def layer_image(size,scene,bloom=True):
    """Pillow renderer of SAME camera-space primitives; alpha/glow post-pass only."""
    w,h=size
    sharp=Image.new('RGBA',(w,h),(0,0,0,0));dr=ImageDraw.Draw(sharp,'RGBA')
    glow=Image.new('RGBA',(w,h),(0,0,0,0));dg=ImageDraw.Draw(glow,'RGBA')
    for item in scene['scene']:
        kind=item['kind']; color=tuple(item['rgba']);tag=item['tag']
        if kind=='line':
            xy=[tuple(float(v) for v in row) for row in item['xy']]
            width=max(1,round(item['width']))
            if tag.startswith(('axis-bundle','axis-crest','trend-spine','coupling')):
                gg=(*color[:3],min(110,round(color[3]*.62)))
                dg.line(xy,fill=gg,width=max(3,width*5),joint='curve')
            dr.line(xy,fill=color,width=width,joint='curve')
        elif kind=='dot':
            x,y=item['xy'];r=float(item['width'])
            dr.ellipse((x-r,y-r,x+r,y+r),fill=color)
        elif kind=='polygon':
            dr.polygon([tuple(map(float,pt)) for pt in item['xy']],fill=color)
    return (glow.filter(ImageFilter.GaussianBlur(9)) if bloom else glow),sharp


def render_scene(canvas,model,rect,yaw=DEFAULT_PAPER_YAW_DEG,
                 pitch=DEFAULT_PAPER_PITCH_DEG,show_coupling=True,
                 show_axes=(True,True,True),show_grid=True):
    l,t,r,b=rect
    cc=((l+r)*.5,(t+b)*.51)
    # World camera shared with native Qt; actual 3D depth and orthographic paper.
    radius=min((r-l)*.43,(b-t)*.49)
    scene=flux_scene_primitives(model,yaw_deg=yaw,pitch_deg=pitch,
           center=cc,radius=radius,show_coupling=show_coupling,
           show_axes=show_axes,show_grid=show_grid)
    blur,sharp=layer_image(canvas.size,scene)
    canvas.alpha_composite(blur)
    canvas.alpha_composite(sharp)
    # A minimal label sits by the measured-axis virtual entry source.
    if abs(yaw-DEFAULT_PAPER_YAW_DEG)<1e-7 and abs(pitch-DEFAULT_PAPER_PITCH_DEG)<1e-7:
        d=ImageDraw.Draw(canvas,'RGBA')
        for mark in scene.get('inlet_annotations',()):
            k=int(mark['axis']);px,py=map(float,mark['source_xy'])
            if not (l+12 <= px <= r-72 and t+28 <= py <= b-30):continue
            col=AXIS_COLORS[k]
            d.ellipse((px-2,py-2,px+2,py+2),fill=(*col,235))
            dx,dy=[(-72,21),(-66,-12),(-68,27)][k]
            drawtxt(d,(px+dx,py+dy),mark['axis_name']+' '+mark['world_axis'],13,col,'en')
    orientation=scene.get('paper_orientation')
    if orientation is not None and orientation['default_aligned']:
        d=ImageDraw.Draw(canvas,'RGBA')
        pts=orientation['anchors_xy']
        right,far,up=pts[2],pts[1],pts[3]
        drawtxt(d,(right[0]+12,right[1]-6),'+X / FRONT -Y',13,(219,214,184),'en')
        drawtxt(d,(far[0]+13,far[1]-25),'+Y / FAR',13,(180,205,200),'en')
        drawtxt(d,(up[0]+13,up[1]-18),'+Z / BRUSH',13,(189,207,205),'en')
    return scene


def background(w,h):
    y=np.linspace(0,1,h)[:,None]
    x=np.linspace(0,1,w)[None,:]
    fog=np.exp(-((x-.61)**2/.11+(y-.44)**2/.22))
    arr=np.zeros((h,w,3),np.uint8)
    for k,(a,b) in enumerate(zip((2,17,22),(3,53,54))):
        arr[:,:,k]=np.clip(a+(b-a)*(.10+.21*(1-y)+.5*fog),0,255).astype(np.uint8)
    return Image.fromarray(arr,'RGB').convert('RGBA')


def tinyplot(d,values,rect,color):
    x0,y0,x1,y1=rect
    vals=np.asarray(values,float)
    if len(vals)<2:return
    mn=float(np.min(vals));mx=float(np.max(vals))
    spread=max(1e-5,mx-mn)
    pts=[(x0+i*(x1-x0)/(len(vals)-1),y1-5-(y1-y0-8)*float((v-mn)/spread))
        for i,v in enumerate(vals)]
    d.line(pts,fill=(*color,215),width=2,joint='curve')
    d.ellipse((pts[-1][0]-3,pts[-1][1]-3,pts[-1][0]+3,pts[-1][1]+3),
              fill=(*color,250))


def studio_preview(name='turn',yaw=DEFAULT_PAPER_YAW_DEG,
                   pitch=DEFAULT_PAPER_PITCH_DEG):
    w,h=1660,960
    canvas=background(w,h);d=ImageDraw.Draw(canvas,'RGBA')
    d.rectangle((0,0,w,78),fill=(2,20,24,245));d.line((0,78,w,78),fill=(86,160,140,125),width=1)
    d.ellipse((26,17,69,61),fill=(5,57,57,210),outline=(213,179,111,235),width=2)
    drawtxt(d,(40,25),'◉',21,(140,230,212),'en')
    drawtxt(d,(89,12),'E-BRUSH STUDIO',28,GOLD,'en')
    drawtxt(d,(92,48),'山半与黄翊   ·   工程采集',12,MUTED)
    for k,(tx,lab) in enumerate([(560,'数据采集'),(726,'磁场可视化'),(911,'标定'),(1047,'分析'),(1183,'设置')]):
        drawtxt(d,(tx,32),lab,17,((137,234,210) if k==1 else CLOUD))
    rounded(d,(1430,23,1625,58),(9,49,49,230),(178,143,92,170),16)
    drawtxt(d,(1461,30),'B1 · 3D STREAM',17,GOLD,'en')
    d.rectangle((0,78,182,h),fill=(2,21,26,170))
    drawtxt(d,(23,109),'STUDIO',15,MUTED,'en')
    for i,(lab,yy) in enumerate([('首页',167),('磁场可视化',237),('数据采集',307),('Hall 外参',377),('历史回放',447)]):
        if i==1:rounded(d,(12,215,168,268),(10,93,83,170),(117,203,166,200),12)
        drawtxt(d,(35,yy),lab,20,(GOLD if i==1 else CLOUD))
    drawtxt(d,(24,889),'WORLD / HALL',13,MUTED,'en')
    drawtxt(d,(24,920),'3D STRAND V7',13,(97,228,199),'en')
    drawtxt(d,(207,96),'三轴有机入场   /   XYZ signed-axis flow',30,(245,225,190))
    drawtxt(d,(208,139),'三路可辨识正交入口   ·   v3.1 自然线束主体   ·   单一趋势',15,MUTED)
    mx=(192,185,445,831); plot=(456,185,1333,831);right=(1345,185,1646,831)
    for b in (mx,plot,right):
        rounded(d,b,(8,44,46,207),(71,143,124,157),17)
    rounded(d,(192,848,1646,922),(7,42,43,220),(62,125,112,154),16)
    drawtxt(d,(214,202),'输入 / 三轴测量',20,GOLD)
    drawtxt(d,(215,236),'WORLD-ALIGNED HALL',12,MUTED,'en')
    snap=demo(name);model=build_flux_interference(snap)
    if model.valid:
        for k,(lab,col) in enumerate(zip(AXIS_NAMES,AXIS_COLORS)):
            ty=300+k*129
            drawtxt(d,(216,ty),lab,22,col,'en')
            drawtxt(d,(440,ty),f'{model.newest_mT[k]:+.3f} mT',17,CLOUD,'en',anchor='ra')
            d.line((215,ty+94,425,ty+94),fill=(56,128,113,100),width=1)
            tinyplot(d,model.xyz_mT[:,k],(216,ty+43,423,ty+83),col)
        ty=709
        drawtxt(d,(218,ty),'|B|',20,GOLD,'en')
        drawtxt(d,(438,ty),f'{np.linalg.norm(model.newest_mT):.3f} mT',18,CLOUD,'en',anchor='ra')
        drawtxt(d,(218,763),f'{len(model.xyz_mT)}  VALID FRAMES',15,MUTED,'en')
    else:
        drawtxt(d,(218,350),'无有效世界坐标数据',17,GOLD)
        drawtxt(d,(217,387),'等待采集 / 多姿态标定验证',13,MUTED)
    drawtxt(d,(482,200),'3D WORLD STREAM   /   MEASURED XYZ HISTORY',17,GOLD,'en')
    sc=render_scene(canvas,model,(475,241,1313,805),yaw=yaw,pitch=pitch)
    d=ImageDraw.Draw(canvas,'RGBA')
    # One legend never crosses or obscures stream geometry.
    rounded(d,(479,777,1315,814),(3,33,37,216),(66,140,117,125),12)
    items=[('Bx',AXIS_COLORS[0]),('By',AXIS_COLORS[1]),('Bz',AXIS_COLORS[2]),('TREND',TREND_COLOR)]
    for i,(lab,col) in enumerate(items):
        xx=518+i*186
        d.line((xx,798,xx+32,798),fill=(*col,255),width=3)
        drawtxt(d,(xx+41,787),lab,14,CLOUD,'en')
    drawtxt(d,(1367,201),'线束生成语义',20,GOLD)
    specs=[('01 · 三轴线束','有符号 X/Y/Z 入口切线\n保留原有线束展幅与纹理'),
           ('02 · 几何干涉','线束距离 → 重叠强度\n交错细线 → 可见融合'),
           ('03 · 趋势主线','世界方向平滑后积分\n不断层处连续追踪'),
           ('04 · 静止参考','笔杆 Z 轴固定\n灰色纸面为 XY 正交面'),
           ('05 · 深度关系','背半球线条分段减亮\n三维相机可自由旋转')]
    for i,(head,desc) in enumerate(specs):
        yy=265+i*109
        drawtxt(d,(1367,yy),head,18,(99,223,198))
        for j,line in enumerate(desc.split('\n')):
            drawtxt(d,(1371,yy+27+j*24),line,13,CLOUD)
        d.line((1362,yy+81,1630,yy+81),fill=(63,129,116,110),width=1)
    drawtxt(d,(217,866),'DATA / VISUALIZATION CONTRACT',15,GOLD,'en')
    drawtxt(d,(216,891),'XYZ (mT) → 有符号世界轴入场 → 自然交织 → 世界趋势主线',15,CLOUD)
    drawtxt(d,(1358,866),'SYNTHETIC INPUT   /   NOT B(x,y,z)',13,MUTED,'en')
    # Footnote, required: never call this physically measured 3D flux.
    filename={'turn':'FLUX_v7_turn.png','stable':'FLUX_v7_stable.png',
              'intertwine':'FLUX_v7_intertwine.png','break':'FLUX_v7_break.png',
              'off':'FLUX_v7_invalid.png'}[name]
    dest=OUT/filename
    canvas.convert('RGB').save(dest,quality=93)
    print(dest)
    return dest,model,sc


def contrast():
    """Identical XYZ, compare actual code with coupling on and off (not an art mockup)."""
    w,h=1780,770
    snap=demo('intertwine');model=build_flux_interference(snap)
    canvas=background(w,h)
    d=ImageDraw.Draw(canvas,'RGBA')
    drawtxt(d,(40,23),'SAME 3-AXIS HISTORY   /   INTERFERENCE LAYER',25,GOLD,'en')
    drawtxt(d,(42,67),'Two renders differ only in graphical pair-overlap threads. Axial signals and trend are IDENTICAL.',15,MUTED,'en')
    for i,(x0,x1,on,label) in enumerate([(28,870,False,'A / Bx · By · Bz + TREND'),
                                        (908,1751,True,'B / MEASURED-OVERLAP WEAVING')]):
        rounded(d,(x0,116,x1,730),(6,41,44,214),(62,130,113,160),17)
        render_scene(canvas,model,(x0+8,155,x1-8,721),yaw=DEFAULT_PAPER_YAW_DEG,pitch=DEFAULT_PAPER_PITCH_DEG,show_coupling=on)
        drawtxt(ImageDraw.Draw(canvas,'RGBA'),(x0+26,132),label,17,GOLD,'en')
    path=OUT/'FLUX_v7_interference_comparison.png'
    canvas.convert('RGB').save(path)
    return path


def overview():
    p1=Image.open(OUT/'FLUX_v7_stable.png').convert('RGB')
    p2=Image.open(OUT/'FLUX_v7_turn.png').convert('RGB')
    p3=Image.open(OUT/'FLUX_v7_intertwine.png').convert('RGB')
    p4=Image.open(OUT/'FLUX_v7_invalid.png').convert('RGB')
    ratio=.47
    w=int(p1.width*ratio);h=int(p1.height*ratio)
    imgs=[x.resize((w,h),Image.Resampling.LANCZOS) for x in (p1,p2,p3,p4)]
    canvas=Image.new('RGB',(2*w+36,2*h+88),(3,24,29));d=ImageDraw.Draw(canvas)
    drawtxt(d,(16,8),'E-Brush Studio / v3  ·  Synthetic condition matrix',24,GOLD,'en')
    for i,img in enumerate(imgs):
        xx=12+(i%2)*(w+12);yy=46+(i//2)*(h+12)
        canvas.paste(img,(xx,yy))
    path=OUT/'FLUX_v7_scenarios.png';canvas.save(path)
    return path


def orbit():
    model=build_flux_interference(demo('intertwine'))
    images=[]
    for j in range(12):
        w,h=750,590
        canvas=Image.new('RGBA',(w,h),(3,23,29,255))
        yaw=15+j*360/12
        render_scene(canvas,model,(20,25,730,558),yaw=yaw,pitch=23)
        d=ImageDraw.Draw(canvas,'RGBA')
        drawtxt(d,(23,13),'XYZ INTERFERENCE / CAMERA ORBIT',17,GOLD,'en')
        drawtxt(d,(23,552),f'Azimuth {yaw:03.0f}°  ·  Virtual time-history display',13,MUTED,'en')
        images.append(canvas.convert('RGB'))
    path=OUT/'FLUX_v7_orbit.gif'
    images[0].save(path,save_all=True,append_images=images[1:],duration=135,loop=0,optimize=False)
    return path


if __name__=='__main__':
    for case in ('stable','turn','intertwine','off'):
        studio_preview(case)
    print(contrast())
    print(overview())
    print(orbit())
