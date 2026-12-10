"""The workbench window: host side of the module contract (see contract.py)."""
from __future__ import annotations

import json
import os
import weakref

from PySide6 import QtCore, QtGui, QtWidgets

from . import CONTRACT, PACKAGE_DIR, __version__
from . import style as qss
from . import tokens as design
from .contract import merge_stages
from .home import HomePage
from .kit import IconFactory, SidePanel, Toast
from .motion import PageReveal
from .loader import ModuleLoader

Qt = QtCore.Qt
HOME = "home"
_REDUCE_MOTION = os.environ.get("EBRUSH_REDUCE_MOTION", "") in ("1", "true", "yes")


def load_brand():
    return json.loads((PACKAGE_DIR / "brand.json").read_text(encoding="utf-8"))


def _stroke(rect):
    """Tapered ink stroke used as the active-tab marker."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    path = QtGui.QPainterPath()
    path.moveTo(x, y + h * 0.65)
    path.cubicTo(x + w * 0.18, y + h * 0.05, x + w * 0.55, y, x + w * 0.92, y + h * 0.18)
    path.quadTo(x + w * 1.02, y + h * 0.45, x + w * 0.90, y + h * 0.78)
    path.cubicTo(x + w * 0.60, y + h * 1.02, x + w * 0.25, y + h * 0.95, x, y + h * 0.65)
    path.closeSubpath()
    return path


class _BrandAndTabs(QtWidgets.QWidget):
    """Brand mark and page tabs as ONE child of the top bar, so a journey banner
    (which paints between its left and right children) keeps the middle free."""

    def __init__(self):
        super().__init__()
        self.setObjectName("shell_brand_block")
        self._mark = QtCore.QRectF()
        self.color = QtGui.QColor("#1F5F5E")
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_mark)

    def move_mark(self, button, animate):
        g = QtCore.QRectF(button.geometry())
        width = max(24.0, min(g.width() - 28.0, 58.0))
        target = QtCore.QRectF(g.center().x() - width / 2, g.bottom() - 7, width, 5)
        self._anim.stop()
        if animate and self._mark.isValid() and self.isVisible():
            self._anim.setStartValue(QtCore.QRectF(self._mark))
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_mark(target)

    def _set_mark(self, rect):
        self._mark = QtCore.QRectF(rect)
        self.update()

    def paintEvent(self, _event):
        if self._mark.isValid():
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.color)
            p.drawPath(_stroke(self._mark))
            p.end()


class ShellWindow(QtWidgets.QMainWindow):
    contract = CONTRACT

    def __init__(self, options=None, module_argv=()):
        super().__init__()
        self.setObjectName("workbench_shell")
        self.options = options
        self._module_argv = list(module_argv)
        self.settings = QtCore.QSettings("E-Brush", "Workbench")
        self.brand = load_brand()
        self.theme_mode = self._initial_theme()
        self.motion_enabled = self._initial_motion()
        self.tokens = design.tokens(self.theme_mode)
        self.icons = IconFactory(lambda: self.tokens, self)
        self.records, self.chrome = [], {}
        self._pages, self._owner, self._widgets, self._tabs, self._chips = [], {}, {}, {}, {}
        self._panels = []
        self._emblems = {}
        self.current_page = None
        self._opened = self._closing = False
        self._idle = QtWidgets.QLabel()          # exists before modules may report status
        self.setWindowTitle(self.brand.get("window_title", "E·Brush 工作台"))
        self._apply_style(with_modules=False)
        self.records = ModuleLoader(self).load_all(only=self._only())
        self._collect_chrome_and_pages()
        self._build()
        self._apply_style()
        self._push_theme()
        self._restore_geometry()
        self._install_shortcuts()
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._heartbeat)
        self._timer.start()
        start = getattr(options, "page", None) or self.settings.value("shell/page", HOME)
        self.show_page(start if start in self._owner or start == HOME else HOME)

    # ------------------------------------------------------------------
    # host API (contract v1); call on the GUI thread
    # ------------------------------------------------------------------
    def module_args(self, _module_id):
        return list(self._module_argv)

    def make_side_panel(self, key, title):
        panel = SidePanel(key, title, self.icons, settings=self.settings, motion=lambda: self.motion_enabled)
        self._panels.append(weakref.ref(panel))
        return panel

    def icon(self, name, size=18, role="text"):
        return self.icons.icon(name, size, role)

    def bind_icon(self, widget, name, size=18, role="text"):
        return self.icons.bind(widget, name, size, role)

    def publish(self, event, payload=None):
        data = dict(payload or {})
        QtCore.QTimer.singleShot(0, lambda: self._on_event(event, data))

    def navigate(self, page, target=None):
        self.show_page(page, target or {})

    def show_message(self, text, timeout_ms=0, level="info"):
        text = str(text or "")
        if timeout_ms and int(timeout_ms) > 0:
            self.statusBar().showMessage(text, int(timeout_ms))
        else:
            self._idle.setText(text)

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def _only(self):
        value = getattr(self.options, "modules", None)
        return {item.strip() for item in value.split(",") if item.strip()} if value else None

    def _initial_theme(self):
        forced = getattr(self.options, "theme", None)
        if forced in design.MODES:
            return forced
        mode = self.settings.value("shell/theme", None)
        if mode not in design.MODES:          # first start: follow E-Brush's last choice
            mode = QtCore.QSettings("E-Brush", "Studio").value("ui/crane_theme", "dark")
        return mode if mode in design.MODES else "dark"

    def _initial_motion(self):
        if _REDUCE_MOTION:
            return False
        return str(self.settings.value("shell/motion", "true")).lower() != "false"

    def _collect_chrome_and_pages(self):
        for record in self.records:
            chrome = record.call("chrome") or {}
            for key in ("banner", "splash", "backdrop"):
                if chrome.get(key) is not None and key not in self.chrome:
                    self.chrome[key] = chrome[key]
            self.chrome.setdefault("indicators", []).extend(chrome.get("indicators") or [])
        pages = [{"key": HOME, "title": "首页", "icon": "home", "order": 0}]
        for record in self.records:
            for page in record.call("pages", default=[]) or []:
                if page["key"] not in self._owner and page["key"] != HOME:
                    self._owner[page["key"]] = record
                    pages.append(dict(page, module=record.id))
        self._pages = sorted(pages, key=lambda p: (p.get("order", 50), p["key"]))

    def _build(self):
        central = QtWidgets.QWidget()
        central.setObjectName("shell_central")
        self.setCentralWidget(central)
        column = QtWidgets.QVBoxLayout(central)
        column.setContentsMargins(10, 8, 10, 4)
        column.setSpacing(8)
        bar = self.chrome.get("banner")
        if bar is None:
            bar = QtWidgets.QWidget()
            bar.setObjectName("shell_topbar")
            bar.setFixedHeight(72)
            bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.topbar = bar
        self._build_topbar(bar)
        column.addWidget(bar)
        self.pages = QtWidgets.QStackedWidget()
        self.pages.setObjectName("shell_pages")
        column.addWidget(self.pages, 1)
        self.home = HomePage(self.icons, lambda: self.motion_enabled)
        self.home.stageActivated.connect(self._open_target)
        self.home.metricActivated.connect(self._run_metric_action)
        self.home.shortcutActivated.connect(self._open_shortcut)
        self.home.deviceAction.connect(self._device_action)
        self.pages.addWidget(self.home)
        self.toast = Toast(central, self.icons, lambda: self.motion_enabled)
        self.reveal = PageReveal(central, lambda: self.tokens, lambda: self.motion_enabled)
        status = self.statusBar()
        status.setObjectName("shell_status")
        self._idle.setObjectName("status_idle")
        status.addWidget(self._idle, 1)
        self._chip_box = QtWidgets.QWidget()
        self._chip_row = QtWidgets.QHBoxLayout(self._chip_box)
        self._chip_row.setContentsMargins(0, 0, 0, 0)
        self._chip_row.setSpacing(2)
        status.addPermanentWidget(self._chip_box)
        version = QtWidgets.QLabel(f"工作台 {__version__} · 协议 v{CONTRACT}")
        version.setObjectName("status_idle")
        status.addPermanentWidget(version)

    def _build_topbar(self, bar):
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(18, 8, 14, 8)
        row.setSpacing(10)
        self._left = _BrandAndTabs()
        left = QtWidgets.QHBoxLayout(self._left)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(4)
        self.brand_mark = QtWidgets.QLabel()
        self.brand_mark.setFixedSize(40, 40)
        left.addWidget(self.brand_mark)
        words = QtWidgets.QVBoxLayout()
        words.setContentsMargins(6, 0, 18, 0)
        words.setSpacing(1)
        words.addStretch(1)
        name = QtWidgets.QLabel(self.brand.get("wordmark", ""))
        name.setObjectName("shell_brand")
        tagline = QtWidgets.QLabel(self.brand.get("tagline", ""))
        tagline.setObjectName("shell_brand_sub")
        words.addWidget(name)
        words.addWidget(tagline)
        words.addStretch(1)
        left.addLayout(words)
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for number, spec in enumerate(self._pages, start=1):
            button = QtWidgets.QToolButton()
            button.setObjectName("shell_tab")
            button.setText(spec["title"])
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setToolTip(f"{spec['title']}（Ctrl+{number}）" if number <= 9 else spec["title"])
            self.icons.bind(button, spec.get("icon", "dot"), 18, "muted", active_role="text", checked_role="primary")
            button.clicked.connect(lambda _checked=False, key=spec["key"]: self.show_page(key))
            group.addButton(button)
            left.addWidget(button)
            self._tabs[spec["key"]] = button
        row.addWidget(self._left)
        row.addStretch(1)
        controls = QtWidgets.QWidget()
        controls.setObjectName("shell_controls")
        right = QtWidgets.QHBoxLayout(controls)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)
        for widget in self.chrome.get("indicators", []):
            right.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self.scan_button = None
        if self._device_record() is not None:
            self.scan_button = QtWidgets.QPushButton("扫描设备")
            self.scan_button.setObjectName("pill_primary")
            self.scan_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.scan_button.setToolTip("扫描并连接电子毛笔")
            self.icons.bind(self.scan_button, "search", 16, "on_primary")
            self.scan_button.clicked.connect(lambda _checked=False: self._device_action("scan"))
            right.addWidget(self.scan_button)
        self.theme_button = self._icon_button("sun" if self.theme_mode == "dark" else "moon",
                                              "切换日 / 夜配色", self._toggle_theme)
        self.motion_button = self._icon_button("wave" if self.motion_enabled else "wave-off",
                                               "开关界面动效（开场、旅程、展开动画）", self._toggle_motion)
        self.motion_button.setEnabled(not _REDUCE_MOTION)
        self.help_button = self._icon_button("help", "帮助与学习中心（F1 解释当前控件）", None)
        self.help_menu = QtWidgets.QMenu(self.help_button)
        self.help_menu.aboutToShow.connect(self._fill_help_menu)
        self.help_button.setMenu(self.help_menu)
        self.help_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        for button in (self.theme_button, self.motion_button, self.help_button):
            right.addWidget(button)
        row.addWidget(controls)
        self._refresh_brand_mark()

    def _icon_button(self, icon, tip, slot):
        button = QtWidgets.QToolButton()
        button.setObjectName("shell_icon")
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.icons.bind(button, icon, 18, "text")
        if slot is not None:
            button.clicked.connect(lambda _checked=False: slot())
        return button

    def _install_shortcuts(self):
        def add(sequence, handler):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(handler)
        for number, spec in enumerate(self._pages[:9], start=1):
            add(f"Ctrl+{number}", lambda key=spec["key"]: self.show_page(key))
        add("Ctrl+B", self._toggle_panel)
        add("F1", self._context_help)
        add("Ctrl+Shift+H", lambda: self._open_center(None))

    def _restore_geometry(self):
        self.setMinimumSize(1100, 700)
        geometry = self.settings.value("shell/geometry")
        if geometry is not None and self.restoreGeometry(geometry):
            return
        screen = QtWidgets.QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.resize(min(1600, max(1100, int(area.width() * 0.94))), min(980, max(700, int(area.height() * 0.92))))
        else:
            self.resize(1480, 900)

    # ------------------------------------------------------------------
    # pages
    # ------------------------------------------------------------------
    def show_page(self, key, target=None, origin=None):
        target = dict(target or {})
        if key != HOME and key not in self._owner:
            key = HOME
        previous = self.current_page
        moving = previous is not None and previous != key and self._opened
        if moving:
            order = [p["key"] for p in self._pages]
            forward = order.index(key) > order.index(previous) if previous in order and key in order else True
            local = None
            if origin is not None:
                point = self.pages.mapFromGlobal(QtCore.QPoint(int(origin[0]), int(origin[1])))
                local = QtCore.QPointF(point)
            # The module's own section veil would repeat this motion: tell it to stay still.
            if self.reveal.play(self.pages, local, forward):
                target.setdefault("quiet", True)
        if key == HOME:
            self.pages.setCurrentWidget(self.home)
            self._refresh_home()
        else:
            record = self._owner[key]
            widget = self._widgets.get(key)
            if widget is None:
                widget = record.call("widget", key)
                if widget is None:
                    self.show_message(f"{record.title} 暂时无法打开“{key}”", 6000)
                    return
                self._widgets[key] = widget
                if self.pages.indexOf(widget) < 0:
                    self.pages.addWidget(widget)
            self.pages.setCurrentWidget(widget)
            record.call("activate", key, target)
        self._check_tab(key)
        self.settings.setValue("shell/page", key)

    def _check_tab(self, key):
        self.current_page = key
        button = self._tabs.get(key)
        if button is None:
            return
        button.setChecked(True)
        animate = self.motion_enabled and self._opened
        QtCore.QTimer.singleShot(0, lambda b=button, a=animate: self._left.move_mark(b, a))

    def _open_target(self, spec):
        self.show_page(spec.get("page", HOME), spec.get("target") or {}, spec.get("_origin"))

    def _open_shortcut(self, spec):
        if spec.get("action") == "help":
            self._open_center(spec.get("module"))
        else:
            self._open_target(spec)

    def _run_metric_action(self, stage):
        action = (stage.get("metric") or {}).get("action") or {}
        if action.get("kind") == "open_path" and action.get("path"):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(action["path"])))
        elif action.get("kind") == "navigate":
            self.show_page(action.get("page", HOME), action.get("target") or {}, stage.get("_origin"))
        else:
            self._open_target(stage)

    def _device_record(self):
        for record in self.records:
            if record.ok and callable(getattr(record.module, "device_action", None)):
                return record
        return None

    def _device_action(self, action):
        record = self._device_record()
        if record is None:
            return
        if action == "open":
            page = next((p["key"] for p in self._pages if p.get("module") == record.id), HOME)
            self.show_page(page)
        else:
            record.call("device_action", action)
        QtCore.QTimer.singleShot(300, self._heartbeat)

    def _toggle_panel(self):
        page = self.pages.currentWidget()
        for ref in list(self._panels):
            panel = ref()
            if panel is None:
                self._panels.remove(ref)
            elif page is not None and page.isAncestorOf(panel):
                panel.toggle()
                return

    # ------------------------------------------------------------------
    # events between modules
    # ------------------------------------------------------------------
    def _on_event(self, event, payload):
        if event == "status":
            self.show_message(payload.get("text", ""), payload.get("timeout_ms", 6000))
        elif event == "navigate":
            self.show_page(payload.get("page", HOME), payload.get("target") or {})
        elif event == "page.sync":
            if payload.get("page") in self._owner and self.pages.currentWidget() is self._widgets.get(payload["page"]):
                self._check_tab(payload["page"])
        elif event == "summary.changed":
            QtCore.QTimer.singleShot(0, self._heartbeat)
        elif event == "handoff.created":
            self._offer_import(payload)
        else:
            self.dispatch(event, payload)

    def dispatch(self, event, payload):
        handled = False
        for record in self.records:
            if event in record.accepts():
                record.call("handle", event, payload)
                handled = True
        return handled

    def _offer_import(self, payload):
        manifest = payload.get("manifest") or payload.get("path")
        if not manifest:
            return
        if not any("data.import" in record.accepts() for record in self.records):
            self.show_message("移交清单已生成：" + os.path.basename(manifest), 8000)
            return
        self.toast.show_message(f"移交清单已生成：{os.path.basename(manifest)}", icon="handoff",
                                action="导入到训练",
                                callback=lambda: self.dispatch("data.import", {"path": manifest}))

    # ------------------------------------------------------------------
    # home and status line
    # ------------------------------------------------------------------
    def collect_view(self):
        stages, summaries, shortcuts, status, device = [], {}, [], [], None
        for record in self.records:
            summary = record.call("summary", default={}) or {}
            summaries[record.id] = summary
            for stage in record.call("stages", default=[]) or []:
                stages.append(dict(stage, module=record.id))
            if device is None and summary.get("device"):
                device = dict(summary["device"], module=record.id)
            shortcuts.extend(dict(item, module=record.id) for item in (record.call("shortcuts", default=[]) or []))
            status.extend(summary.get("status") or [])
        if any(record.call("help_target", None) for record in self.records):
            shortcuts.append({"key": "help", "title": "学习中心", "desc": "控件说明与新手课程",
                              "icon": "book", "action": "help", "module": None})
        return {"stages": merge_stages(stages, summaries), "device": device, "shortcuts": shortcuts,
                "status": status}

    def _heartbeat(self):
        if self._closing:
            return
        view = self.collect_view()
        self._update_chips(view["status"])
        if self.pages.currentWidget() is self.home:
            self.home.update_view(view, self.brand, self._emblem("dark"), self.tokens)

    def _refresh_home(self):
        self.home.update_view(self.collect_view(), self.brand, self._emblem("dark"), self.tokens)

    def _update_chips(self, items):
        seen = set()
        for item in items:
            key = item.get("key", "")
            seen.add(key)
            chip = self._chips.get(key)
            if chip is None:
                chip = QtWidgets.QLabel()
                chip.setObjectName("status_chip")
                self._chip_row.addWidget(chip)
                self._chips[key] = chip
            level = item.get("level", "idle")
            if chip.text() != item.get("text", "") or chip.property("level") != level:
                chip.setText(item.get("text", ""))
                chip.setProperty("level", level)
                chip.style().unpolish(chip)
                chip.style().polish(chip)
            chip.setToolTip(item.get("tooltip", ""))
            chip.show()
        for key, chip in self._chips.items():
            if key not in seen:
                chip.hide()

    def _emblem(self, variant):
        image = self._emblems.get(variant)
        if image is None:
            path = (PACKAGE_DIR / self.brand.get("emblem", {}).get(variant, "")).resolve()
            image = QtGui.QImage(str(path)) if path.is_file() else QtGui.QImage()
            self._emblems[variant] = image
        return image

    def _refresh_brand_mark(self):
        image = self._emblem(self.theme_mode)
        if image.isNull():
            self.brand_mark.clear()
            return
        dpr = self.devicePixelRatioF()
        pixmap = QtGui.QPixmap.fromImage(image.scaled(int(40 * dpr), int(40 * dpr),
                                                      Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
        pixmap.setDevicePixelRatio(dpr)
        self.brand_mark.setPixmap(pixmap)
        self._left.color = QtGui.QColor(self.tokens["primary"])
        self._left.update()

    # ------------------------------------------------------------------
    # theme, motion, help
    # ------------------------------------------------------------------
    def _apply_style(self, with_modules=True):
        t = self.tokens
        parts = [qss.base(t)]
        if with_modules:
            parts += [record.call("style_sheet", self.theme_mode, t, default="") or "" for record in self.records]
        parts.append(qss.components(t))
        app = QtWidgets.QApplication.instance()
        app.setPalette(self._palette(t))
        app.setStyleSheet("\n".join(parts))

    @staticmethod
    def _palette(t):
        palette = QtGui.QPalette()
        roles = ((QtGui.QPalette.ColorRole.Window, "surface"), (QtGui.QPalette.ColorRole.WindowText, "text"),
                 (QtGui.QPalette.ColorRole.Base, "surface_low"), (QtGui.QPalette.ColorRole.AlternateBase, "surface_high"),
                 (QtGui.QPalette.ColorRole.Text, "text"), (QtGui.QPalette.ColorRole.Button, "surface_high"),
                 (QtGui.QPalette.ColorRole.ButtonText, "text"), (QtGui.QPalette.ColorRole.Highlight, "primary"),
                 (QtGui.QPalette.ColorRole.HighlightedText, "on_primary"),
                 (QtGui.QPalette.ColorRole.ToolTipBase, "surface_high"), (QtGui.QPalette.ColorRole.ToolTipText, "text"),
                 (QtGui.QPalette.ColorRole.PlaceholderText, "muted"), (QtGui.QPalette.ColorRole.Link, "primary"))
        for role, key in roles:
            palette.setColor(role, QtGui.QColor(t[key]))
        for role in (QtGui.QPalette.ColorRole.Text, QtGui.QPalette.ColorRole.ButtonText):
            palette.setColor(QtGui.QPalette.ColorGroup.Disabled, role, QtGui.QColor(t["muted"]))
        return palette

    def _push_theme(self):
        for record in self.records:
            record.call("apply_theme", self.theme_mode, dict(self.tokens))
            record.call("set_motion", self.motion_enabled)

    def set_theme(self, mode):
        if mode not in design.MODES:
            return
        self.theme_mode, self.tokens = mode, design.tokens(mode)
        self._apply_style()
        self.icons.refresh()
        self._push_theme()
        self.icons.rename(self.theme_button, "sun" if mode == "dark" else "moon")
        self._refresh_brand_mark()
        self._refresh_home()
        self.settings.setValue("shell/theme", mode)
        self.update()

    def _toggle_theme(self):
        self.set_theme(design.other(self.theme_mode))

    def set_motion(self, enabled):
        self.motion_enabled = bool(enabled) and not _REDUCE_MOTION
        for record in self.records:
            record.call("set_motion", self.motion_enabled)
        self.icons.rename(self.motion_button, "wave" if self.motion_enabled else "wave-off")
        self.settings.setValue("shell/motion", "true" if self.motion_enabled else "false")

    def _toggle_motion(self):
        self.set_motion(not self.motion_enabled)

    def _help_targets(self):
        targets = []
        for record in self.records:
            target = record.call("help_target", None)
            if target is not None:
                targets.append((record, target))
        return targets

    def _current_help(self):
        record = self._owner.get(self.current_page)
        if record is not None:
            target = record.call("help_target", self.current_page)
            if target is not None:
                return target
        targets = self._help_targets()
        return targets[0][1] if targets else None

    def _context_help(self):
        target = self._current_help()
        if target is not None:
            target.context_help()

    def _open_center(self, module_id):
        target = None
        for record, candidate in self._help_targets():
            if record.id == module_id:
                target = candidate
        target = target or self._current_help()
        if target is not None:
            target.open_center(courses=True)

    def _fill_help_menu(self):
        menu = self.help_menu
        menu.clear()
        targets = self._help_targets()
        for record, target in targets:
            action = menu.addAction(f"学习中心 · {record.title}")
            action.triggered.connect(lambda _checked=False, t=target: t.open_center(courses=True))
        if targets:
            menu.addSeparator()
            explain = menu.addAction("解释当前控件\tF1")
            explain.triggered.connect(lambda _checked=False: self._context_help())
            hover = menu.addAction("悬停显示介绍")
            hover.setCheckable(True)
            hover.setChecked(all(getattr(t, "hover_enabled", True) for _r, t in targets))
            hover.toggled.connect(lambda value: [t.set_preference("hover", bool(value)) for _r, t in targets])
            menu.addSeparator()
        about = menu.addAction("关于工作台")
        about.triggered.connect(lambda _checked=False: self._about())

    def _about(self):
        lines = [f"E·Brush 工作台 {__version__} · 模块协议 v{CONTRACT}", ""]
        for record in self.records:
            lines.append(f"{record.title}：{'已载入' if record.ok else '未载入 · ' + str(record.error)}")
        lines += ["", "两个工作台各自是独立仓库，也都能单独启动；本窗口只把它们放在同一个工作流程里。"]
        QtWidgets.QMessageBox.information(self, "关于工作台", "\n".join(lines))

    # ------------------------------------------------------------------
    # window events
    # ------------------------------------------------------------------
    def paintEvent(self, event):
        painter = self.chrome.get("backdrop")
        if painter is not None:
            try:
                painter(self)
                return
            except Exception:
                self.chrome.pop("backdrop", None)
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(self.tokens["surface"]))
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._opened:
            self._opened = True
            QtCore.QTimer.singleShot(0, self._play_opening)

    def _play_opening(self):
        factory = self.chrome.get("splash")
        if factory is None or not self.motion_enabled or getattr(self.options, "no_splash", False):
            return
        try:
            self._splash = factory(self, self.brand.get("wordmark", ""), self.brand.get("splash_subtitle", ""))
            self._splash.start()
        except Exception as exc:          # the opening is decoration only
            self.show_message(f"开场动画未播放：{exc}", 5000)

    def closeEvent(self, event):
        reasons = [reason for reason in (record.call("busy") for record in self.records) if reason]
        if reasons and not self._closing:
            answer = QtWidgets.QMessageBox.question(
                self, "退出工作台", "\n\n".join(reasons) + "\n\n确定退出吗？",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._closing = True
        self._timer.stop()
        self.settings.setValue("shell/geometry", self.saveGeometry())
        for record in reversed(self.records):
            record.call("shutdown")
        super().closeEvent(event)
