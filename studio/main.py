
try:
    from .learning_support import anchor as _help_anchor
except ImportError:
    from learning_support import anchor as _help_anchor
import argparse,json,sys,time,os,csv,math
from collections import deque
from pathlib import Path
import numpy as np, cv2
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent;sys.path.insert(0,str(HERE))

def _load_saved_reference(root, horizontal=False):
    """R0 saved at the last lock, else the last committed profile of the SAME mode.

    Each reference mode keeps its own sidecar so a vertical lock never leaks into
    horizontal mode (the two are ~90 deg apart and would be rejected anyway).
    The profile fallback is mode-checked for the same reason: committing a flat
    profile must not silently become the vertical start pose, and vice versa.
    """
    name = ("last_horizontal_reference.json" if horizontal
            else "last_up0_reference.json")
    side = Path(root)/"runtime"/name
    try:
        if side.is_file():
            R=np.asarray(json.loads(side.read_text(encoding="utf-8"))["R_board_from_fusion"],float)
            if R.shape==(3,3):
                return R
    except Exception:
        pass
    try:
        active=json.loads((Path(root)/"config"/"pose_mapping_profile_active.json")
                          .read_text(encoding="utf-8"))
        prof_path=Path(active.get("path") or "")
        if not prof_path.is_file():
            return None
        prof=json.loads(prof_path.read_text(encoding="utf-8"))
        # Legacy profiles predate reference_mode and are vertical by definition.
        prof_mode=prof.get("reference_mode","vertical")
        if prof_mode != ("horizontal" if horizontal else "vertical"):
            return None
        R=prof.get("startup_reference",{}).get("R_board_from_fusion")
        if R is None:
            return None
        R=np.asarray(R,float)
        return R if R.shape==(3,3) else None
    except Exception:
        return None

from sources import HP60CSource,BrushSource
from pose_mapper import PoseMapper
from core import HotPatch
from sam3_client import SAM3Client
from vision_pose import VisionPoseEstimator,compare_axes
from agent_control import AgentControl
from mapper_debug import MapperDebug
from scene3d import Scene3D
from pose_calibration import PoseCalibrationSession
from pose_calibration_ui import PoseCalibrationPanel
from hall_mount import HallMountModel
from hall_panel import HallPanel
from hall_extrinsic import HallExtrinsicCalibration
from hall_extrinsic_ui import HallExtrinsicPanel
from responsive_workspace import ResponsiveWorkspace
from quality_monitor import AcquisitionQualityMonitor
from material_theme import apply_theme, PALETTES, MODE_NAMES
import journey_motion
from journey import JourneyDirector
from studio_sections import SectionNavigation, VIEW_PRESETS
from research_panels import AcquisitionQualityPanel, AgentAuditPanel, RCStudioHandoffPanel, AgentWorkflowPanel
from acquisition_session import AcquisitionSession
from data_handoff import save_manifest
from rcstudio_bridge import probe_rcstudio
from PySide6 import QtCore,QtWidgets,QtGui
import pyqtgraph as pg

class Img(pg.GraphicsLayoutWidget):
    def __init__(self):super().__init__();v=self.addViewBox(lockAspect=True);self.i=pg.ImageItem(axisOrder="row-major");v.addItem(self.i);v.invertY(True)
    def set(self,a):
        if a is not None:self.i.setImage(np.asarray(a),autoLevels=True)

def overlay(rgb,mask=None,axis_text=None):
    if rgb is None:return None
    a=np.asarray(rgb).copy()
    if a.ndim==3 and a.shape[2]==4:a=a[:,:,:3]
    if mask is not None and mask.shape==a.shape[:2]:
        edge=cv2.Canny((mask.astype(np.uint8)*255),50,150)>0
        a[edge]=255
    if axis_text:cv2.putText(a,axis_text,(15,30),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2,cv2.LINE_AA)
    return a

# ---- Guofeng colormap (256-entry interpolated) ----
# Define key colors at specific indices, then interpolate to full 256
_GUOFENG_KEY = {
    0:   [0, 0, 0],       # 墨黑
    10:  [10, 2, 1],
    20:  [20, 4, 2],
    30:  [30, 6, 3],
    40:  [40, 8, 4],
    50:  [50, 10, 5],
    60:  [60, 12, 6],
    70:  [70, 14, 7],
    80:  [80, 16, 8],
    90:  [90, 18, 9],
    100: [100, 20, 10],
    110: [110, 25, 10],
    120: [120, 30, 10],
    130: [130, 35, 10],
    140: [140, 40, 10],
    150: [150, 45, 10],
    160: [160, 50, 10],
    170: [170, 55, 10],
    180: [180, 60, 10],
    190: [190, 65, 10],
    200: [200, 70, 10],
    210: [210, 80, 15],
    220: [220, 90, 20],
    230: [230, 100, 25],
    240: [240, 110, 30],
    250: [250, 120, 35],
    255: [255, 130, 40],
}

_GUOFENG_LUT = np.zeros((256, 3), dtype=np.uint8)
prev_idx = 0
prev_color = _GUOFENG_KEY[0]
for i in range(256):
    if i in _GUOFENG_KEY:
        prev_idx = i
        prev_color = _GUOFENG_KEY[i]
        _GUOFENG_LUT[i] = prev_color
    else:
        # Find next defined key
        next_idx = min([k for k in _GUOFENG_KEY.keys() if k > i] + [255])
        next_color = _GUOFENG_KEY[next_idx]
        t = (i - prev_idx) / (next_idx - prev_idx)
        _GUOFENG_LUT[i] = [int(prev_color[j] * (1-t) + next_color[j] * t) for j in range(3)]

def apply_colormap(depth_mm, colormap_type=3, mix=1.0, brightness=0.0, contrast=1.0,
                   depth_min=0.0, depth_max=1.0, near_mm=100.0, far_mm=850.0):
    """Apply colormap to depth image with adjustable parameters."""
    if depth_mm is None:
        return None
    d = depth_mm.astype(np.float32)
    # Normalize by physical range
    d = (d - near_mm) / (far_mm - near_mm)
    d = np.clip(d, depth_min, depth_max)
    # Stretch to [0,1] within selected range
    rng = depth_max - depth_min
    if rng > 1e-6:
        d = (d - depth_min) / rng
    else:
        d = np.zeros_like(d)
    # Brightness/contrast
    d = d * contrast + brightness
    d = np.clip(d, 0.0, 1.0)
    # Select colormap
    if colormap_type == 0:  # JET
        lut = cv2.applyColorMap((d*255).astype(np.uint8), cv2.COLORMAP_JET)
    elif colormap_type == 1:  # Rainbow
        lut = cv2.applyColorMap((d*255).astype(np.uint8), cv2.COLORMAP_RAINBOW)
    elif colormap_type == 2:  # Ironbow
        lut = cv2.applyColorMap((d*255).astype(np.uint8), cv2.COLORMAP_BONE)
    else:  # Guofeng
        idx = (d * 255).astype(np.uint8)
        lut = _GUOFENG_LUT[idx]
        lut = cv2.cvtColor(lut, cv2.COLOR_RGB2BGR)
    # Mix with grayscale
    if mix < 1.0:
        gray = cv2.cvtColor((d*255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        lut = (lut * mix + gray * (1.0 - mix)).astype(np.uint8)
    return lut

def overlay(rgb,mask=None,axis_text=None):
    if rgb is None:return None
    a=np.asarray(rgb).copy()
    if a.ndim==3 and a.shape[2]==4:a=a[:,:,:3]
    if mask is not None and mask.shape==a.shape[:2]:
        edge=cv2.Canny((mask.astype(np.uint8)*255),50,150)>0
        a[edge]=255
    if axis_text:cv2.putText(a,axis_text,(15,30),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2,cv2.LINE_AA)
    return a

class ValidationPanel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__();L=QtWidgets.QVBoxLayout(self)
        self.big=QtWidgets.QLabel("SAM3 waiting…");self.big.setStyleSheet("font-size:19px;font-weight:700")
        self.big.setWordWrap(True)
        self.big.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        L.addWidget(self.big)
        self.detail=_help_anchor(QtWidgets.QPlainTextEdit(), 'eb.view.validation');self.detail.setReadOnly(True);self.detail.setMaximumHeight(330);L.addWidget(self.detail)
        self.plot=_help_anchor(pg.PlotWidget(title="IMU ↔ Vision shaft error"), 'eb.view.validation');self.plot.setLabel("left","deg");self.plot.setLabel("bottom","samples")
        self.curve=self.plot.plot();self.err=deque(maxlen=600);L.addWidget(self.plot)
    def update_result(self,d):
        if not d:return
        e=d.get("shaft_error_deg")
        self.big.setText(("SHAFT ERROR %.2f°"%e) if e is not None else "Vision shaft OK — camera→board rotation not enabled")
        self.detail.setPlainText(json.dumps(d,ensure_ascii=False,indent=2,default=lambda x:np.asarray(x).tolist()))
        self.err.append(np.nan if e is None else e);self.curve.setData(list(self.err))

# ---- Depth Colormap Control Panel ----
class ColormapControlPanel(QtWidgets.QWidget):
    def __init__(self, on_change_callback):
        super().__init__()
        self.on_change = on_change_callback
        L = QtWidgets.QVBoxLayout(self)
        L.setContentsMargins(8,8,8,8)
        L.setSpacing(8)

        # Title
        title = QtWidgets.QLabel("深度图色彩控制")
        title.setObjectName("section_heading")
        L.addWidget(title)

        # Colormap type
        self.cmb_type = _help_anchor(QtWidgets.QComboBox(), 'eb.depth.type')
        self.cmb_type.addItems(["JET (经典)", "Rainbow (彩虹)", "Ironbow (铁黑)", "Guofeng 国风 (默认)"])
        self.cmb_type.setCurrentIndex(3)
        self.cmb_type.currentIndexChanged.connect(self._emit)
        L.addWidget(QtWidgets.QLabel("色图类型"))
        L.addWidget(self.cmb_type)

        # Mix
        self.sld_mix = self._make_slider("混合度", 0, 100, 100, "与灰度混合比例")
        L.addWidget(self.sld_mix[0]); L.addLayout(self._slider_row(self.sld_mix))

        # Brightness
        self.sld_bright = self._make_slider("亮度", -100, 100, 0, "亮度偏移")
        L.addWidget(self.sld_bright[0]); L.addLayout(self._slider_row(self.sld_bright))

        # Contrast
        self.sld_contrast = self._make_slider("对比度", 10, 300, 100, "对比度倍数")
        L.addWidget(self.sld_contrast[0]); L.addLayout(self._slider_row(self.sld_contrast))

        # Depth range min/max
        self.sld_dmin = self._make_slider("深度范围Min", 0, 99, 0, "深度范围下限(%)")
        self.sld_dmax = self._make_slider("深度范围Max", 1, 100, 100, "深度范围上限(%)")
        L.addWidget(QtWidgets.QLabel("深度范围裁剪"))
        L.addWidget(self.sld_dmin[0]); L.addLayout(self._slider_row(self.sld_dmin))
        L.addWidget(self.sld_dmax[0]); L.addLayout(self._slider_row(self.sld_dmax))

        # Near/Far
        self.spn_near = _help_anchor(QtWidgets.QSpinBox(), 'eb.depth.near'); self.spn_near.setRange(0, 10000); self.spn_near.setValue(0); self.spn_near.setSuffix(" mm")
        self.spn_far = _help_anchor(QtWidgets.QSpinBox(), 'eb.depth.far'); self.spn_far.setRange(0, 10000); self.spn_far.setValue(4000); self.spn_far.setSuffix(" mm")
        self.spn_near.valueChanged.connect(self._emit)
        self.spn_far.valueChanged.connect(self._emit)
        L.addWidget(QtWidgets.QLabel("物理距离范围"))
        row_nf = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(row_nf); h.setContentsMargins(0,0,0,0)
        h.addWidget(QtWidgets.QLabel("近")); h.addWidget(self.spn_near); h.addWidget(QtWidgets.QLabel("远")); h.addWidget(self.spn_far)
        L.addWidget(row_nf)

        # Reset button
        btn_reset = _help_anchor(QtWidgets.QPushButton("重置为国风默认"), 'eb.depth.reset')
        btn_reset.clicked.connect(self._reset_defaults)
        L.addWidget(btn_reset)

        L.addStretch()

    def _make_slider(self, label, min_v, max_v, default, tooltip):
        lbl = QtWidgets.QLabel(label)
        lbl.setToolTip(tooltip)
        sld = _help_anchor(QtWidgets.QSlider(QtCore.Qt.Horizontal), 'eb.depth.' + {'混合度': 'mix', '亮度': 'brightness', '对比度': 'contrast', '深度范围Min': 'dmin', '深度范围Max': 'dmax'}[label])
        sld.setRange(min_v, max_v)
        sld.setValue(default)
        sld.setToolTip(tooltip)
        val_lbl = QtWidgets.QLabel(str(default))
        val_lbl.setMinimumWidth(40)
        sld.valueChanged.connect(lambda v: (val_lbl.setText(str(v)), self._emit()))
        return lbl, sld, val_lbl

    @staticmethod
    def _slider_row(parts):
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(parts[1], 1)
        row.addWidget(parts[2])
        return row

    def _emit(self):
        if self.on_change:
            self.on_change()

    def _reset_defaults(self):
        self.cmb_type.setCurrentIndex(3)
        self.sld_mix[1].setValue(100)
        self.sld_bright[1].setValue(0)
        self.sld_contrast[1].setValue(100)
        self.sld_dmin[1].setValue(0)
        self.sld_dmax[1].setValue(100)
        self.spn_near.setValue(100)
        self.spn_far.setValue(850)
        self._emit()

    def get_params(self):
        return {
            "colormap_type": self.cmb_type.currentIndex(),
            "mix": self.sld_mix[1].value() / 100.0,
            "brightness": self.sld_bright[1].value() / 100.0,
            "contrast": self.sld_contrast[1].value() / 100.0,
            "depth_min": self.sld_dmin[1].value() / 100.0,
            "depth_max": self.sld_dmax[1].value() / 100.0,
            "near_mm": float(self.spn_near.value()),
            "far_mm": float(self.spn_far.value()),
        }

class _StatusRelay:
    """statusBar() stand-in when hosted: messages go to the workbench status line."""
    def __init__(self, sink):
        self._sink = sink

    def showMessage(self, text, timeout=0):
        self._sink(text, timeout)

    def clearMessage(self):
        self._sink("", 0)


class _PanelDock(QtCore.QObject):
    """The old dock calls (show / isVisible / setVisible) mapped onto 收纳栏 sections."""
    visibilityChanged = QtCore.Signal(bool)

    def __init__(self, panel, keys):
        super().__init__(panel)
        self._panel, self._keys = panel, tuple(keys)

    def show(self):
        for key in reversed(self._keys):
            self._panel.reveal(key)

    def isVisible(self):
        return not self._panel.is_collapsed()

    def setVisible(self, value):
        if value:
            self.show()
        else:
            self._panel.set_collapsed(True)

    def setFloating(self, _value):
        pass


class Win(QtWidgets.QMainWindow):
    rcProbeReady = QtCore.Signal(dict)

    def __init__(self, a, embed=None):
        super().__init__()
        # embed: hosting by the workbench (see workbench_module.py). None keeps the
        # standalone window exactly as before.
        self._embed = dict(embed) if embed else None
        self._settings = QtCore.QSettings("E-Brush", "Studio")
        if self._embed:
            self.setWindowFlags(QtCore.Qt.Widget)
            self.setObjectName("ebrush_workbench")
            mode = self._embed.get("theme", "dark")
            self._theme_mode = mode if mode in PALETTES else "dark"
        else:
            # The theme opens in its night palette; a separate key keeps an old
            # Material "light" preference from overriding the new default.
            self._theme_mode = self._settings.value("ui/crane_theme", "dark")
            if self._theme_mode not in PALETTES:
                self._theme_mode = "dark"
            apply_theme(QtWidgets.QApplication.instance(), self._theme_mode)
        self._motion = journey_motion.state()
        self._motion.set_mode(self._theme_mode)
        if self._embed:
            self._motion.set_enabled(bool(self._embed.get("motion", True)))
        else:
            self._motion.set_enabled(str(self._settings.value("ui/motion", "true")).lower() != "false")
        self._backdrop = journey_motion.JourneyBackdrop(plain=bool(self._embed))
        self._splash_played = bool(self._embed)      # the workbench plays its own opening
        journey_motion.ClickBloom.install(QtWidgets.QApplication.instance())
        self._style_plots()
        self.rcProbeReady.connect(self._on_rc_probe_ready)
        screen = QtWidgets.QApplication.primaryScreen()
        if self._embed:
            pass                                       # the workbench window owns size and position
        elif screen is not None:
            available = screen.availableGeometry()
            self.resize(min(1580, max(720, int(available.width() * 0.94))),
                        min(960, max(550, int(available.height() * 0.90))))
        else:
            self.resize(1450, 850)
        if not self._embed:
            self.setMinimumSize(720, 520)
        _mode_zh = {"startup_reference": "竖直 UP0",
                    "startup_reference_horizontal": "平躺 UP0",
                    "relative": "相对", "calibration_session": "标定会话"}
        self.setWindowTitle(
            f"E-Brush Studio · 采集 / 标定 / 数据交接 · {_mode_zh.get(a.heading_mode, a.heading_mode)}")

        cfg = json.loads((ROOT/"config"/"vision_validation.json").read_text(encoding="utf-8"))
        self.cfg = cfg

        # Sources
        self.hp = HP60CSource(ROOT, a.camera_backend,
                              auto_reconnect=a.camera_reconnect,
                              auto_start_supervisor=a.camera_supervisor)
        self.hp.start()
        self.br = BrushSource(ROOT, a.port, a.baud, transport=a.brush_transport,
                              ble_name=a.ble_name, ble_address=a.ble_address)
        if not a.no_brush:
            self.br.start()

        # Core pipelines
        _horizontal = (a.heading_mode == "startup_reference_horizontal")
        saved_r0 = _load_saved_reference(ROOT, horizontal=_horizontal) \
            if a.auto_restore_reference else None
        _ref_cfg = {}
        try:
            _ref_cfg = (json.loads((ROOT/"config"/"ebrush_pose_calibration.json")
                                   .read_text(encoding="utf-8"))
                        .get("horizontal_reference", {}) or {})
        except Exception:
            _ref_cfg = {}
        self.pose = PoseMapper(
            ROOT/"config"/"ebrush_pose_calibration.json",
            heading_mode=a.heading_mode,
            reference_enabled=saved_r0 is not None,
            restore_reference=saved_r0,
            auto_restore_tolerance_deg=a.auto_restore_tolerance_deg,
            persist_reference_path=(ROOT/"runtime"/
                                    ("last_horizontal_reference.json" if _horizontal
                                     else "last_up0_reference.json")),
            ref_tilt_target_deg=float(_ref_cfg.get("tilt_from_vertical_target_deg", 90.0)),
            ref_tilt_tolerance_deg=float(_ref_cfg.get("tilt_tolerance_deg", 10.0)),
            ref_mark_horizontal_min=float(_ref_cfg.get("min_mark_horizontal", 0.25)))
        self.mapper_debug = MapperDebug(ROOT)
        self.pose_cal = PoseCalibrationSession(ROOT, self.pose, self.mapper_debug)
        self.hall = HallMountModel(ROOT)
        self.hall_cal = HallExtrinsicCalibration(ROOT, self.hall, self.pose, self.mapper_debug)
        self.patch = HotPatch(ROOT/"patches"/"visual_patch.py")
        self.state = {"camera": None, "brush": None, "pose": None, "hall": None}
        self.quality_monitor = AcquisitionQualityMonitor()
        self._last_quality = {}
        self._last_dashboard_update = 0.0
        self._last_display_token = None

        # SAM3
        sc = cfg["sam3"]
        key = os.environ.get(sc.get("api_key_env", "SAM3_API_KEY"), "")
        self.sam = SAM3Client(
            a.sam3_url or sc["base_url"], key,
            a.sam3_prompt or sc["prompt"],
            sc["jpeg_quality"], sc["timeout_s"],
            sc.get("clip_frames", 30), sc.get("clip_fps", 30),
            sc["min_interval_s"]
        )

        # Vision
        vc = cfg["vision"]
        self.vest = VisionPoseEstimator(vc["erode_px"], vc["ransac_threshold_mm"], vc["min_points"])
        cc = cfg["camera_to_board"]
        self.Rbc = np.asarray(cc["R_board_from_camera"], float) if cc.get("enabled") else None

        self.last_submitted = -1
        self.last_sam_result = -1
        self.last_validation = None

        # Agent
        self.agent = AgentControl(ROOT/"runtime", a.agent_host, a.agent_port)
        self.agent.session = AcquisitionSession(
            self.br, ROOT, quality_provider=lambda: self.agent.state().get("acquisition_quality", {}))
        self._register_agent_commands()
        self.agent.start()
        self._last_agent_flush = 0

        # Colormap state
        self.colormap_params = {
            "colormap_type": 3, "mix": 1.0, "brightness": 0.0, "contrast": 1.0,
            "depth_min": 0.0, "depth_max": 1.0, "near_mm": 0.0, "far_mm": 4000.0
        }

        # ---- UI: Toggle Grid Layout ----
        self.rgb = Img()
        self.dep = Img()
        self.maskview = Img()
        self.val = ValidationPanel()
        self.scene3d = Scene3D()
        self.hallui = HallPanel()
        self.calui = PoseCalibrationPanel()
        self.hallcalui = HallExtrinsicPanel()
        self.quality_panel = AcquisitionQualityPanel()
        self.audit_panel = AgentAuditPanel()
        self.workflow_panel = _help_anchor(AgentWorkflowPanel(), 'eb.workflow.events')
        self.workflow_panel.abortRequested.connect(self._abort_agent_recording)
        self.handoff_panel = RCStudioHandoffPanel()
        self.handoff_panel.probeRequested.connect(self._probe_rcstudio)
        self.handoff_panel.exportRequested.connect(self._export_handoff)

        self._views = [
            ("采集质量", self.quality_panel),
            ("彩色图像", self.rgb),
            ("深度图", self.dep),
            ("SAM3 掩膜叠加", self.maskview),
            ("IMU ↔ 视觉验证", self.val),
            ("三维场景", self.scene3d),
            ("霍尔磁通", self.hallui),
            ("姿态映射校准", self.calui),
            ("霍尔外参标定", self.hallcalui),
            ("Agent 操作审计", self.audit_panel),
            ("Agent 工作流", self.workflow_panel),
            ("RC Studio 数据交接", self.handoff_panel),
        ]
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main_layout = QtWidgets.QVBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        # Painted header: the goat and the marten travel through the chapters
        # of an acquisition (journey.py decides the chapter from real state;
        # see _update_journey).
        self.journey = JourneyDirector(
            minimum_frames=getattr(getattr(self.agent, "session", None), "minimum_frames", 150))
        self._last_journey_update = -1.0
        if self._embed:
            # Hosted: this header is the workbench top bar and the lamp sits among
            # its indicators; theme, motion and help buttons belong to the workbench.
            self.header = self._embed["header"]
            self.link_lamp = self._embed["lamp"]
            self.link_lamp.setToolTip("采集旅程的当前章节。数据流动或需关注时圆点呼吸；详细判断以“采集质量”面板为准")
        else:
            self.header = journey_motion.JourneyHeader()
            top = QtWidgets.QHBoxLayout(self.header)
            top.setContentsMargins(20, 9, 16, 9)
            top.setSpacing(10)
            brand_block = QtWidgets.QWidget()
            branding = QtWidgets.QVBoxLayout(brand_block)
            branding.setContentsMargins(0, 0, 0, 0)
            branding.setSpacing(3)
            branding.addStretch(1)
            brand = QtWidgets.QLabel("E·BRUSH STUDIO")
            brand.setObjectName("studio_brand")
            branding.addWidget(brand)
            subtitle = QtWidgets.QLabel("笔势感知与标定工作台")
            subtitle.setObjectName("studio_subtitle")
            branding.addWidget(subtitle)
            branding.addStretch(1)
            top.addWidget(brand_block)
            top.addStretch(1)
            # Controls are stacked (chapter lamp above the buttons) so the gap where
            # the goat and the marten walk stays wide even with both side docks open.
            controls = QtWidgets.QWidget()
            controls_col = QtWidgets.QVBoxLayout(controls)
            controls_col.setContentsMargins(0, 0, 0, 0)
            controls_col.setSpacing(4)
            buttons_row = QtWidgets.QHBoxLayout()
            buttons_row.setContentsMargins(0, 0, 0, 0)
            buttons_row.setSpacing(8)
            self.link_lamp = journey_motion.SealLamp("毛笔 · 检测中")
            self.link_lamp.setToolTip("采集旅程的当前章节。数据流动或需关注时圆点呼吸；详细判断以“采集质量”面板为准")
            controls_col.addWidget(self.link_lamp, 0, QtCore.Qt.AlignRight)
            self.motion_button = _help_anchor(QtWidgets.QToolButton(), 'ui.motion')
            self.motion_button.setCheckable(True)
            self.motion_button.setChecked(self._motion.enabled)
            self.motion_button.setEnabled(not self._motion.env_locked)
            self.motion_button.toggled.connect(self._toggle_motion)
            self._update_motion_button()
            buttons_row.addWidget(self.motion_button)
            self.theme_button = _help_anchor(QtWidgets.QToolButton(), 'ui.theme')
            self.theme_button.clicked.connect(self._toggle_theme)
            self._update_theme_button()
            buttons_row.addWidget(self.theme_button)
            self.learning_button = _help_anchor(QtWidgets.QPushButton("帮助 · 新手入门"), "ui.help")
            self.learning_button.clicked.connect(lambda: self.learning.open_center(courses=True))
            buttons_row.addWidget(self.learning_button)
            controls_col.addLayout(buttons_row)
            top.addWidget(controls)
            main_layout.addWidget(self.header)

        self.navigation = SectionNavigation()
        self.navigation.sectionChanged.connect(self._select_section)

        # A width-aware workspace replaces the old fixed three-column grid.
        # Persistent views keep their camera, OpenGL and calibration state.
        self.workspace = ResponsiveWorkspace(self._views, compact=bool(self._embed),
                                             icon=(self._embed or {}).get("icon"))
        self.workspace.sidebarToggleRequested.connect(self._toggle_sidebars)
        self.workspace.resetLayoutRequested.connect(self._reset_ui_layout)
        if self._embed:
            # Hosted page: 收纳栏 on the left, one slim toolbar (section tabs +
            # layout icons + views menu) above the views.
            self.side_panel = self._embed["panel"]
            main_layout.setContentsMargins(0, 0, 0, 0)
            self.workspace.add_leading(self.navigation)
            body = QtWidgets.QHBoxLayout()
            body.setContentsMargins(0, 0, 0, 0)
            body.setSpacing(10)
            body.addWidget(self.side_panel)
            body.addWidget(self.workspace, 1)
            main_layout.addLayout(body, 1)
        else:
            self.side_panel = None
            main_layout.addWidget(self.navigation)
            main_layout.addWidget(self.workspace, 1)

        # ---- Side controls: two docks when standalone, 收纳栏 sections when hosted ----
        self.prompt = _help_anchor(QtWidgets.QLineEdit(self.sam.prompt), 'eb.sam.prompt')
        self.prompt.editingFinished.connect(lambda: setattr(self.sam, "prompt", self.prompt.text().strip()))
        self.clip_frames = _help_anchor(QtWidgets.QSpinBox(), 'eb.sam.frames'); self.clip_frames.setRange(5, 120); self.clip_frames.setValue(self.sam.clip_frames)
        self.clip_frames.valueChanged.connect(lambda v: setattr(self.sam, "clip_frames", int(v)))
        self.clip_fps = _help_anchor(QtWidgets.QSpinBox(), 'eb.sam.fps'); self.clip_fps.setRange(10, 60); self.clip_fps.setValue(self.sam.clip_fps)
        self.clip_fps.valueChanged.connect(lambda v: setattr(self.sam, "clip_fps", int(v)))

        self.status = _help_anchor(QtWidgets.QPlainTextEdit(), 'eb.runtime.status')
        self.status.setReadOnly(True)
        self.status.setMaximumHeight(200)

        b = _help_anchor(QtWidgets.QPushButton("重新开始 UP0 校准"), 'eb.pose.start')
        b.clicked.connect(lambda: self._cal_ui_call(self.pose_cal.start))
        h = _help_anchor(QtWidgets.QPushButton("检查 SAM3"), 'eb.sam.health')
        h.clicked.connect(self.check_health)

        sam_box = QtWidgets.QWidget()
        sf = QtWidgets.QVBoxLayout(sam_box)
        sf.setContentsMargins(0, 0, 0, 0)
        sf.setSpacing(8)
        sf.addWidget(QtWidgets.QLabel("SAM3 Prompt")); sf.addWidget(self.prompt)
        sf.addWidget(QtWidgets.QLabel("Clip Frames")); sf.addWidget(self.clip_frames)
        sf.addWidget(QtWidgets.QLabel("Clip FPS")); sf.addWidget(self.clip_fps)
        sf.addWidget(h)

        # Colormap control panel
        self.colormap_panel = ColormapControlPanel(self._on_colormap_change)

        # Choose between default C3 BLE direct link and legacy S3 USB.
        self.brush_panel = _help_anchor(QtWidgets.QGroupBox("毛笔连接 / 重连"), 'eb.serial')
        self.brush_panel.setStyleSheet("font-weight:600; font-size:12px;")
        bl = QtWidgets.QVBoxLayout(self.brush_panel)
        bl.setContentsMargins(8, 8, 8, 8)
        bl.setSpacing(6)

        mode_row = QtWidgets.QWidget()
        mode_layout = QtWidgets.QHBoxLayout(mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.addWidget(QtWidgets.QLabel("连接方式"))
        self.brush_mode_combo = _help_anchor(QtWidgets.QComboBox(), 'eb.serial')
        self.brush_mode_combo.addItem("C3 · 蓝牙直连", "ble")
        self.brush_mode_combo.addItem("C3 · Wi-Fi 热点（回退）", "wifi")
        self.brush_mode_combo.addItem("S3 · USB 串口（兼容）", "serial")
        self.brush_mode_combo.setCurrentIndex(('ble', 'wifi', 'serial').index(self.br.transport))
        self.brush_mode_combo.currentIndexChanged.connect(self._switch_brush_transport)
        mode_layout.addWidget(self.brush_mode_combo, 1)
        bl.addWidget(mode_row)

        self.brush_status_lbl = QtWidgets.QLabel("状态: 检测中...")
        self.brush_status_lbl.setStyleSheet("font-size:12px;")
        self.brush_status_lbl.setWordWrap(True)
        bl.addWidget(self.brush_status_lbl)

        self.brush_port_lbl = QtWidgets.QLabel("端口: 未连接")
        self.brush_port_lbl.setObjectName("studio_caption")
        self.brush_port_lbl.setWordWrap(True)
        bl.addWidget(self.brush_port_lbl)

        # Raw channels must remain visible even before the UP0 pose reference locks.
        self.brush_hall_lbl = QtWidgets.QLabel("Hall: 等待有效 DATA")
        self.brush_imu_lbl = QtWidgets.QLabel("IMU: 等待有效 DATA")
        for label in (self.brush_hall_lbl, self.brush_imu_lbl):
            label.setWordWrap(True)
            label.setObjectName("studio_caption")
            bl.addWidget(label)

        row = QtWidgets.QWidget()
        rh = QtWidgets.QHBoxLayout(row)
        rh.setContentsMargins(0, 0, 0, 0)
        self.btn_brush_reconnect = _help_anchor(QtWidgets.QPushButton("手动重连"), 'eb.reconnect')
        self.btn_brush_reconnect.clicked.connect(self._manual_brush_reconnect)
        self.btn_brush_reconnect.setMinimumHeight(28)
        self.chk_auto_reconnect = _help_anchor(QtWidgets.QCheckBox("自动重连"), 'eb.auto_reconnect')
        self.chk_auto_reconnect.setChecked(True)
        self.chk_auto_reconnect.toggled.connect(self._toggle_auto_reconnect)
        rh.addWidget(self.btn_brush_reconnect)
        rh.addWidget(self.chk_auto_reconnect)
        bl.addWidget(row)

        # Mapping editor: a compact, scrollable grid. The previous QFormLayout
        # placed three large spinboxes beside a long label and forced the dock
        # to steal half of the central viewport.
        mw = QtWidgets.QWidget()
        mf = QtWidgets.QVBoxLayout(mw)
        mf.setContentsMargins(8, 8, 8, 8)
        mf.setSpacing(8)
        self.map_spins = []
        for group, label in (("board", "纸面坐标 XYZ °"), ("brush", "毛笔/安装 XYZ °")):
            group_box = _help_anchor(QtWidgets.QGroupBox(label), 'eb.map.' + group)
            group_layout = QtWidgets.QGridLayout(group_box)
            group_layout.setContentsMargins(6, 8, 6, 6)
            group_layout.setHorizontalSpacing(4)
            arr = self.mapper_debug.board_deg if group == "board" else self.mapper_debug.brush_deg
            for i, axis in enumerate("XYZ"):
                axis_label = _help_anchor(QtWidgets.QLabel(axis), "eb.map." + group + "." + axis)
                axis_label.setAlignment(QtCore.Qt.AlignCenter)
                group_layout.addWidget(axis_label, 0, i)
                sp = _help_anchor(QtWidgets.QDoubleSpinBox(), 'eb.map.' + group + '.' + axis)
                sp.setRange(-180, 180)
                sp.setDecimals(2)
                sp.setSingleStep(0.5)
                sp.setMinimumWidth(0)
                sp.setValue(float(arr[i]))
                sp.valueChanged.connect(lambda v, g=group, i=i: self._mapper_spin(g, i, v))
                group_layout.addWidget(sp, 1, i)
                group_layout.setColumnStretch(i, 1)
                self.map_spins.append((group, i, sp))
            mf.addWidget(group_box)
        mf.addWidget(QtWidgets.QLabel("版本名称"))
        self.map_name = _help_anchor(QtWidgets.QLineEdit(), 'eb.map.name')
        self.map_name.setPlaceholderText("例如：校准_01")
        mf.addWidget(self.map_name)
        mf.addWidget(QtWidgets.QLabel("历史版本"))
        self.map_versions = _help_anchor(QtWidgets.QComboBox(), 'eb.map.versions')
        mf.addWidget(self.map_versions)
        self._refresh_versions()
        bs = _help_anchor(QtWidgets.QPushButton("保存映射版本"), 'eb.map.save')
        bs.clicked.connect(self._save_mapping)
        bl = _help_anchor(QtWidgets.QPushButton("加载 / 回退所选版本"), 'eb.map.load')
        bl.clicked.connect(self._load_mapping)
        brs = _help_anchor(QtWidgets.QPushButton("重置调试修正"), 'eb.map.reset')
        brs.clicked.connect(self._reset_mapping)
        for btn in (bs, bl, brs):
            mf.addWidget(btn)

        if self._embed:
            panel = self.side_panel
            mf.setContentsMargins(0, 0, 0, 0)
            self.colormap_panel.layout().setContentsMargins(0, 0, 0, 0)
            self.brush_panel.setTitle("")
            self.brush_panel.setFlat(True)
            self.brush_panel.setStyleSheet("")
            self.brush_panel.layout().setContentsMargins(0, 0, 0, 0)
            runtime_box = QtWidgets.QWidget()
            rf = QtWidgets.QVBoxLayout(runtime_box)
            rf.setContentsMargins(0, 0, 0, 0)
            rf.setSpacing(8)
            rf.addWidget(b)
            rf.addWidget(self.status)
            self.brush_section = panel.add_section("brush", "毛笔连接", "bluetooth", self.brush_panel, expanded=True)
            panel.add_section("sam3", "SAM3 分割", "mask", sam_box, expanded=False)
            panel.add_section("depth", "深度色彩", "layers", self.colormap_panel, expanded=False)
            panel.add_section("mapping", "映射快捷调试", "axes", mw, expanded=False)
            panel.add_section("runtime", "运行状态", "terminal", runtime_box, expanded=False)
            self._runtime_dock = _PanelDock(panel, ("brush", "sam3", "depth", "runtime"))
            self._mapper_dock = _PanelDock(panel, ("mapping",))
            panel.collapsedChanged.connect(self._sync_sidebars_button)
        else:
            self.brush_section = None
            # Right dock: Runtime + Colormap
            d = _help_anchor(QtWidgets.QDockWidget("Runtime / 色彩控制", self), 'eb.runtime')
            d.setObjectName("dock_runtime_colormap")
            d.setMinimumWidth(245)
            self._runtime_dock = d
            w = QtWidgets.QWidget()
            f = QtWidgets.QVBoxLayout(w)
            f.setSpacing(8)
            f.addWidget(sam_box); f.addWidget(b); f.addWidget(self.status)
            f.addWidget(QtWidgets.QLabel("—— 深度图色彩映射 ——"))
            f.addWidget(self.colormap_panel)
            f.addWidget(self.brush_panel)
            f.addStretch(1)
            runtime_scroll = QtWidgets.QScrollArea()
            runtime_scroll.setWidgetResizable(True)
            runtime_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            runtime_scroll.setWidget(w)
            d.setWidget(runtime_scroll)
            self.addDockWidget(QtCore.Qt.RightDockWidgetArea, d)

            # Left dock: the mapping editor.
            md = _help_anchor(QtWidgets.QDockWidget("映射快捷调试", self), 'eb.mapping')
            md.setObjectName("dock_mapper_debug")
            md.setMinimumWidth(245)
            self._mapper_dock = md
            mf.addStretch(1)
            mapper_scroll = QtWidgets.QScrollArea()
            mapper_scroll.setWidgetResizable(True)
            mapper_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            mapper_scroll.setWidget(mw)
            md.setWidget(mapper_scroll)
            self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, md)
            d.visibilityChanged.connect(self._sync_sidebars_button)
            md.visibilityChanged.connect(self._sync_sidebars_button)

        # Calibration panels connections
        self.calui.startRequested.connect(lambda: self._cal_ui_call(self.pose_cal.start))
        self.calui.advanceRequested.connect(lambda: self._cal_ui_call(self.pose_cal.advance))
        self.calui.retryRequested.connect(lambda: self._cal_ui_call(self.pose_cal.retry))
        self.calui.cancelRequested.connect(lambda: self._cal_ui_call(self.pose_cal.cancel))
        self.calui.confirmUp0Requested.connect(lambda: self._cal_ui_call(self.pose_cal.confirm_up0))
        self.calui.commitRequested.connect(self._cal_commit)
        self.calui.loadRequested.connect(self._cal_load)
        self._refresh_cal_profiles()

        self.hallcalui.startRequested.connect(lambda: self._hall_ui_call(self.hall_cal.start, self.state.get("brush"), self.state.get("pose")))
        self.hallcalui.captureRequested.connect(lambda: self._hall_ui_call(self.hall_cal.arm))
        self.hallcalui.undoRequested.connect(lambda: self._hall_ui_call(self.hall_cal.undo))
        self.hallcalui.solveRequested.connect(lambda: self._hall_ui_call(self.hall_cal.solve))
        self.hallcalui.cancelRequested.connect(lambda: self._hall_ui_call(self.hall_cal.cancel))
        self.hallcalui.commitRequested.connect(lambda name: self._hall_ui_call(self.hall_cal.commit, name or None))
        self.hallcalui.loadRequested.connect(lambda name: self._hall_ui_call(self.hall_cal.load, name))
        self._refresh_hall_profiles()

        # Restore the last chosen layout and dock positions after the docks
        # have been registered with stable object names.
        if not self._embed:
            saved_geometry = self._settings.value("ui/geometry")
            saved_docks = self._settings.value("ui/docks")
            if saved_geometry is not None:
                self.restoreGeometry(saved_geometry)
            if saved_docks is not None:
                self.restoreState(saved_docks)
        saved_mode = self._settings.value("ui/layout_mode", "auto")
        if saved_mode not in ("auto", "two", "one", "tabs"):
            saved_mode = "auto"
        self.workspace.set_layout_mode(saved_mode)
        selected = self._settings.value("ui/section", "overview")
        self.navigation.select(selected if selected in VIEW_PRESETS else "overview")
        self._scroll_veil = journey_motion.ScrollVeil(self.workspace)
        self._sync_sidebars_button()
        self.statusBar().showMessage("E-Brush 负责设备采集和数据交接；训练由 RC Studio 独立执行")

        # Timer
        from learning_support.integration import install as install_learning
        self.learning = install_learning(self)

        self.t = QtCore.QTimer()
        self.t.timeout.connect(self.tick)
        self.t.start(16)

    # ---- E-Brush-only navigation, theme, motion and RC handoff ----
    def _select_section(self, name):
        """Select existing QWidget instances; never start a second device reader."""
        labels = set(VIEW_PRESETS[name])
        indices = [i for i, (label, _widget) in enumerate(self._views) if label in labels]
        self.workspace.select_views(indices)
        self._settings.setValue("ui/section", name)
        veil = getattr(self, "_scroll_veil", None)
        if veil is not None:          # absent while the window is still being built
            veil.play()
            self.header.nudge()

    # ---- hosting hooks (workbench_module.py); inert when standalone ----
    def statusBar(self):
        if self._embed:
            return _StatusRelay(self._embed.get("status") or (lambda *_args: None))
        return super().statusBar()

    def menuBar(self):
        if self._embed:
            # A hosted window keeps its help menu hidden, which also keeps its F1 /
            # Ctrl+Shift+H inactive; the workbench routes help to the page in front.
            bar = getattr(self, "_hidden_menu_bar", None)
            if bar is None:
                bar = self._hidden_menu_bar = QtWidgets.QMenuBar(self)
                bar.hide()
            return bar
        return super().menuBar()

    def _update_theme_button(self):
        other = "dark" if self._theme_mode == "light" else "light"
        self.theme_button.setText(("☾ " if other == "dark" else "☀ ") + MODE_NAMES[other].split(" · ")[0] + "色")
        self.theme_button.setToolTip(f"当前：{MODE_NAMES[self._theme_mode]}。点击切换到 {MODE_NAMES[other]}")

    def _update_motion_button(self):
        on = self._motion.enabled
        self.motion_button.setText("动效 开" if on else "动效 关")
        self.motion_button.setToolTip(
            "已由环境变量 EBRUSH_REDUCE_MOTION 关闭动效" if self._motion.env_locked else
            "开关界面动效（开场、山羊与黄貂的旅程、展卷转场、点击纸屑）。关闭后标题栏显示当前章节的静止画面。采集与录制不受影响")

    def _toggle_motion(self, value):
        self._motion.set_enabled(value)
        self._settings.setValue("ui/motion", "true" if self._motion.enabled else "false")
        self._update_motion_button()

    def paintEvent(self, event):
        if self._embed:
            # Paint the window ground as if seen through the workbench window, so
            # the stipple runs on without a seam at this page's edge.
            top = self.window()
            p = QtGui.QPainter(self)
            p.translate(-QtCore.QPointF(self.mapTo(top, QtCore.QPoint(0, 0))))
            self._backdrop.paint(top, p)
            p.end()
            return
        self._backdrop.paint(self)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._splash_played:
            self._splash_played = True
            if self._motion.enabled:
                self._splash = journey_motion.JourneySplash(self)
                self._splash.start()

    def _style_plots(self):
        c = PALETTES[self._theme_mode]
        pg.setConfigOption("background", c["surface_low"])
        pg.setConfigOption("foreground", c["text"])

    def _toggle_theme(self):
        self.apply_mode("dark" if self._theme_mode == "light" else "light")

    def apply_mode(self, mode):
        """Switch day / night; hosted, the workbench has already set the style sheet."""
        if mode not in PALETTES:
            return
        self._theme_mode = mode
        if not self._embed:
            apply_theme(QtWidgets.QApplication.instance(), self._theme_mode)
            self._settings.setValue("ui/crane_theme", self._theme_mode)
        self._motion.set_mode(self._theme_mode)
        self.update()
        self._style_plots()
        if hasattr(self, "theme_button"):
            self._update_theme_button()
        c = PALETTES[self._theme_mode]
        for plot in self.findChildren(pg.GraphicsLayoutWidget):
            plot.setBackground(c["surface_low"])
        for plot in self.findChildren(pg.PlotWidget):
            plot.setBackground(c["surface_low"])
        for axis in (self.val.plot.getAxis("left"), self.val.plot.getAxis("bottom")):
            axis.setPen(c["text"])
            axis.setTextPen(c["text"])
        if hasattr(self, "learning"):
            self.learning.set_theme(self._theme_mode)

    def _probe_rcstudio(self):
        """Optional explicit GET request to localhost; never sends a command."""
        import threading
        self.handoff_panel.btn_probe.setEnabled(False)
        def run():
            try:
                result = probe_rcstudio(port=8766)
            except Exception as exc:
                result = {"reachable": False, "verified": False, "message": str(exc)}
            self.rcProbeReady.emit(result)
        threading.Thread(target=run, name="RCStudioReadOnlyProbe", daemon=True).start()

    def _on_rc_probe_ready(self, result):
        self.handoff_panel.btn_probe.setEnabled(True)
        self.handoff_panel.show_probe(result)

    def _export_handoff(self):
        """Save sidecar manifest only; RC Studio imports the data separately."""
        from datetime import datetime
        source, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "选择 E-Brush 原始日志或 CSV", str(ROOT / "logs"),
            "Brush data (*.brlog *.csv)")
        if not source:
            return
        export_dir = ROOT / "runtime" / "handoffs"
        suggested = f"{Path(source).stem}_{datetime.now():%Y%m%d_%H%M%S}.handoff.json"
        destination, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "保存 RC Studio 移交清单（不复制数据）",
            str(export_dir / suggested), "JSON (*.json)")
        if not destination:
            return
        try:
            save_manifest(source, destination, self._last_quality)
            self._learning_last_handoff = destination  # Success, not the export button click.
            self.handoff_panel.show_export(destination, source)
            self.agent.event("data_handoff_manifest", source=source, destination=destination)
            self.agent.publish("handoff", {"manifest": destination, "source": source,
                                           "training_triggered": False})
            self.statusBar().showMessage("移交清单已生成 · RC Studio 未收到写操作", 8000)
            if self._embed and self._embed.get("publish"):
                # The workbench may offer "导入到训练"; RC Studio then imports and verifies it itself.
                self._embed["publish"]("handoff.created", {"manifest": destination, "source": source})
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, "生成移交清单失败", str(exc))

    def _abort_agent_recording(self):
        """GUI-local fallback stop, even when RC Studio or its Agent has stopped."""
        state = self.agent.session.status()
        if not state.get("active"):
            return
        response = QtWidgets.QMessageBox.question(
            self, "终止原始日志录制",
            "将关闭正在写入的采集日志并保留文件供诊断。请确认终止当前录制。")
        if response != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.agent.session.stop(workflow_id=state["workflow_id"], abort=True)
            self.agent.event("capture_aborted_by_operator", workflow_id=state["workflow_id"],
                             state=result["state"])
            self.statusBar().showMessage("已终止 Agent 录制，原始文件已保留", 7000)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(self, "终止录制未完成", str(exc))

    # ---- Responsive workspace & side docks ----
    def _toggle_sidebars(self):
        if self.side_panel is not None:
            self.side_panel.toggle()
            self._sync_sidebars_button()
            return
        show = not (self._runtime_dock.isVisible() or self._mapper_dock.isVisible())
        self._runtime_dock.setVisible(show)
        self._mapper_dock.setVisible(show)
        self._sync_sidebars_button()

    def _sync_sidebars_button(self, *_args):
        if hasattr(self, "workspace"):
            if self.side_panel is not None:
                self.workspace.set_sidebar_visible(not self.side_panel.is_collapsed())
                return
            self.workspace.set_sidebar_visible(
                self._runtime_dock.isVisible() or self._mapper_dock.isVisible())

    def _reset_ui_layout(self):
        # Recover from a geometry/dock state saved on another monitor or DPI.
        if self.side_panel is not None:
            self.workspace.set_layout_mode("auto")
            self.side_panel.reset()
            self._sync_sidebars_button()
            return
        self._settings.remove("ui/geometry")
        self._settings.remove("ui/docks")
        self.workspace.set_layout_mode("auto")
        for dock, area in ((self._mapper_dock, QtCore.Qt.LeftDockWidgetArea),
                           (self._runtime_dock, QtCore.Qt.RightDockWidgetArea)):
            dock.setFloating(False)
            self.addDockWidget(area, dock)
            dock.show()
        screen = self.screen() or QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            self.resize(min(1580, max(720, int(available.width() * 0.94))),
                        min(960, max(550, int(available.height() * 0.90))))
            self.move(available.center() - self.rect().center())
        self._sync_sidebars_button()

    # ---- Colormap callback ----
    def _on_colormap_change(self):
        self.colormap_params = self.colormap_panel.get_params()
        # Visual patch will pick up new params via HotPatch

    # ---- Journey header (decoration only; reads published state) ----
    def _update_journey(self, link, force=False):
        """Pick the story chapter from the link, quality and recording state."""
        now = self.header.now()
        if not force and now - self._last_journey_update < 0.2:
            return
        self._last_journey_update = now
        session = None
        agent = getattr(self, "agent", None)
        if agent is not None and getattr(agent, "session", None) is not None:
            try:
                session = agent.session.status()
            except Exception:            # the story must never disturb acquisition
                session = None
        view = self.journey.update(link=link, quality=self._last_quality, session=session, now=now)
        self.header.set_view(view)
        self.link_lamp.set_state(view.lamp_level, view.lamp_text)
        self.link_lamp.setToolTip(view.tooltip)

    # ---- Brush serial reconnection callbacks ----
    def _update_brush_status(self):
        if not getattr(self, 'br', None):
            return
        s = self.br.status()
        connected = s.get('connected', False)
        flowing = s.get('streaming_data', False)
        if flowing:
            self.brush_status_lbl.setText(
                f"状态: 已收到合法 DATA ✓ ({s.get('valid_data_frames', 0)} 帧)")
            color = PALETTES[self._theme_mode]['success']
        elif connected:
            self.brush_status_lbl.setText('状态: 设备已连接，但尚无有效 DATA ⚠')
            color = PALETTES[self._theme_mode]['warning']
        else:
            self.brush_status_lbl.setText('状态: 未连接 ✗')
            color = PALETTES[self._theme_mode]['error']
        self.brush_status_lbl.setStyleSheet(f'font-size:12px; color:{color};')
        self._update_journey(s)
        mode_desc = {'ble': 'C3 BLE', 'wifi': 'C3 Wi-Fi', 'serial': 'S3 USB'}.get(
            s.get('transport'), '未知模式')
        sync_desc = ('已同步' if s.get('clock_synced') else
                     '未同步（相机对齐不可用）' if s.get('time_sync_available') else
                     '暂不支持 BLE 对时' if s.get('transport') == 'ble' else '待验证')
        self.brush_port_lbl.setText(
            f"设备: {mode_desc} · {s.get('port') or '未检测到'} | 时钟: {sync_desc}")
        self.brush_port_lbl.setToolTip(
            f"错误: {s.get('error') or 'none'}\n统计: {s.get('parser_stats', {})}")
        self.chk_auto_reconnect.blockSignals(True)
        self.chk_auto_reconnect.setChecked(bool(s.get('auto_reconnect')))
        self.chk_auto_reconnect.blockSignals(False)

        b = self.br.latest() if flowing else None
        if b:
            hall = (b.get('bx_mT'), b.get('by_mT'), b.get('bz_mT'))
            if all(v is not None and math.isfinite(float(v)) for v in hall):
                hv = ', '.join(f'{float(x):+.4f}' for x in hall) + ' mT'
            else:
                hv = ', '.join(str(b.get(k, '?')) for k in (
                    'hall_x_raw', 'hall_y_raw', 'hall_z_raw')) + ' counts (等待 HELLO/variant)'
            q = ', '.join(f'{float(b.get(k, 0)):+.3f}' for k in (
                'q_w','q_x','q_y','q_z'))
            valid = 'imu_valid' in b.get('device_status_names', [])
            flags = '/'.join(b.get('device_status_names', []))
            self.brush_hall_lbl.setText(f"Hall [{hv}] | frame {b.get('frame_id')}")
            self.brush_imu_lbl.setText(
                f"IMU ({'VALID' if valid else 'INVALID'}) q=[{q}]\n"
                f"gyro_raw=[{b.get('gyro_x_raw')}, {b.get('gyro_y_raw')}, {b.get('gyro_z_raw')}]\n"
                f"accel_raw=[{b.get('accel_x_raw')}, {b.get('accel_y_raw')}, {b.get('accel_z_raw')}]\n"
                f"bits={flags}")
        else:
            msg = s.get('error') or ('没有新数据，检查 BLE/UDP/串口、传感器及固件')
            self.brush_hall_lbl.setText('Hall: ' + msg)
            self.brush_imu_lbl.setText('IMU: 等待有效采样数据')

    def _switch_brush_transport(self, _index):
        mode = self.brush_mode_combo.currentData()
        if mode == self.br.transport:
            return
        try:
            self.br.switch_transport(mode)
        except Exception as exc:
            self.brush_mode_combo.blockSignals(True)
            self.brush_mode_combo.setCurrentIndex(('ble', 'wifi', 'serial').index(self.br.transport))
            self.brush_mode_combo.blockSignals(False)
            self.brush_status_lbl.setText(f"切换连接方式失败: {exc}")
        self._update_brush_status()

    def _manual_brush_reconnect(self):
        if hasattr(self, 'br') and self.br:
            self.br.close()
            self.br.auto_reconnect = self.chk_auto_reconnect.isChecked()
            self.br.start()
            self._update_brush_status()

    def _toggle_auto_reconnect(self, checked):
        if hasattr(self, 'br') and self.br:
            self.br.auto_reconnect = checked
            if checked:
                self.br._start_reconnect_thread()
            else:
                self.br._stop_reconnect.set()

    # ---- Agent commands ----
    def _register_agent_commands(self):
        self.agent.register_command("reset_reference", lambda x: (self.pose.disarm_reference() or {"ok": True, "state": "WAITING_FOR_UP0_CONFIRMATION"}), "撤销参考；须重新确认 UP0")
        self.agent.register_command("calibration.confirm_up0", lambda a: self.pose_cal.confirm_up0(), "人工确认 IMU 引脚排法向朝你右侧并开始采样")
        self.agent.register_command("sam3_health", lambda x: self.sam.health(), "SAM3 /health")
        self.agent.register_command("camera.reconnect", lambda a: self.hp.reconnect_now(), "立即重连相机")
        self.agent.register_parameter("sam3.prompt", lambda: self.sam.prompt, lambda v: (setattr(self.sam, "prompt", str(v)) or self.sam.prompt), "SAM3 text prompt", "string")
        self.agent.register_parameter("sam3.clip_frames", lambda: self.sam.clip_frames, lambda v: (setattr(self.sam, "clip_frames", int(v)) or self.sam.clip_frames), "SAM3 clip frames", "int")
        self.agent.register_parameter("sam3.clip_fps", lambda: self.sam.clip_fps, lambda v: (setattr(self.sam, "clip_fps", int(v)) or self.sam.clip_fps), "SAM3 clip FPS", "int")
        self.agent.register_parameter("vision.ransac_threshold_mm", lambda: self.vest.ransac_mm, lambda v: (setattr(self.vest, "ransac_mm", float(v)) or self.vest.ransac_mm), "RANSAC threshold", "float")
        self.agent.register_parameter("vision.erode_px", lambda: self.vest.erode_px, lambda v: (setattr(self.vest, "erode_px", int(v)) or self.vest.erode_px), "Mask erosion", "int")
        for i, n in enumerate(("x", "y", "z")):
            self.agent.register_parameter("mapper.board_" + n + "_deg", lambda i=i: float(self.mapper_debug.board_deg[i]), lambda v, i=i: self.mapper_debug.set_board(i, v), "Board-frame debug rotation", "float")
            self.agent.register_parameter("mapper.brush_" + n + "_deg", lambda i=i: float(self.mapper_debug.brush_deg[i]), lambda v, i=i: self.mapper_debug.set_brush(i, v), "Brush/mount debug rotation", "float")
        self.agent.register_command("mapper.reset", lambda a: self.mapper_debug.reset(), "Reset mapper debug override")
        self.agent.register_command("mapper.save", lambda a: self.mapper_debug.save(a.get("name")), "Save mapper version")
        self.agent.register_command("mapper.load", lambda a: self.mapper_debug.load(a["name"]), "Rollback/load mapper version")
        self.agent.register_command("mapper.list", lambda a: self.mapper_debug.list_versions(), "List mapper versions")
        self.agent.register_command("calibration.start", lambda a: self.pose_cal.start(), "Start pose mapping calibration")
        self.agent.register_command("calibration.next", lambda a: self.pose_cal.advance(), "Advance only if current calibration stage passed")
        self.agent.register_command("calibration.retry", lambda a: self.pose_cal.retry(), "Retry current calibration stage")
        self.agent.register_command("calibration.cancel", lambda a: self.pose_cal.cancel(), "Cancel calibration")
        self.agent.register_command("calibration.commit", lambda a: self.pose_cal.commit(a.get("name")), "Commit mapping profile")
        self.agent.register_command("calibration.list", lambda a: self.pose_cal.list_profiles(), "List mapping profiles")
        self.agent.register_command("calibration.load", lambda a: self.pose_cal.load_profile(a["name"]), "Load/rollback mapping profile")
        self.agent.register_command("hall_extrinsic.start", lambda a: self.hall_cal.start(self.state.get("brush"), self.state.get("pose")), "开始 Hall 外参标定")
        self.agent.register_command("hall_extrinsic.capture", lambda a: self.hall_cal.arm(), "采集一个静止姿态")
        self.agent.register_command("hall_extrinsic.undo", lambda a: self.hall_cal.undo(), "撤销最近一组姿态")
        self.agent.register_command("hall_extrinsic.solve", lambda a: self.hall_cal.solve(), "多姿态求解候选外参")
        self.agent.register_command("hall_extrinsic.cancel", lambda a: self.hall_cal.cancel(), "取消 Hall 外参标定")
        self.agent.register_command("hall_extrinsic.commit", lambda a: self.hall_cal.commit(a.get("name")), "验证通过后保存")
        self.agent.register_command("hall_extrinsic.list", lambda a: self.hall_cal.list_profiles(), "列出外参版本")
        self.agent.register_command("hall_extrinsic.load", lambda a: self.hall_cal.load(a["name"]), "加载/回退 Hall 外参")

    # ---- Tick loop ----
    def tick(self):
        # Update brush serial status in UI
        self._update_brush_status()

        # A dead camera must not leave the last frame on screen as if live.
        self.state["camera"] = self.hp.poll()

        b = self.br.latest()
        live = bool(b and self.br.status().get('streaming_data'))
        if live:
            self.state["brush"] = b
            # GUI may tick at 60 Hz while sensor data is 200 Hz. A repeated
            # frame is not a new Hall/IMU sample, even if rendered again.
            token = (b.get('frame_id'), b.get('sample_time_us'), b.get('host_rx_ns'))
            if token != self._last_display_token:
                self._last_display_token = token
                raw_pose = self.pose.map_frame(b)
                mapped_pose = None
                if raw_pose is not None and raw_pose.get('frame_fresh', True):
                    mapped_pose = self.mapper_debug.apply(raw_pose)
                    self.pose_cal.update(b, mapped_pose)
                    if not self.pose.reference_locked and mapped_pose.get('reference_locked'):
                        mapped_pose = dict(raw_pose)
                        mapped_pose.update({"reference_locked": False,
                                            "reference_state": self.pose.reference_state})
                        for k in list(mapped_pose):
                            if k.startswith(("brush_axis_", "brush_x_axis_", "brush_y_axis_", "brush_q_",
                                             "tilt_x_", "tilt_y_", "omega_")) or k in (
                                    "shaft_azimuth_deg", "heading_rel_deg", "roll_about_brush_rel_deg"):
                                mapped_pose.pop(k, None)
                self.state['pose'] = mapped_pose
                # Hall sensor-frame readings are independent of IMU validity,
                # quaternion quality, and UP0 reference state.
                hall_pose = mapped_pose if mapped_pose and mapped_pose.get('imu_data_valid') else None
                self.state['hall'] = self.hall.process(b, hall_pose)
                if mapped_pose is not None:
                    self.hall_cal.update(b, mapped_pose)
                if self.state['hall'] is not None:
                    self.state['hall']['runtime_mapping'] = self.hall_cal.runtime_mapping_status()
        else:
            self.state['brush'] = None
            self.state['hall'] = None
            self.state['pose'] = None
            self._last_display_token = None

        self._learning_pose_state = self.pose_cal.state()

        self.calui.update_state(self._learning_pose_state)
        self.hallui.update_data(self.state.get("hall"))
        self._learning_hall_state = self.hall_cal.state()
        self.hallcalui.update_state(self._learning_hall_state)

        # Camera → SAM3
        c = self.state["camera"]
        if c is not None:
            rgb = c.get("rgb")
            fid = int(c.get("packet_id", -1))
            hns = int(c.get("host_ns", time.perf_counter_ns()))
            if rgb is not None and fid != self.last_submitted:
                self.sam.submit(rgb, fid, hns, camera_context=c)
                self.last_submitted = fid

        sr = self.sam.latest()
        if sr is not None and sr.frame_id != self.last_sam_result:
            self.last_sam_result = sr.frame_id
            if sr.mask is not None:
                vp = self.vest.estimate(sr.mask, sr.camera_context)
                d = {"sam_frame_id": sr.frame_id, "sam_score": sr.score, "sam_latency_ms": sr.latency_ms, "sam_error": sr.error}
                if vp:
                    d.update({k: v for k, v in vp.items() if k != "mask"})
                pose = self.state.get("pose")
                if vp and vp.get("ok") and pose and pose.get("reference_locked"):
                    ia = np.array([pose.get("brush_axis_x"), pose.get("brush_axis_y"), pose.get("brush_axis_z")], float)
                    cmp = compare_axes(ia, vp["axis_camera"], self.Rbc)
                    if cmp:
                        d.update(cmp)
                    d["imu_axis_board"] = ia
                    d["imu_pose_quality"] = pose.get("pose_quality")
                self.last_validation = d
                self.val.update_result(d)
                txt = "axis cam " + np.array2string(vp["axis_camera"], precision=3) if vp and vp.get("ok") else "vision fit failed"
                self.maskview.set(overlay(sr.camera_context.get("rgb"), sr.mask, txt))
            else:
                self.last_validation = {"sam_frame_id": sr.frame_id, "sam_error": sr.error, "sam_latency_ms": sr.latency_ms}
                self.val.update_result(self.last_validation)

        # Visual patch with colormap
        o = self.patch.run(self.state, {
            "near": self.colormap_params["near_mm"],
            "far": self.colormap_params["far_mm"],
            "colormap": self.colormap_params,
        })
        self.rgb.set(o.get("rgb"))

        # Apply colormap to depth view using RAW depth_mm from camera
        c = self.state.get("camera")
        if c is not None and c.get("depth_mm") is not None:
            d = c["depth_mm"]
            params = self.colormap_params
            dep_colored = apply_colormap(d, **params)
            if dep_colored is not None:
                self.dep.set(dep_colored)

        # SAM3 mask overlay
        sr = self.sam.latest()
        if sr is not None and sr.mask is not None:
            rgb_ctx = sr.camera_context.get("rgb") if sr.camera_context else None
            if rgb_ctx is not None:
                self.maskview.set(overlay(rgb_ctx, sr.mask, "SAM3 mask"))

        # Agent publish
        transport = self.br.status()
        sample = self.state.get('brush') or {}
        now_ui = time.monotonic()
        self._last_quality = self.quality_monitor.update(transport, sample, now=now_ui)
        if now_ui - self._last_dashboard_update >= .45:
            self.quality_panel.update_snapshot(self._last_quality)
            self.audit_panel.update_events(self.agent.events)
            self.workflow_panel.update_workflow(self.agent.workflow_events, self.agent.session.status())
            self.statusBar().showMessage(self._last_quality.get("summary", "等待观测"))
            self._last_dashboard_update = now_ui
        rs = {
            "camera": self.hp.status(),
            "brush_port": self.br.port,
            "brush_error": transport.get('error'),
            "brush_data_valid": transport.get('streaming_data'),
            "brush_data_frames": transport.get('valid_data_frames'),
            "brush_parser_stats": transport.get('parser_stats'),
            "brush_frame_id": sample.get('frame_id'),
            "brush_status_flags": sample.get('device_status_names'),
            "brush_quaternion_wxyz": [sample.get(k) for k in ('q_w','q_x','q_y','q_z')] if sample else None,
            "reference": self.pose.reference_state,
            "sam_last_frame": self.last_sam_result,
            "sam_prompt": self.sam.prompt,
            "camera_to_board_enabled": self.Rbc is not None
        }
        self.status.setPlainText(json.dumps(rs, ensure_ascii=False, indent=2))
        self.agent.publish("camera", rs["camera"])
        self.agent.publish("acquisition_quality", self._last_quality)
        self.agent.publish("acquisition_session", self.agent.session.status())
        self.agent.publish("brush", {"port": self.br.port, "error": transport.get('error'),
                                      "streaming_data": transport.get('streaming_data'),
                                      "valid_data_frames": transport.get('valid_data_frames'),
                                      "frame_id": sample.get('frame_id'),
                                      "device_status_names": sample.get('device_status_names')})
        self.agent.publish("pose", self.state.get("pose") or {"reference_state": self.pose.reference_state, "reference_locked": False})
        srn = self.sam.latest()
        self.agent.publish("sam3", {"last_frame": self.last_sam_result, "prompt": self.sam.prompt, "last_error": getattr(srn, "error", "") if srn else "waiting", "latency_ms": getattr(srn, "latency_ms", None) if srn else None, "score": getattr(srn, "score", None) if srn else None})
        self.agent.publish("vision", self.last_validation or {"ok": False, "reason": "waiting"})
        self.agent.publish("validation", self.last_validation or {})
        self.agent.publish("mapper", self.mapper_debug.state())
        self.agent.publish("calibration", self.pose_cal.state())
        self.agent.publish("hall", self.state.get("hall") or {"present": False})
        self.agent.publish("hall_extrinsic", self.hall_cal.state())
        vp_scene = self.last_validation or {}
        if "origin" in vp_scene and "origin_camera_mm" not in vp_scene:
            vp_scene = dict(vp_scene, origin_camera_mm=vp_scene["origin"])
        self.scene3d.update_scene(self.state.get("camera"), self.state.get("pose"), vp_scene, self.state.get("hall"))
        self.agent.publish("scene3d", {"imu_pose_available": bool(self.state.get("pose") and self.state["pose"].get("reference_locked")), "vision_pose_available": bool(vp_scene.get("ok")), "camera_to_board_enabled": self.Rbc is not None, "hall_present": bool(self.state.get("hall") and self.state["hall"].get("present")), "note": "vision geometry remains camera-frame until camera_to_board is enabled"})
        now = time.monotonic()
        if now - self._last_agent_flush >= 1:
            self.agent.flush_state()
            self._last_agent_flush = now

    # ---- Calibration UI callbacks ----
    def _cal_ui_call(self, callback):
        try:
            result = callback()
            # Disarming immediately removes any previously rendered pose;
            # the next new IMU sample will refresh the full diagnostics.
            if not self.pose.reference_locked:
                self.state["pose"] = {
                    "reference_locked": False,
                    "reference_state": self.pose.reference_state,
                    "heading_absolute": False,
                }
            self._learning_pose_state = self.pose_cal.state()
            self.calui.update_state(self._learning_pose_state)
            return result
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "UP0 姿态校准", str(e))
            return None

    def _refresh_hall_profiles(self):
        self.hallcalui.set_profiles(self.hall_cal.list_profiles())

    def _hall_ui_call(self, callback, *args):
        try:
            result = callback(*args)
            self._learning_hall_state = self.hall_cal.state()
            self.hallcalui.update_state(self._learning_hall_state)
            self._refresh_hall_profiles()
            if isinstance(result, dict) and result.get("status") == "UNVERIFIED_BASELINE":
                QtWidgets.QMessageBox.warning(self, "恢复原始映射",
                    "已恢复初始 Hall 安装方向，仅供安全回退；正式使用请加载通过独立验证的外参。")
            return result
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "霍尔外参标定", str(e))
            return None

    def _refresh_cal_profiles(self):
        self.calui.set_profiles(self.pose_cal.list_profiles())

    def _cal_commit(self, name):
        try:
            self.pose_cal.commit(name or None)
            self._refresh_cal_profiles()
            self._refresh_versions()
        except Exception as e:
            self.status.setPlainText("校准保存错误: " + repr(e))

    def _cal_load(self, name):
        if not name:
            return
        try:
            self.pose_cal.load_profile(name)
            self._sync_mapper_spins()
            self._refresh_versions()
            self._refresh_cal_profiles()
        except Exception as e:
            self.status.setPlainText("校准回退错误: " + repr(e))

    def _mapper_spin(self, group, i, v):
        (self.mapper_debug.set_board if group == "board" else self.mapper_debug.set_brush)(i, v)

    def _refresh_versions(self):
        cur = self.mapper_debug.active_version
        self.map_versions.clear()
        for d in self.mapper_debug.list_versions():
            self.map_versions.addItem(d["name"])
        if cur:
            j = self.map_versions.findText(cur)
            if j >= 0:
                self.map_versions.setCurrentIndex(j)

    def _sync_mapper_spins(self):
        for g, i, sp in self.map_spins:
            a = self.mapper_debug.board_deg if g == "board" else self.mapper_debug.brush_deg
            sp.blockSignals(True)
            sp.setValue(float(a[i]))
            sp.blockSignals(False)

    def _save_mapping(self):
        self.mapper_debug.save(self.map_name.text().strip() or None)
        self._refresh_versions()

    def _load_mapping(self):
        n = self.map_versions.currentText()
        if n:
            self.mapper_debug.load(n)
            self._sync_mapper_spins()

    def _reset_mapping(self):
        self.mapper_debug.reset()
        self._sync_mapper_spins()

    def check_health(self):
        try:
            self.status.setPlainText(json.dumps(self.sam.health(), ensure_ascii=False, indent=2))
        except Exception as e:
            self.status.setPlainText("SAM3 health ERROR: " + repr(e))

    def shutdown(self):
        """Close the recording, devices and services; safe to call twice."""
        if getattr(self, "_shut_down", False):
            return
        self._shut_down = True
        self.t.stop()
        current = self.agent.session.status()
        if current.get("active"):
            try:
                self.agent.session.stop(workflow_id=current["workflow_id"], abort=True)
                self.agent.event("capture_aborted_on_exit", workflow_id=current["workflow_id"])
            except Exception:
                pass
        if hasattr(self, "learning"):
            self.learning.shutdown()
        if not self._embed:
            self._settings.setValue("ui/geometry", self.saveGeometry())
            self._settings.setValue("ui/docks", self.saveState())
            self._settings.setValue("ui/crane_theme", self._theme_mode)
        self._settings.setValue("ui/layout_mode", self.workspace.mode)
        self.agent.close()
        self.sam.close()
        self.hp.close()
        self.br.close()

    def closeEvent(self, e):
        self.shutdown()
        super().closeEvent(e)


def build_parser():
    """E-Brush start-up options; the workbench passes its unknown flags through these."""
    p = argparse.ArgumentParser(description="E-Brush Studio")
    p.add_argument("--camera-backend", choices=["direct", "shm", "none"], default="shm")
    p.add_argument("--camera-reconnect", action=argparse.BooleanOptionalAction, default=True,
                   help="Keep retrying the HP60C camera in the background after a failure")
    p.add_argument("--camera-supervisor", action=argparse.BooleanOptionalAction, default=True,
                   help="Start the HP60C v13 supervisor when its shared memory is missing")
    p.add_argument("--brush-transport", choices=["ble", "wifi", "serial"], default="ble",
                   help="Direct C3 BLE (default) or original S3 USB bridge")
    p.add_argument("--ble-name", default="EBrush-C3")
    p.add_argument("--ble-address", help="Optional BLE device address / WinRT device identifier")
    p.add_argument("--port", help="Legacy S3 serial port, e.g. COM7")
    p.add_argument("--baud", type=int, default=921600)
    p.add_argument("--heading-mode", choices=["startup_reference", "startup_reference_horizontal", "relative", "calibration_session"], default="startup_reference")
    p.add_argument("--auto-restore-reference", action=argparse.BooleanOptionalAction, default=True,
                   help="Adopt the last committed R0 on startup once the live upright pose agrees")
    p.add_argument("--auto-restore-tolerance-deg", type=float, default=30.0,
                   help="Max yaw difference between saved R0 and live UP0 before refusing the restore")
    p.add_argument("--no-brush", action="store_true")
    p.add_argument("--sam3-url")
    p.add_argument("--sam3-prompt")
    p.add_argument("--agent-host", default="127.0.0.1")
    p.add_argument("--agent-port", type=int, default=8765)
    return p


def main():
    a = build_parser().parse_args()
    q = QtWidgets.QApplication(sys.argv)
    q.setStyle("Fusion")
    w = Win(a)
    w.show()
    return q.exec()

if __name__ == "__main__":
    raise SystemExit(main())
