"""Shared Qt components of the workbench: themed SVG icons, the 收纳栏, a toast.

Modules never import this file; they receive a SidePanel from ``host.make_side_panel``
and icons through ``host.bind_icon`` (see contract.py).
"""
from __future__ import annotations

import weakref

from PySide6 import QtCore, QtGui, QtWidgets

try:
    from PySide6.QtSvg import QSvgRenderer
except ImportError:          # QtSvg ships with PySide6-Essentials; buttons keep their text if absent
    QSvgRenderer = None

from . import icons as icon_src
from . import motion as fx

QWIDGETSIZE_MAX = 16777215
SERIF_FAMILIES = ["Georgia", "Source Han Serif SC", "Noto Serif CJK SC", "Songti SC", "STZhongsong", "SimSun"]
SANS_FAMILIES = ["Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC", "Segoe UI"]


def flags(*members):
    """OR Qt enum members (even of different enum types) into the int QPainter expects."""
    value = 0
    for member in members:
        value |= int(getattr(member, "value", member))
    return value


def _font(families, px, bold, spacing):
    font = QtGui.QFont()
    font.setFamilies(list(families))
    font.setPixelSize(max(1, int(round(px))))
    font.setBold(bool(bold))
    if spacing:
        font.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return font


def serif_font(px, bold=True, spacing=0.0):
    return _font(SERIF_FAMILIES, px, bold, spacing)


def sans_font(px, bold=False, spacing=0.0):
    return _font(SANS_FAMILIES, px, bold, spacing)


def repolish(widget):
    """Re-apply QSS after a dynamic property change."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _app_dpr():
    app = QtWidgets.QApplication.instance()
    try:
        return max(1.0, float(app.devicePixelRatio())) if app is not None else 1.0
    except (AttributeError, TypeError):
        return 1.0


def render_svg(svg_text, width, height, dpr=None):
    """Rasterise SVG source into a HiDPI-aware transparent pixmap."""
    dpr = float(dpr or _app_dpr())
    w, h = max(1, int(round(width * dpr))), max(1, int(round(height * dpr)))
    image = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    if QSvgRenderer is not None:
        renderer = QSvgRenderer(QtCore.QByteArray(svg_text.encode("utf-8")))
        if renderer.isValid():
            painter = QtGui.QPainter(image)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            renderer.render(painter, QtCore.QRectF(0, 0, w, h))
            painter.end()
    pixmap = QtGui.QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


class IconFactory(QtCore.QObject):
    """Renders line icons in theme colours and re-skins every bound widget on refresh()."""

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self._colors = colors            # callable -> current token dict
        self._cache = {}
        self._bound = weakref.WeakKeyDictionary()

    def colors(self):
        return self._colors()

    def color(self, role):
        palette = self._colors()
        if isinstance(role, str) and role.startswith("#"):
            return role
        return palette.get(role) or palette.get("text", "#1C2F33")

    def pixmap(self, name, size=18, role="text", stroke=None):
        color = self.color(role)
        key = (name, int(size), color, stroke, round(_app_dpr(), 2))
        pixmap = self._cache.get(key)
        if pixmap is None:
            source = icon_src.svg(name, color, stroke_width=stroke or icon_src.STROKE)
            pixmap = render_svg(source, size, size)
            self._cache[key] = pixmap
        return pixmap

    def icon(self, name, size=18, role="text", active_role=None, checked_role="primary"):
        icon = QtGui.QIcon()
        on = self.pixmap(name, size, checked_role)
        icon.addPixmap(self.pixmap(name, size, role), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
        icon.addPixmap(self.pixmap(name, size, active_role or role), QtGui.QIcon.Mode.Active, QtGui.QIcon.State.Off)
        icon.addPixmap(on, QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
        icon.addPixmap(on, QtGui.QIcon.Mode.Active, QtGui.QIcon.State.On)
        icon.addPixmap(self.pixmap(name, size, "disabled"), QtGui.QIcon.Mode.Disabled, QtGui.QIcon.State.Off)
        return icon

    def bind(self, widget, name, size=18, role="text", **extra):
        """Give a button or label an icon that follows theme changes."""
        self._bound[widget] = (name, int(size), role, dict(extra))
        self._apply(widget, name, int(size), role, extra)
        return widget

    def unbind(self, widget):
        self._bound.pop(widget, None)
        if isinstance(widget, QtWidgets.QAbstractButton):
            widget.setIcon(QtGui.QIcon())
        elif isinstance(widget, QtWidgets.QLabel):
            widget.clear()

    def rename(self, widget, name):
        spec = self._bound.get(widget)
        if spec is not None:
            self.bind(widget, name, spec[1], spec[2], **spec[3])

    def _apply(self, widget, name, size, role, extra):
        if isinstance(widget, QtWidgets.QAbstractButton):
            widget.setIcon(self.icon(name, size, role, **extra))
            widget.setIconSize(QtCore.QSize(size, size))
        elif isinstance(widget, QtWidgets.QLabel):
            widget.setPixmap(self.pixmap(name, size, role))

    def refresh(self):
        self._cache.clear()
        for widget, (name, size, role, extra) in list(self._bound.items()):
            try:
                self._apply(widget, name, size, role, extra)
            except RuntimeError:         # the C++ side is already gone
                self._bound.pop(widget, None)


# ---------------------------------------------------------------------------
# 收纳栏: a side panel of collapsible sections (Bambu Studio style)
# ---------------------------------------------------------------------------
class _Chevron(QtWidgets.QWidget):
    """Chevron that turns (-90 deg folded, 0 deg open) instead of swapping glyphs."""

    def __init__(self, icons):
        super().__init__()
        self.setFixedSize(16, 16)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._icons, self.angle = icons, 0.0

    def set_angle(self, angle):
        self.angle = float(angle)
        self.update()

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(self.angle)
        p.drawPixmap(QtCore.QPointF(-7, -7), self._icons.pixmap("chevron-down", 14, "muted"))
        p.end()


class _SectionHeader(QtWidgets.QPushButton):
    """Clickable row: icon, title, status badge and chevron."""

    def __init__(self, title, icons):
        super().__init__()
        self.setObjectName("side_section_header")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(42)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(14, 0, 12, 0)
        row.setSpacing(10)
        self.icon_label = QtWidgets.QLabel()
        self.icon_label.setObjectName("side_section_icon")
        self.title_label = QtWidgets.QLabel(title)
        self.title_label.setObjectName("side_section_title")
        self.badge = QtWidgets.QLabel()
        self.badge.setObjectName("side_badge")
        self.badge.hide()
        self.chevron = _Chevron(icons)
        for label in (self.icon_label, self.title_label, self.badge):
            label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        row.addWidget(self.icon_label)
        row.addWidget(self.title_label)
        row.addStretch(1)
        row.addWidget(self.badge)
        row.addWidget(self.chevron)


class Section(QtWidgets.QFrame):
    toggled = QtCore.Signal(bool)

    def __init__(self, panel, key, title, icon, body, expanded=True):
        super().__init__()
        self.setObjectName("side_section")
        self.key, self.title, self.icon_name = key, title, icon
        self.rail_button = None
        self._panel = panel
        self._expanded = bool(expanded)
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.header = _SectionHeader(title, panel.icons)
        self.header.clicked.connect(lambda _checked=False: self.set_expanded(not self._expanded))
        column.addWidget(self.header)
        self.body = QtWidgets.QWidget()
        self.body.setObjectName("side_section_body")
        inner = QtWidgets.QVBoxLayout(self.body)
        inner.setContentsMargins(16, 2, 14, 14)
        inner.setSpacing(8)
        inner.addWidget(body)
        column.addWidget(self.body)
        self._anim = QtCore.QPropertyAnimation(self.body, b"maximumHeight", self)
        duration, curve = fx.mt.TIMING["section"]
        self._anim.setDuration(duration)
        self._anim.setEasingCurve(fx.easing(curve))
        self._anim.finished.connect(self._animation_done)
        self._chevron_from = self._chevron_to = 0.0
        self._chevron_anim = fx.animation(self, "chevron", self._turn)
        self._fade = None
        self.ink = fx.InkLayer(self.header, panel.icons.colors, panel.motion, radius=0.0)
        panel.icons.bind(self.header.icon_label, icon, 18, "primary")
        self._sync(animate=False)

    def is_expanded(self):
        return self._expanded

    def set_expanded(self, value, animate=True):
        value = bool(value)
        if value == self._expanded:
            return
        self._expanded = value
        self._sync(animate)
        self.toggled.emit(value)

    def set_badge(self, text, level="idle"):
        badge = self.header.badge
        if not text:
            badge.hide()
            return
        if badge.text() != text or badge.property("level") != level:
            badge.setText(text)
            badge.setProperty("level", level)
            repolish(badge)
        badge.show()

    def _turn(self, k):
        self.header.chevron.set_angle(self._chevron_from + (self._chevron_to - self._chevron_from) * k)
        if self._fade is not None:
            self._fade.setOpacity(k if self._expanded else 1.0 - k)

    def _sync(self, animate):
        self.header.setAccessibleName(f"{self.title}（{'已展开' if self._expanded else '已收起'}）")
        self._anim.stop()
        self._chevron_anim.stop()
        target = 0.0 if self._expanded else -90.0
        if not (animate and self._panel.motion() and self.isVisible()):
            self.header.chevron.set_angle(target)
            self.body.setGraphicsEffect(None)
            self._fade = None
            self.body.setMaximumHeight(QWIDGETSIZE_MAX)
            self.body.setVisible(self._expanded)
            return
        self._chevron_from, self._chevron_to = self.header.chevron.angle, target
        self._fade = QtWidgets.QGraphicsOpacityEffect(self.body)    # content fades with the fold
        self.body.setGraphicsEffect(self._fade)
        if self._expanded:
            self._fade.setOpacity(0.0)
            self.body.setMaximumHeight(0)
            self.body.show()
            self._anim.setStartValue(0)
            self._anim.setEndValue(max(1, self.body.sizeHint().height()))
        else:
            self._anim.setStartValue(max(1, self.body.height()))
            self._anim.setEndValue(0)
        self._chevron_anim.start()
        self._anim.start()

    def _animation_done(self):
        if not self._expanded:
            self.body.hide()
        self.body.setGraphicsEffect(None)
        self._fade = None
        self.body.setMaximumHeight(QWIDGETSIZE_MAX)


class _Grip(QtWidgets.QWidget):
    """Thin drag handle on the panel edge."""

    def __init__(self, panel):
        super().__init__(panel)
        self.setObjectName("side_grip")
        self.setFixedWidth(5)
        self.setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground, True)
        self._panel = panel
        self._origin = None

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._origin = (event.globalPosition().x(), self._panel.width())

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            x0, w0 = self._origin
            self._panel.set_panel_width(w0 + event.globalPosition().x() - x0, store=False)

    def mouseReleaseEvent(self, _event):
        if self._origin is not None:
            self._origin = None
            self._panel.set_panel_width(self._panel.width(), store=True)


class SidePanel(QtWidgets.QFrame):
    """A column of collapsible sections that folds into an icon rail (Ctrl+B)."""
    collapsedChanged = QtCore.Signal(bool)
    RAIL = 54
    MIN_W, MAX_W = 248, 460

    def __init__(self, key, title, icons, settings=None, motion=None, width=308, parent=None):
        super().__init__(parent)
        self.setObjectName("side_panel")
        self.key, self.icons = key, icons
        self.motion = motion or (lambda: True)
        self._settings = settings
        self._sections = {}
        self._width = int(min(self.MAX_W, max(self.MIN_W, self._load("width", width, int))))
        self._collapsed = bool(self._load("collapsed", False, bool))
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self._stack = QtWidgets.QStackedWidget()
        outer.addWidget(self._stack, 1)
        self._grip = _Grip(self)
        outer.addWidget(self._grip)

        full = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(full)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        head = QtWidgets.QWidget()
        head.setObjectName("side_panel_head")
        head_row = QtWidgets.QHBoxLayout(head)
        head_row.setContentsMargins(16, 10, 8, 10)
        self.title_label = QtWidgets.QLabel(title)
        self.title_label.setObjectName("side_panel_title")
        self.collapse_button = self._icon_button("panel-close", "收起收纳栏（Ctrl+B）")
        self.collapse_button.clicked.connect(lambda _checked=False: self.set_collapsed(True))
        head_row.addWidget(self.title_label)
        head_row.addStretch(1)
        head_row.addWidget(self.collapse_button)
        column.addWidget(head)
        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setObjectName("side_scroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QtWidgets.QWidget()
        content.setObjectName("side_panel_content")
        self._content = QtWidgets.QVBoxLayout(content)
        self._content.setContentsMargins(0, 0, 0, 0)
        self._content.setSpacing(0)
        self._content.addStretch(1)
        self._scroll.setWidget(content)
        column.addWidget(self._scroll, 1)
        self._footer = QtWidgets.QWidget()
        self._footer.setObjectName("side_footer")
        self._footer_layout = QtWidgets.QVBoxLayout(self._footer)
        self._footer_layout.setContentsMargins(16, 12, 16, 14)
        self._footer_layout.setSpacing(8)
        self._footer.hide()
        column.addWidget(self._footer)
        self._stack.addWidget(full)

        rail = QtWidgets.QWidget()
        rail.setObjectName("side_rail")
        self._rail = QtWidgets.QVBoxLayout(rail)
        self._rail.setContentsMargins(6, 10, 6, 10)
        self._rail.setSpacing(6)
        self.expand_button = self._icon_button("panel-open", "展开收纳栏（Ctrl+B）")
        self.expand_button.clicked.connect(lambda _checked=False: self.set_collapsed(False))
        self._rail.addWidget(self.expand_button, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        separator = QtWidgets.QFrame()
        separator.setObjectName("side_rail_sep")
        separator.setFixedHeight(1)
        self._rail.addWidget(separator)
        self._rail.addStretch(1)
        self._stack.addWidget(rail)
        self._fold = fx.animation(self, "panel", self._fold_step, self._fold_done)
        self._fold_from = self._fold_to = self.width()
        self._apply_collapsed(emit=False)

    # ---- settings -------------------------------------------------------
    def _load(self, name, default, kind):
        if self._settings is None:
            return default
        try:
            return self._settings.value(f"panels/{self.key}/{name}", default, type=kind)
        except (TypeError, ValueError):
            return default

    def _store(self, name, value):
        if self._settings is not None:
            self._settings.setValue(f"panels/{self.key}/{name}", value)

    def _icon_button(self, icon, tip):
        button = QtWidgets.QToolButton()
        button.setObjectName("side_icon_button")
        button.setToolTip(tip)
        button.setAutoRaise(True)
        button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.icons.bind(button, icon, 18, "muted", active_role="primary")
        return button

    # ---- sections -------------------------------------------------------
    def add_section(self, key, title, icon, body, *, expanded=True, badge=None, level="idle"):
        section = Section(self, key, title, icon, body, bool(self._load(f"sections/{key}", expanded, bool)))
        section.toggled.connect(lambda value, k=key: self._store(f"sections/{k}", value))
        self._content.insertWidget(self._content.count() - 1, section)
        self._sections[key] = section
        button = QtWidgets.QToolButton()
        button.setObjectName("side_rail_button")
        button.setToolTip(title)
        button.setAutoRaise(True)
        button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.icons.bind(button, icon, 20, "muted", active_role="primary")
        button.clicked.connect(lambda _checked=False, k=key: self.reveal(k))
        fx.InkLayer(button, self.icons.colors, self.motion, radius=8.0)
        self._rail.insertWidget(self._rail.count() - 1, button, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        section.rail_button = button
        if badge:
            section.set_badge(badge, level)
        return section

    def section(self, key):
        return self._sections.get(key)

    def sections(self):
        return list(self._sections.values())

    def set_footer(self, widget):
        self._footer_layout.addWidget(widget)
        self._footer.show()

    def reveal(self, key):
        """Unfold the panel and the section ``key`` and scroll it into view."""
        section = self._sections.get(key)
        if section is None:
            return False
        self.set_collapsed(False)
        section.set_expanded(True, animate=False)
        QtCore.QTimer.singleShot(0, lambda s=section: self._scroll.ensureWidgetVisible(s, 0, 12))
        return True

    # ---- collapse / width ----------------------------------------------
    def is_collapsed(self):
        return self._collapsed

    def set_collapsed(self, value):
        value = bool(value)
        if value != self._collapsed:
            self._collapsed = value
            self._store("collapsed", value)
            self._apply_collapsed(emit=True)

    def toggle(self):
        self.set_collapsed(not self._collapsed)

    def set_panel_width(self, width, store=True):
        self._width = int(min(self.MAX_W, max(self.MIN_W, width)))
        if not self._collapsed:
            self.setFixedWidth(self._width)
        if store:
            self._store("width", self._width)

    def reset(self):
        self.set_collapsed(False)
        self.set_panel_width(308)
        for section in self._sections.values():
            section.set_expanded(True, animate=False)

    def _apply_collapsed(self, emit):
        self._stack.setCurrentIndex(1 if self._collapsed else 0)
        self._grip.setVisible(not self._collapsed)
        target = self.RAIL if self._collapsed else self._width
        self._fold.stop()
        if emit and self.motion() and self.isVisible() and self.width() != target:
            # drawer motion: the content is clipped while the edge travels
            self._fold_from, self._fold_to = self.width(), target
            self._fold.start()
        else:
            self.setFixedWidth(target)
        if emit:
            self.collapsedChanged.emit(self._collapsed)

    def _fold_step(self, k):
        self.setFixedWidth(int(round(self._fold_from + (self._fold_to - self._fold_from) * k)))

    def _fold_done(self):
        self.setFixedWidth(self.RAIL if self._collapsed else self._width)


# ---------------------------------------------------------------------------
# Toast: one short message with an optional action, bottom-right of a host
# ---------------------------------------------------------------------------
class Toast(QtWidgets.QFrame):
    def __init__(self, host, icons, motion=None):
        super().__init__(host)
        self.setObjectName("shell_toast")
        self._motion = motion or (lambda: True)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground, True)
        self._icons = icons
        self._callback = None
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(16, 10, 10, 10)
        row.setSpacing(12)
        self.icon = QtWidgets.QLabel()
        self.text = QtWidgets.QLabel()
        self.text.setObjectName("toast_text")
        self.text.setWordWrap(True)
        self.action = QtWidgets.QPushButton()
        self.action.setObjectName("toast_action")
        self.action.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.action.clicked.connect(self._run)
        self.close_button = QtWidgets.QToolButton()
        self.close_button.setObjectName("toast_close")
        self.close_button.setAutoRaise(True)
        self.close_button.setToolTip("关闭")
        self.close_button.clicked.connect(lambda _checked=False: self.dismiss())
        icons.bind(self.close_button, "close", 14, "toast_ink")
        row.addWidget(self.icon)
        row.addWidget(self.text, 1)
        row.addWidget(self.action)
        row.addWidget(self.close_button)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)
        host.installEventFilter(self)
        self._anim = None
        self.hide()

    def dismiss(self):
        self._timer.stop()
        self._anim = fx.fade_out(self, self._motion)

    def show_message(self, text, icon="info", action=None, callback=None, seconds=9):
        self.text.setText(text)
        self._icons.bind(self.icon, icon, 18, "toast_ink")
        self._callback = callback
        self.action.setVisible(bool(action and callback))
        self.action.setText(action or "")
        self.setMaximumWidth(min(560, max(320, self.parentWidget().width() - 40)))
        self.adjustSize()
        self._place()
        was_visible = self.isVisible()
        self.raise_()
        if was_visible:
            self.show()
        else:
            self._anim = fx.fade_in(self, self._motion)
        self._timer.start(int(seconds * 1000))

    def _run(self):
        callback, self._callback = self._callback, None
        self.dismiss()
        if callback is not None:
            callback()

    def _place(self):
        host = self.parentWidget()
        self.move(max(12, host.width() - self.width() - 22), max(12, host.height() - self.height() - 18))

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QtCore.QEvent.Type.Resize and self.isVisible():
            self._place()
        return False
