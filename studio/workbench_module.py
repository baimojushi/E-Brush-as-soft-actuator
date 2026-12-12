"""E-Brush Studio as a workbench module (contract v1, see workbench/contract.py).

This is the only file the workbench imports from this repository.  It builds the
usual ``main.Win`` in hosted mode and reports what the home page needs.  The
standalone application (RUN_STUDIO.bat / ``python main.py``) does not use it.
Nothing here starts recordings or changes calibration: it observes, and the
device panel only reconnects the brush on request (the same as 手动重连).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

CONTRACT = 1
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

_TRANSPORT = {"ble": "C3 蓝牙直连", "wifi": "C3 Wi-Fi 热点", "serial": "S3 USB 串口"}


def _count_recordings(logs, limit=5000):
    """Number of .brlog files under ``logs`` and the newest one (bounded walk)."""
    count, newest = 0, None
    if not logs.is_dir():
        return 0, None
    stack = [(logs, 0)]
    while stack and count < limit:
        folder, depth = stack.pop()
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir() and depth < 3:
                    stack.append((entry, depth + 1))
                elif entry.suffix.lower() == ".brlog":
                    count += 1
                    mtime = entry.stat().st_mtime
                    if newest is None or mtime > newest[1]:
                        newest = (entry.name, mtime)
            except OSError:
                continue
    return count, newest


class EBrushModule:
    id = "ebrush"
    title = "E-Brush 采集"
    contract = CONTRACT

    def __init__(self, host):
        import journey_motion
        import main as studio_main
        self.host = host
        self.args, _unknown = studio_main.build_parser().parse_known_args(host.module_args(self.id))
        self._journey_motion = journey_motion
        self.header = journey_motion.JourneyHeader()
        self.lamp = journey_motion.SealLamp("毛笔 · 检测中")
        self.panel = host.make_side_panel("acquire", "设备与参数")
        self._recordings = (0, None)
        self._recordings_at = -1e9
        self._scan_until = 0.0
        self._scan_thread = None
        embed = {
            "theme": host.theme_mode, "motion": host.motion_enabled,
            "header": self.header, "lamp": self.lamp, "panel": self.panel,
            "icon": host.bind_icon, "publish": host.publish,
            "status": lambda text, timeout=0: host.show_message(text, timeout),
            "navigate": lambda: host.navigate("acquire"),
        }
        self.win = studio_main.Win(self.args, embed=embed)

    # ---- contract: structure ------------------------------------------
    def pages(self):
        return [{"key": "acquire", "title": "数据采集", "icon": "brush", "order": 20}]

    def widget(self, _key):
        return self.win

    def activate(self, _key, target):
        from studio_sections import VIEW_PRESETS
        section = (target or {}).get("section")
        if section in VIEW_PRESETS:
            veil = self.win._scroll_veil
            if (target or {}).get("quiet"):
                self.win._scroll_veil = None    # the workbench page reveal already answers this click
            try:
                self.win.navigation.select(section)
            finally:
                self.win._scroll_veil = veil
        if (target or {}).get("panel"):
            self.panel.reveal(target["panel"])

    def chrome(self):
        jm = self._journey_motion
        return {"banner": self.header, "indicators": [self.lamp],
                "splash": lambda window, title, subtitle: jm.JourneySplash(window, title, subtitle),
                "backdrop": lambda widget: self.win._backdrop.paint(widget)}

    def style_sheet(self, mode, _tokens):
        from material_theme import style_sheet
        return style_sheet(mode)

    def stages(self):
        return [{"key": "capture", "order": 10, "title": "数据采集", "icon": "brush", "page": "acquire",
                 "desc": "连接毛笔，录制运笔与传感数据", "metric": {"tag": "Data"}}]

    def shortcuts(self):
        return [
            {"key": "pose", "title": "姿态映射校准", "desc": "UP0 七步引导，锁定笔杆坐标", "icon": "pose",
             "page": "acquire", "target": {"section": "calibration"}},
            {"key": "hall", "title": "霍尔外参标定", "desc": "多姿态采集，求解安装外参", "icon": "magnet",
             "page": "acquire", "target": {"section": "calibration"}},
            {"key": "camera", "title": "相机与视觉验证", "desc": "RGB-D、SAM3 掩膜与轴向比对", "icon": "camera",
             "page": "acquire", "target": {"section": "camera"}},
            {"key": "handoff", "title": "数据交接", "desc": "生成移交清单，一键导入训练", "icon": "handoff",
             "page": "acquire", "target": {"section": "handoff"}},
        ]

    # ---- contract: live state (fast; reads published values only) ------
    def _session(self):
        try:
            return self.win.agent.session.status() or {}
        except Exception:
            return {}

    def _recording_count(self):
        now = time.monotonic()
        if now - self._recordings_at > 5.0:
            self._recordings_at = now
            self._recordings = _count_recordings(ROOT / "logs")
        return self._recordings

    def summary(self):
        s = self.win.br.status()
        q = self.win._last_quality or {}
        session = self._session()
        count, newest = self._recording_count()
        hz = q.get("host_receive_hz")
        if session.get("active"):
            state, headline = "active", f"录制中 · {session.get('frames', 0)} 帧"
        elif s.get("streaming_data"):
            state, headline = "active", f"数据流动 · {hz:.0f} Hz" if hz else "数据流动中"
        elif count:
            state, headline = "done", f"已有 {count} 份录制"
        else:
            state, headline = "idle", "等待连接毛笔"
        caption = (f"录制中 · {session.get('frames', 0)} 帧" if session.get("active") else
                   f"最近 {time.strftime('%m-%d %H:%M', time.localtime(newest[1]))}" if newest else "打开采集目录")
        metric = {"tag": "Data", "value": count, "unit": "份录制", "caption": caption,
                  "action": {"kind": "open_path", "path": str(ROOT / "logs")}}
        return {"stages": {"capture": {"state": state, "headline": headline, "metric": metric}},
                "device": self._device(s, q), "status": self._status(s)}

    def _device(self, s, q):
        transport = _TRANSPORT.get(s.get("transport"), "未知连接")
        name = self.win.br.ble_name if s.get("transport") == "ble" else (s.get("port") or "S3 串口")
        scanning = bool(s.get("connecting")) or (time.monotonic() < self._scan_until and not s.get("connected"))
        rescan = {"label": "重新扫描", "icon": "search", "action": "scan"}
        if s.get("streaming_data"):
            hz, gap = q.get("host_receive_hz"), q.get("frame_gap_percent_window")
            chips = [{"text": f"{hz:.0f} Hz" if hz else "接收中", "level": "good"},
                     {"text": "缺口 —" if gap is None else f"缺口 {gap:.2f}%",
                      "level": "good" if not gap or gap < 1 else "warning"},
                     {"text": "IMU " + str(q.get("imu", "—")), "level": "good" if q.get("imu") == "有效 / 新鲜" else "warning"},
                     {"text": "Hall " + str(q.get("hall", "—")), "level": "idle"}]
            return {"state": "streaming", "title": f"{name} · 数据流动中", "chips": chips,
                    "desc": f"{transport}；时钟{'已同步' if s.get('clock_synced') else '未同步'}。{q.get('summary', '')}",
                    "primary": {"label": "进入采集", "icon": "arrow-right", "action": "open"}, "secondary": rescan}
        if s.get("connected"):
            return {"state": "connected", "title": f"已连接 {name} · 等待数据",
                    "desc": "设备已连接，还没收到有效 DATA 帧。检查传感器供电与固件，然后重新扫描。",
                    "primary": rescan, "secondary": {"label": "连接设置", "icon": "sliders", "action": "settings"}}
        if scanning:
            return {"state": "scanning", "title": f"正在扫描 {name}…",
                    "desc": f"{transport}。保持毛笔开机并靠近电脑，扫描最长约 8 秒。",
                    "secondary": {"label": "连接设置", "icon": "sliders", "action": "settings"}}
        receiver_idle = self.win.br.bs is None and not (self.win.br._reconnect_thread and
                                                         self.win.br._reconnect_thread.is_alive())
        if receiver_idle and getattr(self.args, "no_brush", False):
            return {"state": "off", "title": "毛笔接收未启动",
                    "desc": "当前是预览模式（--no-brush）。需要采集时点击下方按钮开始接收。",
                    "primary": {"label": "启动接收", "icon": "power", "action": "scan"}}
        error = s.get("error") or ""
        return {"state": "error" if error else "idle", "title": "请连接并扫描您的毛笔",
                "desc": ("打开毛笔电源，点击下方按钮扫描 EBrush-C3（C3 蓝牙直连）。旧版 S3 请在“连接设置”里切换为 USB 串口。"
                         + (f"\n上次结果：{error[:110]}" if error else "")),
                "primary": {"label": "扫描设备", "icon": "search", "action": "scan"},
                "secondary": {"label": "连接设置", "icon": "sliders", "action": "settings"}}

    def _status(self, s):
        if s.get("streaming_data"):
            brush = {"key": "brush", "text": "毛笔 · 数据流动", "level": "good"}
        elif s.get("connected"):
            brush = {"key": "brush", "text": "毛笔 · 等待数据", "level": "warning"}
        else:
            brush = {"key": "brush", "text": "毛笔 · 未连接", "level": "error" if s.get("error") else "idle",
                     "tooltip": s.get("error", "")}
        if getattr(self.args, "camera_backend", "none") == "none":
            camera = {"key": "camera", "text": "相机 · 未启用", "level": "idle"}
        else:
            try:
                info = self.win.hp.status() or {}
            except Exception:
                info = {}
            # HP60CSource/Reader report state=ONLINE + attached + frame age, not the
            # connected/running flags this badge used to look for.
            state = str(info.get("state", "")).upper()
            age = info.get("last_frame_age_s")
            live = state == "ONLINE" and (age is None or float(age) < 3.0)
            if live:
                camera = {"key": "camera", "text": "相机 · 数据流动", "level": "good",
                          "tooltip": f"{info.get('backend', '')} {info.get('frame_age_ms', '')} ms"}
            elif state in ("ONLINE", "STARTING") or info.get("attached"):
                camera = {"key": "camera", "text": "相机 · 已连接", "level": "warning",
                          "tooltip": str(info.get("reason") or info.get("debug_text") or "")}
            else:
                camera = {"key": "camera", "text": "相机 · 未连接", "level": "warning",
                          "tooltip": str(info.get("reason") or info.get("error") or "")}
        quality = self.win._last_quality or {}
        if quality.get("summary"):
            brush["tooltip"] = quality["summary"]
        self._update_brush_badge(s)
        return [brush, camera]

    def _update_brush_badge(self, s):
        section = getattr(self.win, "brush_section", None)
        if section is None:
            return
        if s.get("streaming_data"):
            section.set_badge("已连接", "good")
        elif s.get("connected"):
            section.set_badge("等待数据", "warning")
        elif s.get("connecting"):
            section.set_badge("扫描中", "idle")
        else:
            section.set_badge("未连接", "error" if s.get("error") else "idle")

    # ---- contract: actions ---------------------------------------------
    def device_action(self, name):
        if name == "settings":
            self.host.navigate("acquire", {"panel": "brush"})
            return
        if name != "scan":
            return
        if self._session().get("active"):
            self.host.show_message("录制进行中，结束录制后再重新扫描", 6000)
            return
        if self._scan_thread is not None and self._scan_thread.is_alive():
            return
        source = self.win.br
        auto = self.win.chk_auto_reconnect.isChecked()

        def reconnect():                        # off the GUI thread: close() may wait ~2 s
            try:
                source.close()
                source.auto_reconnect = auto
                source.start()
            except Exception as exc:
                source.error = f"{type(exc).__name__}: {exc}"

        self._scan_until = time.monotonic() + 10.0
        self._scan_thread = threading.Thread(target=reconnect, name="WorkbenchBrushScan", daemon=True)
        self._scan_thread.start()
        self.host.show_message("正在扫描电子毛笔…", 4000)

    def busy(self):
        session = self._session()
        if session.get("active"):
            return (f"正在录制第 {session.get('recording_index', '?')} 份（{session.get('frames', 0)} 帧）。"
                    "退出会终止录制，已写入的文件会保留。")
        return None

    def help_target(self, _page=None):
        return getattr(self.win, "learning", None)

    def apply_theme(self, mode, _tokens):
        self.win.apply_mode(mode)
        learning = getattr(self.win, "learning", None)
        if learning is not None:
            learning.set_theme(mode)

    def set_motion(self, enabled):
        self._journey_motion.state().set_enabled(bool(enabled))

    def shutdown(self):
        self.win.shutdown()


def create_module(host):
    return EBrushModule(host)
