from __future__ import annotations
import numpy as np
from PySide6 import QtWidgets, QtCore, QtGui
import pyqtgraph.opengl as gl
from pyqtgraph import Vector

def _empty(item):
    item.setData(pos=np.empty((0,3),float))

def _make_brush_stroke(segments=12, length=1.0, base_width=0.12, tip_width=0.02):
    """Return (positions, colors) for a tapered brush stroke along +Z axis.
    Along brush +Z from bristle tip (narrow) toward the ferrule (wider).
    """
    # Generate centerline points along Z axis
    z_vals = np.linspace(0, length, segments + 1)
    # Width tapers from base to tip
    widths = np.linspace(tip_width, base_width, segments + 1)
    
    # Build a quad strip along the centerline (4 vertices per segment: left-bottom, right-bottom, left-top, right-top)
    # But for a line plot, we'll create a thick line with varying width using multiple parallel lines
    # Simpler: create a centerline + two edge lines for the taper effect
    
    # Centerline (main stroke)
    centerline = np.column_stack([np.zeros_like(z_vals), np.zeros_like(z_vals), z_vals])
    
    # Left and right edges (for taper visualization)
    left_edge = np.column_stack([-widths/2, np.zeros_like(z_vals), z_vals])
    right_edge = np.column_stack([widths/2, np.zeros_like(z_vals), z_vals])
    # Front and back edges (slight 3D thickness)
    front_edge = np.column_stack([np.zeros_like(z_vals), -widths/2, z_vals])
    back_edge = np.column_stack([np.zeros_like(z_vals), widths/2, z_vals])
    
    # Combine all edges for a "brush stroke" wireframe
    pos = np.vstack([centerline, left_edge, right_edge, front_edge, back_edge])
    
    # Color gradient: base (ink-heavy, darker) -> tip (lighter)
    # Use a warm ink color: dark reddish-brown at base, lighter orange at tip
    n = len(z_vals)
    colors = np.zeros((5 * n, 4), float)
    for i in range(n):
        t = i / max(1, n - 1)
        # Ink color: dark brown -> warm orange
        r = 0.45 + 0.35 * t
        g = 0.20 + 0.25 * t
        b = 0.08 + 0.12 * t
        a = 0.95 - 0.35 * t  # more opaque at base
        col = [r, g, b, a]
        colors[i] = col                      # centerline
        colors[n + i] = col                  # left edge
        colors[2*n + i] = col                # right edge
        colors[3*n + i] = col                # front edge
        colors[4*n + i] = col                # back edge
    
    return pos, colors

def _make_axes(length=1.0):
    """Return (positions, colors) for XYZ axes from origin."""
    verts = np.array([
        [0,0,0], [length,0,0],
        [0,0,0], [0,length,0],
        [0,0,0], [0,0,length],
    ], float)
    colors = np.array([
        [1,0,0,1],[1,0,0,1],
        [0,1,0,1],[0,1,0,1],
        [0,0,1,1],[0,0,1,1],
    ], float)
    return verts, colors

def _quat_to_R(q):
    """Hamilton quaternion (w,x,y,z) -> rotation matrix."""
    w,x,y,z = map(float, q)
    n = np.sqrt(w*w + x*x + y*y + z*z)
    if n < 1e-12:
        return np.eye(3)
    w,x,y,z = w/n, x/n, y/n, z/n
    return np.array([
        [1-2*(y*y+z*z), 2*(x*y-z*w),   2*(x*z+y*w)],
        [2*(x*y+z*w),   1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w),   2*(y*z+x*w),   1-2*(x*x+y*y)],
    ], float)

GRID_MM = 600.0        # working area in paper millimetres (was 1000: the hand
                       # never reaches the far cells, so the same motion now
                       # covers a much larger share of the grid)
GRID_DIV = 20          # 30 mm cells


class Scene3D(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        L=QtWidgets.QVBoxLayout(self)
        self.view=gl.GLViewWidget(); L.addWidget(self.view)
        self.view.setCameraPosition(distance=900,elevation=28,azimuth=-55)
        self.grid_mm = GRID_MM
        grid=gl.GLGridItem()
        grid.setSize(GRID_MM, GRID_MM)
        grid.setSpacing(GRID_MM / GRID_DIV, GRID_MM / GRID_DIV)
        self.view.addItem(grid)
        self.grid = grid
        self._ws_origin = None
        
        # --- Existing items ---
        self.imu=gl.GLLinePlotItem(width=5,antialias=True)
        self.vis=gl.GLLinePlotItem(width=4,antialias=True)
        self.axes=[gl.GLLinePlotItem(width=3,antialias=True) for _ in range(3)]
        self.hall_local_axes=[gl.GLLinePlotItem(width=6,antialias=True) for _ in range(3)]
        self.hall_local_zero=[gl.GLLinePlotItem(width=1,antialias=True) for _ in range(3)]
        self.world_flux_mean=gl.GLLinePlotItem(width=5,antialias=True)
        self.world_flux_inst=gl.GLLinePlotItem(width=2,antialias=True)
        self.world_flux_cloud=gl.GLScatterPlotItem(size=5,pxMode=True)
        for x in [self.imu,self.vis,*self.axes,*self.hall_local_axes,*self.hall_local_zero,self.world_flux_mean,self.world_flux_inst,self.world_flux_cloud]:
            self.view.addItem(x)
        
        # --- NEW: IMU Orientation Cube (3-axis attitude simulation) ---
        self.imu_cube = gl.GLLinePlotItem(width=3, antialias=True)
        self.imu_axes = gl.GLLinePlotItem(width=4, antialias=True)
        self.r0_marker = gl.GLLinePlotItem(width=6, antialias=True)
        self.view.addItem(self.imu_cube)
        self.view.addItem(self.imu_axes)
        self.view.addItem(self.r0_marker)
        self.imu_cube_scale = 80.0  # mm
        self.imu_axes_len = 120.0   # mm
        
        # --- NEW: Euler angle labels (2D overlay) ---
        self.euler_info = QtWidgets.QLabel("IMU 姿态：Roll=0.0° Pitch=0.0° Yaw=0.0°")
        self.euler_info.setStyleSheet("font-family: monospace; font-size: 12px; color: #e0e0e0; background: rgba(0,0,0,150); padding: 6px;")
        self.euler_info.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        self.euler_info.setWordWrap(True)
        # Add as overlay widget (will be positioned in resizeEvent)
        self.euler_info.setParent(self.view)
        self.euler_info.move(10, 10)
        self.euler_info.show()
        self.view.installEventFilter(self)
        self._size_overlay()
        
        # Opaque everywhere: additive blending turns any dense cluster (a hand in
        # the raw cloud, the middle of the brush) into a white blob.
        self.pc=gl.GLScatterPlotItem(size=1.5,pxMode=True,glOptions='opaque')
        self.view.addItem(self.pc)
        self._pc_key = None
        # Paper frame (camera->paper rotation + origin); everything drawn here is
        # in paper millimetres so the raw cloud lands on the same grid as the mask.
        self._R = None
        self._o = None
        # Masked points, drawn on top of the cloud so the target is obvious.
        # Opaque, not additive: overlapping additive red saturates to white, which
        # is exactly the white core the mask cloud used to show in its middle.
        self.pc_hi=gl.GLScatterPlotItem(size=5.0,pxMode=True,glOptions='opaque')
        self.view.addItem(self.pc_hi)
        # Paper block points, so the coordinate chain can be verified visually.
        self.pc_paper=gl.GLScatterPlotItem(size=4.5,pxMode=True,glOptions='opaque')
        self.view.addItem(self.pc_paper)
        self._paper_ref = None
        _label_font = QtGui.QFont("Microsoft YaHei", 13)
        self.lbl_clamp = gl.GLTextItem(pos=(0.0, 0.0, 0.0), text="笔夹",
                                       color=(255, 214, 120, 255), font=_label_font,
                                       glOptions='translucent')
        self.lbl_brush = gl.GLTextItem(pos=(0.0, 0.0, 0.0), text="毛笔",
                                       color=(255, 120, 110, 255), font=_label_font,
                                       glOptions='translucent')
        self.view.addItem(self.lbl_clamp)
        self.view.addItem(self.lbl_brush)
        # "纸面": an actual sheet inside the grid, so the writing surface is an
        # object instead of something the grid merely implies.
        self.paper_sheet = gl.GLMeshItem(smooth=False, drawEdges=False,
                                         glOptions='translucent')
        self.paper_sheet.setVisible(False)
        self.view.addItem(self.paper_sheet)
        self.paper_edge = gl.GLLinePlotItem(width=2.0, antialias=True,
                                            glOptions='translucent')
        self.paper_edge.setVisible(False)
        self.view.addItem(self.paper_edge)
        # "纸面" lettering is a textured quad lying in the plane, not a screen-space
        # label: it must foreshorten with the grid like print on real paper.
        self.paper_text = gl.GLImageItem(np.zeros((2, 2, 4), np.uint8), smooth=True,
                                         glOptions='translucent')
        self.paper_text.setVisible(False)
        self.view.addItem(self.paper_text)
        # Tip marker + shaft line work even when the target returns no depth.
        self.tip_marker=gl.GLScatterPlotItem(size=12.0,pxMode=True); self.view.addItem(self.tip_marker)
        self._hl_ref = None
        self.tip_axis=gl.GLLinePlotItem(width=4,antialias=True); self.view.addItem(self.tip_axis)
        self.info=QtWidgets.QLabel("三维场景：等待数据")
        self.info.setWordWrap(True)
        self.info.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        L.addWidget(self.info)
        self.show_pc=True
        self.world_anchor=np.array([-220.0,-220.0,90.0],float)

    def _size_overlay(self):
        self.euler_info.setMaximumWidth(max(100, min(320, self.view.width()-20)))
        self.euler_info.adjustSize()
        self.euler_info.move(10, 10)

    def eventFilter(self, obj, event):
        if obj is self.view and event.type() == QtCore.QEvent.Resize:
            self._size_overlay()
            # The overview panel is wide and short; refitting on resize keeps the
            # sheet filling it instead of shrinking into a patch.
            self.fit_paper_view()
            # A resize can be followed by one more layout pass (the info label
            # rewraps), so fit once more when the event loop has settled.
            if not getattr(self, "_fit_pending", False):
                self._fit_pending = True
                QtCore.QTimer.singleShot(0, self._deferred_fit)
        return super().eventFilter(obj, event)

    def _deferred_fit(self):
        self._fit_pending = False
        self.fit_paper_view()

    def to_paper(self, pts):
        """Camera millimetres -> paper millimetres (identity until the frame exists)."""
        a = np.asarray(pts, float)
        if self._R is None or self._o is None or not len(a):
            return a
        return (self._R @ (a - self._o).T).T

    def set_paper_ref(self, R, origin_mm):
        """Adopt the current camera->paper transform (None clears it)."""
        if R is None or origin_mm is None:
            self._R = None
            self._o = None
        else:
            self._R = np.asarray(R, float).reshape(3, 3)
            self._o = np.asarray(origin_mm, float).reshape(3)

    def _draw_pointcloud(self, camera):
        # update_scene() runs every tick; re-uploading the same frame is pure cost.
        pid = None if camera is None else camera.get("packet_id")
        key = (pid, id(self._R))
        if key == self._pc_key:
            return
        self._pc_key = key
        if not self.show_pc or camera is None or camera.get("pointcloud") is None:
            self.pc.setData(pos=np.empty((0,3)),size=1.2,color=(.65,.65,.65,.0)); return
        p=np.asarray(camera["pointcloud"])
        if p.ndim==3 and p.shape[2]>=3: p=p[::8,::8,:3].reshape(-1,3)
        elif p.ndim==2 and p.shape[1]>=3: p=p[::64,:3]
        else: p=np.empty((0,3))
        p=p[np.isfinite(p).all(1)] if len(p) else p
        if len(p):
            med=np.median(np.linalg.norm(p,axis=1))
            p=p*(1000 if med<10 else 1)
            p=p[np.linalg.norm(p,axis=1)<3000][:12000]
            self.pc.setData(pos=self.to_paper(p),size=1.2,color=(.30,.34,.40,1.0))
        else:
            self.pc.setData(pos=np.empty((0,3)),size=1.2,color=(.65,.65,.65,.0))

    def set_paper_frame(self, frame_camera=True):
        """Grid = the paper plane (XY at z=0) with the block at its far corner:
        the sheet extends into -x/-y, exactly like paper in front of the user.

        GLGridItem already builds its lines in the XY plane (pyqtgraph 0.14:
        ``set1[:,1] = yvals``, z = 0), so rotating it here would stand the paper
        up as a vertical wall and leave the block floating off it.
        """
        half = GRID_MM / 2.0
        self.grid.resetTransform()
        self.grid.translate(-half, -half, 0)   # origin (block) at the +x/+y corner
        self._ws_origin = [0.0, 0.0, 0.0]
        self._place_paper_sheet()
        if frame_camera:
            # Fit the sheet to the live viewport instead of a fixed distance: the
            # panel is wide and short, and a fixed distance left the grid in a
            # small patch.
            self.view.setCameraPosition(pos=Vector(-half, -half, 0),
                                        elevation=46, azimuth=-90)
            self.fit_paper_view()

    def _ndc_extent(self, pts):
        """Half width/height of the projected points in normalised device coords.

        Measured as (max-min)/2 rather than max(|x|,|y|): the latter silently
        assumes the camera looks at the centre of what it is measuring, and
        then compensates for an off-centre camera by zooming out.
        """
        w = max(1, int(self.view.width()))
        h = max(1, int(self.view.height()))
        proj = self.view.projectionMatrix((0, 0, w, h), (0, 0, w, h))
        m = proj * self.view.viewMatrix()
        xs, ys = [], []
        for p in pts:
            v = m.map(QtGui.QVector3D(float(p[0]), float(p[1]), float(p[2])))
            xs.append(v.x())
            ys.append(v.y())
        if not xs:
            return 0.0, 0.0
        return 0.5 * (max(xs) - min(xs)), 0.5 * (max(ys) - min(ys))

    def fit_paper_view(self, target=0.92):
        """Pick the camera distance that makes the sheet fill the viewport.

        An analytic estimate is not enough: at 46 deg elevation the near edge of
        the sheet sits much closer to the camera than the far edge, so the
        perspective term dominates and a sine-based guess zooms in far too much.
        Projecting the real corners and bisecting on distance is exact.
        """
        if self._ws_origin is None:
            return None
        el = float(self.view.opts.get("elevation") or 46.0)
        az = float(self.view.opts.get("azimuth") or -90.0)
        half = GRID_MM
        centre = -GRID_MM / 2.0          # look at the middle of the paper
        pts = [(-half, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, -half, 0.0),
               (-half, -half, 0.0), (0.0, 0.0, 120.0)]
        lo, hi = 150.0, 6000.0
        for _ in range(22):
            mid = 0.5 * (lo + hi)
            self.view.setCameraPosition(pos=Vector(centre, centre, 0.0),
                                        distance=mid, elevation=el, azimuth=az)
            hw, hh = self._ndc_extent(pts)
            if max(hw, hh) > target:
                lo = mid
            else:
                hi = mid
        self.view.setCameraPosition(pos=Vector(centre, centre, 0.0),
                                    distance=hi, elevation=el, azimuth=az)
        return hi

    @staticmethod
    def _text_texture(text="纸面", w=512, h=256, size_frac=0.74):
        """RGBA texture with the lettering, transparent background.

        GLImageItem wants (x, y, 4) ubyte, so the QImage rows are transposed after
        rasterising with QPainter.
        """
        img = QtGui.QImage(w, h, QtGui.QImage.Format_RGBA8888)
        img.fill(0)
        painter = QtGui.QPainter(img)
        painter.setRenderHints(QtGui.QPainter.Antialiasing |
                               QtGui.QPainter.TextAntialiasing)
        font = QtGui.QFont("Microsoft YaHei")
        font.setPixelSize(int(h * size_frac))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(236, 230, 208, 210))
        painter.drawText(img.rect(), QtCore.Qt.AlignCenter, text)
        painter.end()
        arr = np.frombuffer(img.constBits(), np.uint8).reshape(h, w, 4).copy()
        # OpenGL puts the first uploaded row at v=0 (the bottom of the quad) while
        # QImage row 0 is the top, so the rows are reversed or the text lands
        # upside-down on the plane.
        arr = arr[::-1]
        return np.ascontiguousarray(arr.transpose(1, 0, 2))

    def _place_paper_sheet(self, inset=40.0, z=0.8):
        """Translucent sheet inside the grid: the paper the brush writes on.

        The sheet is inset from the grid edges so the grid stays readable as the
        work area, and its far corner clears the clamp block at the origin.
        """
        x0, y0 = -GRID_MM + inset, -GRID_MM + inset
        x1, y1 = -inset, -inset
        v = np.array([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]], float)
        f = np.array([[0, 1, 2], [0, 2, 3]], np.uint32)
        self.paper_sheet.setMeshData(vertexes=v, faces=f,
                                     color=(0.93, 0.90, 0.80, 0.18))
        self.paper_sheet.setVisible(True)
        edge = np.array([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z],
                         [x0, y0, z]], float)
        self.paper_edge.setData(pos=edge, color=(0.93, 0.88, 0.70, 0.85))
        self.paper_edge.setVisible(True)

        tex = self._text_texture()
        ih, iw = tex.shape[1], tex.shape[0]
        self.paper_text.setData(tex)
        scale = 320.0 / float(iw)                 # 320 mm wide lettering
        self.paper_text.resetTransform()
        self.paper_text.scale(scale, scale, 1.0)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        self.paper_text.translate(cx - iw * scale / 2.0,
                                  cy - ih * scale / 2.0, z + 0.6)
        self.paper_text.setVisible(True)

    def set_workspace(self, origin_mm, frame_camera=False):
        """Put the grid on the table plane, centred on the block, and frame the view
        there. Centring (rather than cornering) guarantees the cloud is inside it."""
        try:
            x, y, z = [float(v) for v in origin_mm]
        except (TypeError, ValueError):
            return
        self.grid.resetTransform()
        self.grid.rotate(90, 1, 0, 0)          # lay flat: XZ plane (table top)
        self.grid.translate(x, y, z)           # centre on the block
        self._ws_origin = (x, y, z)
        if frame_camera:
            self.view.setCameraPosition(pos=Vector(x, y, z), distance=900,
                                        elevation=25, azimuth=-55)

    def _draw_paper(self, pts):
        """Paper-block points (white) so the coordinate chain is checkable."""
        if pts is self._paper_ref:
            return
        self._paper_ref = pts
        empty = np.empty((0, 3))
        if pts is None or len(pts) == 0:
            self.pc_paper.setData(pos=empty, size=4.5, color=(0, 0, 0, 0))
            self.lbl_clamp.setData(text="")
            return
        p = np.asarray(pts, float)
        p = p[np.isfinite(p).all(1)] if len(p) else p
        p = p[np.linalg.norm(p, axis=1) > 1][:8000]
        if not len(p):
            self.pc_paper.setData(pos=empty, size=3.0, color=(0, 0, 0, 0))
            self.lbl_clamp.setData(text="")
            return
        self.pc_paper.setData(pos=p, size=4.5, color=(1.0, 1.0, 1.0, 0.95))
        c = p.mean(0)
        self.lbl_clamp.setData(text="笔夹",
                               pos=(float(c[0]) + 70.0, float(c[1]) + 40.0,
                                    float(c[2]) + 35.0))

    def _draw_highlight(self, pts):
        """Masked 3D points, drawn on top of the cloud.

        update_scene() runs every tick (~30 Hz) while the highlight only changes
        when a new SamResult arrives, so skip re-uploading an unchanged array;
        a few tens of thousands of points per tick stalls software OpenGL.
        """
        if pts is self._hl_ref:
            return
        self._hl_ref = pts
        empty = np.empty((0, 3))
        if pts is None or len(pts) == 0:
            self.pc_hi.setData(pos=empty, size=5.0, color=(0, 0, 0, 0))
            self.lbl_brush.setData(text="")
            return
        p = np.asarray(pts, float)
        p = p[np.isfinite(p).all(1)] if len(p) else p
        p = p[np.linalg.norm(p, axis=1) > 1][:6000]
        if not len(p):
            self.pc_hi.setData(pos=empty, size=5.0, color=(0, 0, 0, 0))
            self.lbl_brush.setData(text="")
            return
        # Opaque red: additive blending turned the dense middle of the body white.
        self.pc_hi.setData(pos=p, size=5.0, color=(0.95, 0.10, 0.10, 1.0))
        c = p.mean(0)
        # Label to the LEFT of the shaft: the block's label sits on the right.
        self.lbl_brush.setData(text="毛笔",
                               pos=(float(c[0]) - 150.0, float(c[1]) - 10.0,
                                    float(np.percentile(p[:, 2], 92)) + 40.0))

    def update_scene(self, camera=None, pose=None, vision=None, hall=None, highlight=None,
                     brush_pose=None, paper_cloud=None):
        O=np.zeros(3)
        for item in [self.imu,self.vis,*self.axes,*self.hall_local_axes,*self.hall_local_zero,self.world_flux_mean,self.world_flux_inst,self.imu_cube,self.imu_axes,self.r0_marker]:
            _empty(item)
        self.world_flux_cloud.setData(pos=np.empty((0,3)), size=5, color=(0.0,0.0,0.0,0.0))
        hall_txt="霍尔：无数据"
        if pose and pose.get("reference_locked") and "brush_axis_x" in pose:
            z=np.array([pose["brush_axis_x"],pose["brush_axis_y"],pose["brush_axis_z"]],float)
            x=np.array([pose["brush_x_axis_x"],pose["brush_x_axis_y"],pose["brush_x_axis_z"]],float)
            y=np.array([pose["brush_y_axis_x"],pose["brush_y_axis_y"],pose["brush_y_axis_z"]],float)
            self.imu.setData(pos=np.vstack([O,O+z*260]),color=(1,1,1,1))
            for item,v,col in zip(self.axes,[x,y,z],[(1,0,0,1),(0,1,0,1),(0,0,1,1)]):
                item.setData(pos=np.vstack([O,O+v*100]),color=col)
            
            # --- NEW: IMU Orientation Brush Stroke & Axes (3-axis attitude simulation) ---
            if "brush_q_w" in pose and "brush_q_x" in pose and "brush_q_y" in pose and "brush_q_z" in pose:
                q = np.array([pose["brush_q_w"], pose["brush_q_x"], pose["brush_q_y"], pose["brush_q_z"]], float)
                R = _quat_to_R(q)
                
                # Brush +Z is tip -> tail. Bristles start at the paper tip (O)
                # and widen toward the ferrule, NOT beyond the tail.
                stroke_pos = O
                stroke_verts, stroke_colors = _make_brush_stroke(
                    segments=16, length=65.0, base_width=23.0, tip_width=2.5
                )
                # Rotate and translate: stroke local +Z aligns with brush shaft (z)
                stroke_verts = (R @ stroke_verts.T).T + stroke_pos
                self.imu_cube.setData(pos=stroke_verts, color=stroke_colors)
                
                # Render IMU axes at brush origin
                axes_verts, axes_colors = _make_axes(self.imu_axes_len)
                axes_verts = (R @ axes_verts.T).T + O
                self.imu_axes.setData(pos=axes_verts, color=axes_colors)
                
                # Update 2D euler angle overlay
                roll = pose.get("roll_about_brush_rel_deg", 0.0)
                pitch_x = pose.get("tilt_x_deg", 0.0)
                pitch_y = pose.get("tilt_y_deg", 0.0)
                yaw = pose.get("heading_rel_deg", 0.0)
                shaft_az = pose.get("shaft_azimuth_deg", 0.0)
                self.euler_info.setText(
                    f"IMU 姿态 (毛笔坐标系):\n"
                    f"  Roll (绕轴):     {roll:+7.1f}°\n"
                    f"  Pitch X (侧倾):  {pitch_x:+7.1f}°\n"
                    f"  Pitch Y (前后倾): {pitch_y:+7.1f}°\n"
                    f"  Yaw (偏航):      {yaw if yaw is not None else '—':>7}\n"
                    f"  Shaft Azimuth:   {shaft_az if shaft_az is not None else '—':>7}°"
                )
            else:
                _empty(self.imu_cube)
                _empty(self.imu_axes)
                _empty(self.r0_marker)
                self.euler_info.setText("IMU 姿态：等待四元数数据")
            
            if hall and hall.get("present") and hall.get("runtime_mapping",{}).get("compatible",True):
                ratio=float(hall.get("sensor_origin_ratio_on_brush",0.65))
                S=O+z*(260*ratio)
                comps=hall.get("brush_components_mT",{})
                vals=[float(comps.get("x",0.0)), float(comps.get("y",0.0)), float(comps.get("z",0.0))]
                basis=[x,y,z]
                cols=[(1,0.35,0.35,0.96),(0.25,0.95,0.45,0.96),(0.35,0.55,1,0.96)]
                vmax=max(0.05, max(abs(v) for v in vals))
                for zero_item, item, val, vec, col in zip(self.hall_local_zero, self.hall_local_axes, vals, basis, cols):
                    zero_item.setData(pos=np.vstack([S-vec*34,S+vec*34]), color=(0.7,0.72,0.78,0.18))
                    half=65.0*abs(val)/vmax
                    item.setData(pos=np.vstack([S-vec*half, S+vec*half]), color=col)

                W0=self.world_anchor
                mean=hall.get("world_mean_unit"); inst=hall.get("world_unit"); B=float(hall.get("B_total_mT",0.0))
                if mean is not None:
                    mu=np.asarray(mean,float)
                    self.world_flux_mean.setData(pos=np.vstack([W0,W0+mu*(120+min(80,B*180))]), color=(0.2,1.0,1.0,0.98))
                if inst is not None:
                    iu=np.asarray(inst,float)
                    self.world_flux_inst.setData(pos=np.vstack([W0,W0+iu*(110+min(70,B*170))]), color=(1.0,1.0,0.55,0.75))
                hist=np.asarray(hall.get("world_history_xyz",[]),float)
                if hist.size:
                    H=hist.copy()
                    mags=np.linalg.norm(H,axis=1)
                    mask=mags>1e-9
                    H=H[mask]; mags=mags[mask]
                    if len(H):
                        U=H/mags[:,None]
                        pts=W0 + U*(95 + np.minimum(85,mags[:,None]*160))
                        self.world_flux_cloud.setData(pos=pts, size=4, color=(0.2,1.0,1.0,0.22))
                hall_txt=f'霍尔 |B|={B:.3f} mT | 世界磁通固定显示'
            elif hall and hall.get("present"):
                hall_txt="霍尔外参与当前 PoseMapper 安装方向不兼容；已隐藏三维映射"
        else:
            # No valid pose - clear IMU visualization
            _empty(self.imu)
            _empty(self.imu_cube)
            _empty(self.imu_axes)
            _empty(self.r0_marker)
            for item in self.axes:
                _empty(item)
            self.euler_info.setText("等待 UP0 确认与参考锁定：笔尖向下、笔尾向上，R0 朝纸面 +X")
        
        if vision and vision.get("ok") and "axis_camera" in vision:
            a=np.asarray(vision["axis_camera"],float)
            o=np.asarray(vision.get("origin_camera_mm",[0,0,0]),float)
            ln=float(vision.get("visible_length_mm",220) or 220)
            seg=self.to_paper(np.vstack([o-a*ln*.5,o+a*ln*.5]))
            self.vis.setData(pos=seg,color=(1,1,0,1))
        self._draw_pointcloud(camera)
        self._draw_paper(paper_cloud)
        self._draw_highlight(highlight)
        if brush_pose and brush_pose.get("pose_ok") and brush_pose.get("tip_camera_mm") \
                and brush_pose.get("axis_camera"):
            tp = self.to_paper(np.asarray(brush_pose["tip_camera_mm"], float).reshape(1, 3))[0]
            ax = np.asarray(brush_pose["axis_camera"], float)
            self.tip_marker.setData(pos=tp.reshape(1, 3), size=12.0, color=(0.2, 1.0, 0.5, 1.0))
            self.tip_axis.setData(pos=np.vstack([tp - ax * 20.0, tp + ax * 140.0]),
                                  color=(0.35, 0.85, 1.0, 1.0))
        else:
            self.tip_marker.setData(pos=np.empty((0, 3)), size=12.0, color=(0, 0, 0, 0))
            self.tip_axis.setData(pos=np.empty((0, 3)), color=(0, 0, 0, 0))
        self.info.setText("白色=IMU 映射 | 黄色=视觉（相机坐标系） | RGB=毛笔局部轴 | 黄色短线=R0 +X 标记 | 笔杆上的粗红绿蓝=局部霍尔瞬时分量（居中） | 左下角青/黄=世界磁通均值/瞬时 | 纸面网格=" + f"{GRID_MM:.0f} mm ({GRID_MM / GRID_DIV:.0f} mm 格) | " + "蓝/红/绿立方体=IMU 三轴姿态 | " + hall_txt)
