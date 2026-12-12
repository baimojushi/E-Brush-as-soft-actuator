from __future__ import annotations

try:
    from .learning_support import anchor as _help_anchor
except ImportError:
    from learning_support import anchor as _help_anchor
import math, json, time
import numpy as np
from PySide6 import QtWidgets, QtCore, QtGui

try:
    from .hall_direction_widget import HallDirectionFieldWidget
except ImportError:
    from hall_direction_widget import HallDirectionFieldWidget


class FluxPreview(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(260)
        self.data=None
    def set_data(self, d):
        self.data=d
        self.update()

    def _draw_centered_component(self, p, cx, cy, width, label, value, vmax, color):
        p.setPen(QtGui.QPen(QtGui.QColor(70,80,95),2))
        p.drawLine(cx-width/2, cy, cx+width/2, cy)
        p.setPen(QtGui.QPen(QtGui.QColor(90,100,115),1))
        for k in range(-4,5):
            x=cx + (width/2)*k/4
            p.drawLine(x, cy-5, x, cy+5)
        p.setPen(QtGui.QPen(QtGui.QColor(220,225,235),1))
        p.drawText(QtCore.QRectF(cx-width/2, cy-20, width, 16), QtCore.Qt.AlignCenter, f"{label}  居中局部瞬时分量")
        vmax=max(vmax,1e-6)
        half=(width*0.42)*min(1.0, abs(value)/vmax)
        x1=cx-half if value<0 else cx
        x2=cx+half if value>0 else cx
        p.setPen(QtGui.QPen(color,6))
        p.drawLine(x1, cy, x2, cy)
        p.setBrush(color)
        p.drawEllipse(QtCore.QPointF(cx + math.copysign(half, value if abs(value)>1e-12 else 1.0), cy), 4,4)
        p.setPen(QtGui.QPen(QtGui.QColor(215,220,230),1))
        p.drawText(QtCore.QRectF(cx-width/2, cy+8, width, 18), QtCore.Qt.AlignCenter, f"{value:+.4f} mT")

    def paintEvent(self, e):
        p=QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor(18,22,28))
        w,h=self.width(),self.height()
        # At tablet/tiled widths, put the three vector bars ABOVE the
        # world-flux plot instead of compressing both into 200 px columns.
        stacked = w < 560
        if stacked:
            lx0, lx1 = 18, w - 18
            left_bottom = h * 0.49
            ys = [left_bottom * 0.26, left_bottom * 0.53, left_bottom * 0.80]
            rx0, rx1 = 18, w - 18
            ry0, ry1 = left_bottom + 22, h - 18
        else:
            lx0, lx1 = 18, w * 0.48
            ys = [h * 0.24, h * 0.50, h * 0.76]
            rx0, rx1 = w * 0.52, w - 18
            ry0, ry1 = 18, h - 18
        cx=(lx0+lx1)/2; bw=(lx1-lx0)*0.84
        if self.data and self.data.get("present"):
            bc=self.data.get("brush_components_mT",{})
            vals=[float(bc.get("x",0)), float(bc.get("y",0)), float(bc.get("z",0))]
            vmax=max(0.05, max(abs(v) for v in vals))
            cols=[QtGui.QColor(255,90,90), QtGui.QColor(85,230,120), QtGui.QColor(90,145,255)]
            labs=["Brush X","Brush Y","Brush Z"]
            for y,v,c,l in zip(ys,vals,cols,labs):
                self._draw_centered_component(p,cx,y,bw,l,v,vmax,c)
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(180,190,205),1))
            p.drawText(QtCore.QRectF(0,0,lx1,left_bottom if stacked else h),
                       QtCore.Qt.AlignCenter, "无霍尔数据")

        p.setPen(QtGui.QPen(QtGui.QColor(70,80,95),1))
        p.drawRect(QtCore.QRectF(rx0,ry0,rx1-rx0,ry1-ry0))
        p.setPen(QtGui.QPen(QtGui.QColor(190,200,215),1))
        p.drawText(QtCore.QRectF(rx0,ry0-4,rx1-rx0,18), QtCore.Qt.AlignCenter, "世界坐标分量散点（调试二维投影）")
        mx=(rx0+rx1)/2; my=(ry0+ry1)/2
        p.setPen(QtGui.QPen(QtGui.QColor(85,95,110),1))
        p.drawLine(mx,ry0+8,mx,ry1-8); p.drawLine(rx0+8,my,rx1-8,my)
        p.drawText(mx+4, ry0+20, "Y+"); p.drawText(rx1-24, my-4, "X+")
        if self.data and self.data.get("present") and self.data.get("pose_locked"):
            pts=np.asarray(self.data.get("world_history_xyz",[]),float)
            if pts.size:
                lim=max(0.05, float(np.max(np.abs(pts[:,:2]))))
                scale=min((rx1-rx0)*0.36, (ry1-ry0)*0.36)/lim
                p.setPen(QtCore.Qt.NoPen)
                for v in pts:
                    x=mx + v[0]*scale; y=my - v[1]*scale
                    col=QtGui.QColor(70,220,255,55)
                    rr=2.0 + min(5.0, abs(v[2])*10.0)
                    p.setBrush(col); p.drawEllipse(QtCore.QPointF(x,y), rr, rr)
                mean=self.data.get("world_mean_mT",{}); std=self.data.get("world_std_mT",{})
                mv=np.array([float(mean.get("x",0)),float(mean.get("y",0)),float(mean.get("z",0))],float)
                x=mx + mv[0]*scale; y=my - mv[1]*scale
                p.setPen(QtGui.QPen(QtGui.QColor(255,245,120),3)); p.drawLine(mx,my,x,y)
                p.setBrush(QtGui.QColor(255,245,120)); p.drawEllipse(QtCore.QPointF(x,y),5,5)
                p.setPen(QtGui.QPen(QtGui.QColor(215,220,230),1))
                p.drawText(QtCore.QRectF(rx0+10,ry1-44,rx1-rx0-20,16), QtCore.Qt.AlignLeft, f"mean = [{mv[0]:+.3f}, {mv[1]:+.3f}, {mv[2]:+.3f}] mT")
                p.drawText(QtCore.QRectF(rx0+10,ry1-26,rx1-rx0-20,16), QtCore.Qt.AlignLeft, f"std  = [{float(std.get('x',0)):.4f}, {float(std.get('y',0)):.4f}, {float(std.get('z',0)):.4f}] mT")
            else:
                p.setPen(QtGui.QPen(QtGui.QColor(180,190,205),1))
                p.drawText(QtCore.QRectF(rx0,ry0,rx1-rx0,ry1-ry0), QtCore.Qt.AlignCenter, "等待姿态锁定后累积世界磁通")
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(180,190,205),1))
            p.drawText(QtCore.QRectF(rx0,ry0,rx1-rx0,ry1-ry0), QtCore.Qt.AlignCenter, "需要霍尔数据与已锁定姿态")

class HallPanel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        L=QtWidgets.QVBoxLayout(self)
        title=QtWidgets.QLabel("霍尔三轴 / 磁通可视化")
        title.setStyleSheet("font-size:19px;font-weight:600")
        title.setWordWrap(True)
        # Default view preserves measured Bx / By / Bz as additive strokes.
        # Legacy diagnostics remain available; acquisition is unchanged.
        self.preview=HallDirectionFieldWidget()
        self.raw_preview=FluxPreview()
        self.tabs=_help_anchor(QtWidgets.QTabWidget(), 'eb.view.hall')
        self.tabs.addTab(self.preview, "三轴线束干涉")
        self.tabs.addTab(self.raw_preview, "原始三轴诊断")
        self.form=QtWidgets.QFormLayout()
        self.form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)
        self.form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        self.labels={}
        for key,label in [
            ("sensor_xyz","Sensor B (mT)"),("brush_xyz","Brush B (mT)"),("world_xyz","World B instant (mT)"),
            ("world_mean","World B mean (mT)"),("world_std","World B std (mT)"),("B_total_mT","|B| (mT)"),
            ("method","Mount / solve"),("note","说明")
        ]:
            q=QtWidgets.QLabel("—"); q.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            q.setWordWrap(True)
            q.setMinimumWidth(0)
            self.labels[key]=q; self.form.addRow(label,q)
        self.detail=_help_anchor(QtWidgets.QPlainTextEdit(), 'eb.view.hall'); self.detail.setReadOnly(True)
        # Serialising the full Hall dict into a text document is only useful to a
        # human reading it; doing that on every GUI tick costs more than it shows.
        self._detail_at=0.0
        self._detail_sig=None
        caption=QtWidgets.QLabel(
            "青/蓝/金线束独立编码已验证的世界坐标 Bx / By / Bz；"
            "三组交织强度来自线束几何重叠，浅金色主线为时序方向趋势。"
            "干涉是可解释的视觉合成，非真实电磁波干涉。默认纸面前沿（世界 −Y）水平面向屏幕：+X 向右、+Y 向纸面远处、+Z 沿笔杆向上；拖动可旋转，R 复位。静止笔杆/纸面仅为方向参照；背面按深度减亮。")
        caption.setWordWrap(True)
        caption.setStyleSheet("color:#AAC9BD;font-size:11px")
        L.addWidget(title)
        L.addWidget(caption)
        L.addWidget(self.tabs)
        L.addLayout(self.form)
        L.addWidget(self.detail)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Maintain room for the sphere without changing other Studio panels.
        minimum = 350 if self.width() - 20 < 560 else 310
        if self.preview.minimumHeight() != minimum:
            self.preview.setMinimumHeight(minimum)
        legacy_minimum = 400 if self.width() - 20 < 560 else 260
        if self.raw_preview.minimumHeight() != legacy_minimum:
            self.raw_preview.setMinimumHeight(legacy_minimum)

    def update_data(self, d):
        self.preview.set_data(d)
        self.raw_preview.set_data(d)
        if not d or not d.get("present"):
            msg="未检测到霍尔三轴数据"
            if d and d.get('reason') == 'unknown_hall_variant_or_invalid_mT':
                msg = (f"已收到 Hall 原始码 {d.get('hall_raw_xyz')}，"
                       f"但 Hall variant={d.get('hall_variant')} 未知，"
                       "等待 S3 HELLO/HEALTH 元数据，暂不计算 mT")
            for q in self.labels.values(): q.setText("—")
            self.labels["note"].setText(msg)
            self.detail.setPlainText(msg)
            return
        sc=d.get("sensor_components_mT",{}); bc=d.get("brush_components_mT",{})
        wc=d.get("world_components_mT"); wm=d.get("world_mean_mT"); ws=d.get("world_std_mT")
        self.labels["sensor_xyz"].setText(f'[{sc.get("x",0):+.3f}, {sc.get("y",0):+.3f}, {sc.get("z",0):+.3f}]')
        self.labels["brush_xyz"].setText(f'[{bc.get("x",0):+.3f}, {bc.get("y",0):+.3f}, {bc.get("z",0):+.3f}]')
        self.labels["world_xyz"].setText("—" if not wc else f'[{wc.get("x",0):+.3f}, {wc.get("y",0):+.3f}, {wc.get("z",0):+.3f}]')
        self.labels["world_mean"].setText("—" if not wm else f'[{wm.get("x",0):+.3f}, {wm.get("y",0):+.3f}, {wm.get("z",0):+.3f}]')
        self.labels["world_std"].setText("—" if not ws else f'[{ws.get("x",0):.4f}, {ws.get("y",0):.4f}, {ws.get("z",0):.4f}]')
        self.labels["B_total_mT"].setText(f'{d.get("B_total_mT",0):.4f}')
        self.labels["method"].setText(str(d.get("method","")))
        rt=d.get("runtime_mapping",{})
        self.labels["note"].setText(
            "警告：Hall 数据标志无效或过期" if not d.get('hall_valid', True) else
            ("警告："+str(rt.get("warning")) if not rt.get("compatible",True) else
             "世界三轴时序线束及视觉交织；不是实测的周围三维空间磁力线。"))
        _now=time.monotonic()
        _sig=(d.get("frame_id"),d.get("B_total_mT"))
        if _now-self._detail_at>=1.0 and _sig!=self._detail_sig:
            self._detail_at=_now
            self._detail_sig=_sig
            self.detail.setPlainText(json.dumps(d,ensure_ascii=False,indent=2))
