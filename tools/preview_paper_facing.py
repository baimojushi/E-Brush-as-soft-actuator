# -*- coding: utf-8 -*-
"""v3.1 orientation proof: same measured XYZ/history & geometry, camera only.

One world XY paper side (-Y) faces the viewer in the new default view;
+X points screen-right, +Y recedes across the paper, +Z follows the brush.
"""
from __future__ import annotations
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from hall_flux_interference import (
    DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG,
    build_flux_interference,
)
from preview_flux_interference import (
    background, render_scene, drawtxt, rounded, demo, GOLD, CLOUD, MUTED
)
OUT=Path(__file__).resolve().parents[1]/'preview_v3_1'
OUT.mkdir(exist_ok=True)


def pair():
    w,h=1760,850
    canvas=background(w,h)
    d=ImageDraw.Draw(canvas,'RGBA')
    drawtxt(d,(42,24),'E-BRUSH STUDIO    /    PAPER-ALIGNED WORLD VIEW',29,GOLD,'en')
    drawtxt(d,(42,66),'Camera-only change · Same Bx / By / Bz samples, same flux strands, same world geometry',16,CLOUD,'en')
    world=build_flux_interference(demo('intertwine'))
    views=((35,870,32.,22.,'BEFORE  /  Oblique paper edge','Yaw 32°  ·  Pitch 22°'),
           (902,1725,DEFAULT_PAPER_YAW_DEG,DEFAULT_PAPER_PITCH_DEG,
            'AFTER  /  Front (-Y) edge faces screen',
            'Yaw -90°  ·  Pitch 35°'))
    for x0,x1,yaw,pitch,head,subtitle in views:
        rounded(d,(x0,119,x1,741),(4,34,39,215),(63,126,117,180),19)
        drawtxt(d,(x0+24,141),head,20,GOLD,'en')
        drawtxt(d,(x0+24,172),subtitle,15,CLOUD,'en')
        scene=render_scene(canvas,world,(x0+28,210,x1-28,725),yaw=yaw,pitch=pitch)
        front=scene['paper_orientation']['front_edge_xy']
        delta=front[1]-front[0]
        # Acute screen-horizontal tilt, invariant to edge traversal direction.
        signed=float(np.rad2deg(np.arctan2(delta[1],delta[0])))
        angle=abs((signed+90.)%180.-90.)
        drawtxt(d,(x0+29,706),f'Front-edge tilt on screen: {angle:.2f}°',15,
                (232,227,181),'en')
    d.line((41,770,1725,770),fill=(62,137,121,148),width=1)
    drawtxt(d,(44,791),'WORLD: +X → screen right    ·    +Y → paper distance    ·    +Z → brush up',18,CLOUD,'en')
    drawtxt(d,(43,822),'Synthetic Hall history / Virtual trend visualization   •   NOT measured spatial B(x,y,z)',13,MUTED,'en')
    out=OUT/'EBrush_v3_1_PaperFacing_BeforeAfter.png'
    canvas.convert('RGB').save(out,quality=94)
    print(out)
    return out


def close_up():
    w,h=1180,820
    canvas=background(w,h)
    d=ImageDraw.Draw(canvas,'RGBA')
    drawtxt(d,(34,18),'FIXED PAPER FRAME   /   SCREEN-FACING FRONT EDGE',24,GOLD,'en')
    drawtxt(d,(34,57),'World XY paper and Z brush remain stationary; only the view camera changed.',15,CLOUD,'en')
    world=build_flux_interference(demo('intertwine'))
    render_scene(canvas,world,(24,82,w-24,h-85),yaw=DEFAULT_PAPER_YAW_DEG,
                 pitch=DEFAULT_PAPER_PITCH_DEG)
    drawtxt(d,(30,h-58),'VIEW   -90° yaw   /   35° elevation    ·    R resets the native widget to this view',16,GOLD,'en')
    drawtxt(d,(30,h-29),'Live triaxial Hall history maps to stream fibers, NOT physical magnetic field lines.',13,MUTED,'en')
    out=OUT/'EBrush_v3_1_PaperFacing_CloseUp.png'
    canvas.convert('RGB').save(out,quality=94)
    print(out)
    return out

if __name__=='__main__':
    pair()
    close_up()
