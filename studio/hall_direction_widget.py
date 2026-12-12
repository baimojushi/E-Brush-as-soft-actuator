# -*- coding: utf-8 -*-
"""3D measured XYZ ribbon families, graphical interference and one trend.

Retains v2 verified Hall/IMU gate, fixed reference brush/gray XY paper,
and depth-dimmed backside. No arrows, fake Maxwell lines or spatial claims.
"""
from __future__ import annotations

import time
from PySide6 import QtCore,QtGui,QtWidgets

try:
    from .hall_direction_field import DirectionHistory
    from .hall_flux_interference import (build_flux_interference,flux_scene_primitives,
                                         AXIS_COLORS, AXIS_LEGEND_ITEMS,
                                         DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG)
    from .hall_axis_synthesis import project_ortho
except ImportError:
    from hall_direction_field import DirectionHistory
    from hall_flux_interference import (build_flux_interference,flux_scene_primitives,
                                        AXIS_COLORS, AXIS_LEGEND_ITEMS,
                                        DEFAULT_PAPER_YAW_DEG, DEFAULT_PAPER_PITCH_DEG)
    from hall_axis_synthesis import project_ortho


def qcolor(rgba):
    return QtGui.QColor(*(int(x) for x in rgba))


class HallDirectionFieldWidget(QtWidgets.QWidget):
    """Draws signed XYZ filament families and their shared 3D trend history."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumHeight(350)
        self.setMinimumWidth(240)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setToolTip(
            '保持 v3.1 的自然线束与交织纹路；仅在历史片段入口约束 X/Y/Z 世界轴向切线；'
            '线束之间的交织反映数据驱动的几何重叠，不是物理波动干涉。'
            '一条趋势主线来自三轴方向的连续时序。'
            '静止笔杆/灰色纸面仅为世界坐标示意。不是空间磁力线重建。'
            '默认纸面前缘 (-Y) 平行屏幕横向：+X 向右、+Y 向纸面远处、+Z 沿笔杆向上。'
            '拖动旋转；双击或 R 恢复纸面正向；V 可选斜视辅窗（默认关闭）；H 压缩历史；I 切换交织；1/2/3 切换轴线束。')
        self.model=DirectionHistory()
        self.snapshot=self.model.snapshot()
        self.axis=build_flux_interference(self.snapshot)
        self._scale_mT=None
        self.yaw_deg=DEFAULT_PAPER_YAW_DEG
        self.pitch_deg=DEFAULT_PAPER_PITCH_DEG
        self.show_history=True
        self.show_coupling=True
        # Preserve the exact v3.1 main composition by default.
        self.show_oblique=False
        self.show_axes=[True,True,True]
        self._drag_at=None
        self._scene_cache_key=None
        self._scene_cache_pixmap=None
        self._scene_cache_data=None
        self._scene_cache_oblique=None
        self._last_refresh=0.0
        self._last_paint=0.0
        self._pending=False
        self._poll_timer=QtCore.QTimer(self)
        self._poll_timer.setInterval(230)
        self._poll_timer.timeout.connect(self._timer_update)
        self._poll_timer.start()

    def _timer_update(self):
        if self.model.expire():
            self._pending=True
            self._refresh(force=True)
        elif self._pending:
            self._refresh()

    def _refresh(self,force=False):
        now=time.monotonic()
        if not force and now-self._last_refresh<0.15:return
        self.snapshot=self.model.snapshot()
        if not self.snapshot.drawable:
            self._scale_mT=None
        self.axis=build_flux_interference(self.snapshot,scale_mT=self._scale_mT)
        if self.axis.valid:
            self._scale_mT=self.axis.scale_mT
        self._last_refresh=now
        self._last_paint=now
        self._pending=False
        self.update()

    def set_data(self,d):
        if self.model.accept(d):
            self.snapshot=self.model.snapshot()
            self._pending=True
            if not self.snapshot.drawable:
                self._refresh(force=True)
            elif time.monotonic()-self._last_refresh>=0.15:
                self._refresh()
            else:
                # Repaints only blit the cached raster, but at 60 Hz that still
                # costs main-thread time; 12 Hz looks identical for this field.
                now=time.monotonic()
                if now-self._last_paint>=0.08:
                    self._last_paint=now
                    self.update()

    def keyPressEvent(self,event):
        if event.key()==QtCore.Qt.Key_H:
            self.show_history=not self.show_history
            self.update();event.accept();return
        if event.key()==QtCore.Qt.Key_V:
            self.show_oblique=not self.show_oblique
            self.update();event.accept();return
        if event.key()==QtCore.Qt.Key_I:
            self.show_coupling=not self.show_coupling
            self.update();event.accept();return
        if event.key() in (QtCore.Qt.Key_1, QtCore.Qt.Key_2, QtCore.Qt.Key_3):
            k={QtCore.Qt.Key_1:0,QtCore.Qt.Key_2:1,QtCore.Qt.Key_3:2}[event.key()]
            self.show_axes[k]=not self.show_axes[k]
            self.update();event.accept();return
        if event.key()==QtCore.Qt.Key_R:
            self.yaw_deg=DEFAULT_PAPER_YAW_DEG;self.pitch_deg=DEFAULT_PAPER_PITCH_DEG
            self.update();event.accept();return
        super().keyPressEvent(event)

    def mousePressEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:
            self._drag_at=event.position()
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            self.setFocus()
            event.accept();return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self._drag_at is not None:
            pos=event.position()
            self.yaw_deg=(self.yaw_deg + (pos.x()-self._drag_at.x())*.43)%360.
            self.pitch_deg=max(-76.,min(76.,self.pitch_deg+(pos.y()-self._drag_at.y())*.39))
            self._drag_at=pos
            self.update();event.accept();return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()==QtCore.Qt.LeftButton:
            self._drag_at=None
            self.unsetCursor()
            event.accept();return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self,event):
        self.yaw_deg=DEFAULT_PAPER_YAW_DEG;self.pitch_deg=DEFAULT_PAPER_PITCH_DEG
        self.update();event.accept()

    @staticmethod
    def _text(p,x,y,string,px=12,color='#d9e7de',bold=False):
        f=p.font();f.setPixelSize(px)
        f.setWeight(QtGui.QFont.DemiBold if bold else QtGui.QFont.Normal)
        p.setFont(f);p.setPen(QtGui.QColor(color))
        p.drawText(QtCore.QPointF(float(x),float(y)),str(string))

    @staticmethod
    def _primitive(p,item):
        k=item['kind']
        color=qcolor(item['rgba'])
        if k=='line':
            p.setBrush(QtCore.Qt.NoBrush)
            p.setPen(QtGui.QPen(color,max(.5,item['width']),
                                QtCore.Qt.SolidLine,QtCore.Qt.RoundCap,
                                QtCore.Qt.RoundJoin))
            xy=item['xy']
            p.drawLine(QtCore.QPointF(*map(float,xy[0])),
                       QtCore.QPointF(*map(float,xy[1])))
        elif k=='dot':
            p.setPen(QtCore.Qt.NoPen);p.setBrush(color)
            x,y=map(float,item['xy']);r=float(item['width'])
            p.drawEllipse(QtCore.QPointF(x,y),r,r)
        elif k=='polygon':
            p.setPen(QtCore.Qt.NoPen);p.setBrush(color)
            pts=QtGui.QPolygonF([QtCore.QPointF(float(x),float(y))
                                 for x,y in item['xy']])
            p.drawPolygon(pts)

    def paintEvent(self,event):
        p=QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing,True)
        w,h=self.width(),self.height()
        g=QtGui.QLinearGradient(0,0,w,h)
        g.setColorAt(0,QtGui.QColor('#061c21'))
        g.setColorAt(.6,QtGui.QColor('#0b3337'))
        g.setColorAt(1,QtGui.QColor('#071f29'))
        p.fillRect(self.rect(),QtGui.QBrush(g))
        self._text(p,16,26,'XYZ FLOW INLETS    /    三轴有机入场',14,'#e9cb92',True)
        self._text(p,16,45,'可辨识的 XYZ 正交入口  ·  保留 v3.1 主体流线  ·  联合趋势',10,'#9cbab3')
        r=min(w*.32,max(1.,(h-139)*.46))
        cx=w*.52;cy=h*.51+3
        # Real 3D directions, only linework by default. The thin fixed grids
        # provide orientation but deliberately cannot look like measured lines.
        # Keep the actual 3D raster cached for repeated UI paints. Recalculate
        # only when source, camera, display size, or visible layers change.
        key=(id(self.axis),w,h,float(self.yaw_deg),float(self.pitch_deg),
             self.show_history,self.show_coupling,self.show_oblique,tuple(self.show_axes),
             float(self.devicePixelRatioF()))
        if key!=self._scene_cache_key:
            scene=flux_scene_primitives(self.axis,yaw_deg=self.yaw_deg,
                   pitch_deg=self.pitch_deg,center=(cx,cy),radius=r,
                   show_history=self.show_history,
                   show_coupling=self.show_coupling,show_axes=self.show_axes)
            dpr=max(1.,float(self.devicePixelRatioF()))
            pixmap=QtGui.QPixmap(max(1,round(w*dpr)),max(1,round(h*dpr)))
            pixmap.setDevicePixelRatio(dpr)
            pixmap.fill(QtCore.Qt.transparent)
            q=QtGui.QPainter(pixmap)
            q.setRenderHint(QtGui.QPainter.Antialiasing,True)
            for item in scene['scene']:
                self._primitive(q,item)
            q.end()
            self._scene_cache_key=key
            self._scene_cache_pixmap=pixmap
            self._scene_cache_data=scene
            # Optional SECOND camera, never an altered world-coordinate model.
            # It is not computed in the default v3.1-facing viewport.
            self._scene_cache_oblique=(
                flux_scene_primitives(self.axis,yaw_deg=-42.,pitch_deg=27.,
                     center=(w-127.,173.),radius=88.,
                     show_axes=self.show_axes,show_grid=False,
                     show_coupling=self.show_coupling)
                if self.show_oblique and w>=710 and h>=410 else None)
        scene=self._scene_cache_data
        p.drawPixmap(0,0,self._scene_cache_pixmap)
        if self.show_oblique and self._scene_cache_oblique is not None:
            ix=float(w-258);iy=65.
            inset_rect=QtCore.QRectF(ix,iy,245.,194.)
            p.setPen(QtGui.QPen(QtGui.QColor(109,176,153,160),1.))
            p.setBrush(QtGui.QColor(3,27,31,235))
            p.drawRoundedRect(inset_rect,10.,10.)
            p.save()
            p.setClipRect(inset_rect.adjusted(2.,23.,-2.,-3.))
            for item in self._scene_cache_oblique['scene']:
                self._primitive(p,item)
            p.restore()
            self._text(p,ix+11,iy+19,'XYZ 斜视辅图  /  V 关闭',10,'#d9d3ac')
        # Direction cues share exactly the same orthographic 3D paper basis.
        # Only the DEFAULT viewpoint claims the near edge is screen-facing;
        # free orbit is permitted and reset restores this real-world mapping.
        orient=scene.get('paper_orientation')
        if orient is not None and w>445:
            pts=orient['anchors_xy']
            if orient['default_aligned']:
                front,right,up=pts[0],pts[2],pts[3]
                # Keep labels on the exterior of the paper, not the stream core.
                self._text(p,float(right[0])+10,float(right[1])+4,
                           '+X  /  纸面前沿 −Y',10,'#ddd4bd')
                self._text(p,float(up[0])+12,float(up[1])-3,
                           '+Z  笔杆',10,'#bdcfd0')
                if h>=420:
                    far=pts[1]
                    self._text(p,float(far[0])+11,float(far[1])-8,
                               '+Y  纸面远侧',10,'#b9cdca')
            else:
                near=pts[0]
                self._text(p,float(near[0])+8,float(near[1])+12,
                           'XY 纸面  ·  R 恢复正向',10,'#bdc5be')
        # World-coordinate inlet annotations belong to the *real 3D vertex*
        # positions. No arrowheads, detached orientation art, or 2D fake axes.
        if orient is not None and orient['default_aligned'] and w>=550:
            for mark in scene.get('inlet_annotations',()):
                k=mark['axis']
                col=QtGui.QColor(*AXIS_COLORS[k])
                px,py=map(float,mark['source_xy'])
                if not (12. <= px <= w-80 and 60. <= py <= h-112):
                    continue
                p.setPen(QtGui.QPen(col,1.1));p.setBrush(col)
                p.drawEllipse(QtCore.QPointF(px,py),2.3,2.3)
                shift=[(-79.,21.),(-68.,-12.),(-80.,28.)][k]
                self._text(p,px+shift[0],py+shift[1],
                           mark['axis_name']+' · '+mark['world_axis'],10,col.name())
        # The reference axis and three separate components stay named.
        base_y=max(65,h-110)
        for idx,(nm,rgb) in enumerate(AXIS_LEGEND_ITEMS):
            if w<470:
                xx=14+idx*max(65,(w-30)/3)
            else:
                xx=16+idx*min(145,(w-30)/3)
            col=QtGui.QColor(*rgb)
            p.setPen(QtGui.QPen(col,2.6,QtCore.Qt.SolidLine,QtCore.Qt.RoundCap))
            p.drawLine(QtCore.QPointF(xx,base_y),QtCore.QPointF(xx+19,base_y))
            self._text(p,xx+24,base_y+4,nm,11,col.name())
        vals=self.axis.newest_mT
        if vals is not None:
            size=10 if w<470 else 11
            self._text(p,16,base_y+23,
                'B = ({:+.4f}, {:+.4f}, {:+.4f}) mT'.format(*vals),
                size,'#e6e9d9')
        p.setPen(QtGui.QPen(QtGui.QColor(69,128,116,140),.85))
        p.drawLine(14,h-63,w-14,h-63)
        if self.snapshot.drawable:
            self._text(p,16,h-44,
                f'有效帧 {self.snapshot.sample_count}   ·   共享标度 {self.axis.scale_mT:.4f} mT   ·   H：时序  I：交织  V：斜视',
                11,'#dce9dc')
            self._text(p,16,h-23,
                '青/蓝/金 = 独立线束  ·  浅金 = 趋势主线  ·  背面减亮  ·  1/2/3：分轴',
                10,'#9ebcb2')
        else:
            self._text(p,16,h-44,'数据暂停 / 仅显示静止的坐标参照',12,'#ebc58d',True)
            self._text(p,16,h-23,self.snapshot.reason,10,'#aec4b8')
        p.end()
