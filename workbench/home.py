"""The workbench home: hero card with the work pipeline, stage cards, device panel, modules.

Everything here is built from what modules report through the contract (stages,
summary, shortcuts); the page knows no module by name.
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from . import art
from . import motion as fx
from .kit import flags, render_svg, repolish, sans_font, serif_font

Qt = QtCore.Qt
_ALIGN_LEFT_TOP_WRAP = flags(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignTop, Qt.TextFlag.TextWordWrap)
_CENTER = flags(Qt.AlignmentFlag.AlignCenter)


def _alpha(color, alpha):
    c = QtGui.QColor(color)
    c.setAlpha(int(alpha))
    return c


def pipeline_colors(t):
    return {"road": t["road"], "road_alpha": t["road_alpha"], "dash": t["dash"], "dash_alpha": t["dash_alpha"],
            "lit": t["hero_gold"], "node_fill": t["node_fill"], "ring": t["hero_ink"], "ring_done": t["hero_gold"],
            "icon": t["hero_ink"], "icon_muted": t["hero_muted"], "badge_ink": t["hero_bottom"]}


def device_colors(t):
    return {"disc": t["disc"], "ring": t["primary"], "glyph": t["primary"], "accent": t["primary"],
            "good": t["success"], "bad": t["error"]}


class HeroCard(QtWidgets.QWidget):
    """Dark ink-teal card: emblem, title and the clickable road of stages."""
    stageActivated = QtCore.Signal(int)
    MARGIN = (8, 4, 8, 14)

    def __init__(self, motion=None, parent=None):
        super().__init__(parent)
        self.setObjectName("hero_card")
        self._motion = motion or (lambda: True)
        self._hover_k, self._hover_from, self._hover_to, self._ring = 0.0, 0.0, 0.0, -1
        self._hover_anim = fx.animation(self, "node_hover", self._hover_step)
        self._lit_known = None              # segments lit when last painted
        self._drawing = {}                  # segment index -> draw-on progress 0..1
        self._draw_anim = fx.animation(self, "road_draw", self._draw_step, self._draw_done)
        self.setMinimumSize(300, 600)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._brand, self._stages, self._colors = {}, [], {}
        self._emblem = QtGui.QImage()
        self._road_key, self._road = None, None
        self._hits = []
        self._hover = -1
        self._focus = 0

    def set_content(self, brand, emblem, stages, colors):
        self._brand = dict(brand or {})
        self._emblem = emblem if emblem is not None else QtGui.QImage()
        self._stages = [dict(s) for s in stages]
        self._colors = dict(colors)
        lit = [s.get("state") == "done" for s in self._stages[:-1]]
        if self._lit_known is not None and len(lit) == len(self._lit_known):
            fresh = [i for i, (now, before) in enumerate(zip(lit, self._lit_known)) if now and not before]
            if fresh and self._motion():
                # a stage just produced something the next can use: its road draws itself in gold
                self._drawing.update({i: 0.0 for i in fresh})
                self._draw_anim.stop()
                self._draw_anim.start()
        self._lit_known = lit
        self._focus = min(self._focus, max(0, len(self._stages) - 1))
        self.setAccessibleName("工作流程")
        self.setAccessibleDescription("；".join(f"{i + 1} {s.get('title', '')}：{s.get('headline', '')}"
                                               for i, s in enumerate(self._stages)))
        self.update()

    def _card(self):
        left, top, right, bottom = self.MARGIN
        return QtCore.QRectF(self.rect()).adjusted(left, top, -right, -bottom)

    def paintEvent(self, _event):
        c = self._colors
        if not c:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)
        card, radius = self._card(), 20.0
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(6, 0, -1):                       # soft, low shadow
            p.setBrush(QtGui.QColor(0, 0, 0, 6 + 3 * (6 - k)))
            p.drawRoundedRect(card.adjusted(-k * 0.5, k * 1.1, k * 0.5, k * 1.5), radius + k, radius + k)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(card, radius, radius)
        fill = QtGui.QLinearGradient(card.topLeft(), card.bottomRight())
        fill.setColorAt(0.0, QtGui.QColor(c["hero_top"]))
        fill.setColorAt(1.0, QtGui.QColor(c["hero_bottom"]))
        p.fillPath(shape, fill)
        glow = QtGui.QRadialGradient(card.center().x(), card.top() + card.height() * 0.15, card.width() * 0.8)
        glow.setColorAt(0.0, _alpha(c["hero_glow"], 120))
        glow.setColorAt(1.0, _alpha(c["hero_glow"], 0))
        p.save()
        p.setClipPath(shape)
        p.fillRect(card, glow)
        p.restore()
        p.setPen(QtGui.QPen(_alpha(c["hero_gold"], 70), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

        ink, muted = QtGui.QColor(c["hero_ink"]), QtGui.QColor(c["hero_muted"])
        x0, inner = card.left() + 26, card.width() - 52
        y = card.top() + 22
        side = min(card.width() * 0.36, 128.0)
        if not self._emblem.isNull():
            p.drawImage(QtCore.QRectF(card.center().x() - side / 2, y, side, side), self._emblem)
        y += side + 6
        p.setFont(serif_font(13, True, 4.0))
        p.setPen(_alpha(ink, 215))
        p.drawText(QtCore.QRectF(card.left(), y, card.width(), 20), _CENTER, self._brand.get("wordmark", ""))
        y += 34
        title_px = max(26.0, min(38.0, card.width() * 0.10))
        p.setFont(serif_font(title_px, True, 2.0))
        p.setPen(ink)
        p.drawText(QtCore.QRectF(x0, y, inner, title_px * 1.4), _ALIGN_LEFT_TOP_WRAP, self._brand.get("hero_title", ""))
        y += title_px * 1.4 + 2
        p.setFont(sans_font(14))
        p.setPen(muted)
        subtitle = self._brand.get("hero_subtitle", "")
        bound = p.boundingRect(QtCore.QRectF(x0, y, inner, 200), _ALIGN_LEFT_TOP_WRAP, subtitle)
        p.drawText(QtCore.QRectF(x0, y, inner, 200), _ALIGN_LEFT_TOP_WRAP, subtitle)
        y += bound.height() + 18
        self._paint_pipeline(p, QtCore.QRectF(card.left() + 6, y, card.width() - 12, card.bottom() - y - 16))
        p.end()

    def _paint_pipeline(self, p, area):
        self._hits = []
        n = len(self._stages)
        if not n or area.height() < 140:
            return
        c = self._colors
        layout = art.pipeline_layout(area.width(), area.height(), n)
        dpr = self.devicePixelRatioF()
        lit = [(s.get("state") == "done") and i not in self._drawing for i, s in enumerate(self._stages[:-1])]
        key = (int(area.width()), int(area.height()), c.get("mode"), round(dpr, 2),
               tuple((s.get("icon"), s.get("state")) for s in self._stages), tuple(lit))
        if key != self._road_key:
            svg = art.pipeline_svg(layout, self._stages, pipeline_colors(c), lit=lit)
            self._road = render_svg(svg, int(area.width()), int(area.height()), dpr)
            self._road_key = key
        p.drawPixmap(area.topLeft(), self._road)
        ink, muted, gold = QtGui.QColor(c["hero_ink"]), QtGui.QColor(c["hero_muted"]), QtGui.QColor(c["hero_gold"])
        for index, progress in self._drawing.items():
            if index < len(layout["segments"]) and progress > 0:
                points = art.segment_points(layout["segments"][index], progress)
                path = QtGui.QPainterPath(QtCore.QPointF(area.left() + points[0][0], area.top() + points[0][1]))
                for x, y in points[1:]:
                    path.lineTo(area.left() + x, area.top() + y)
                pen = QtGui.QPen(gold, 2.2)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setDashPattern([7 / 2.2, 8 / 2.2])
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
                hx, hy = points[-1]
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_alpha(c["hero_gold"], 230))
                p.drawEllipse(QtCore.QPointF(area.left() + hx, area.top() + hy), 3.2, 3.2)
        for i, (stage, node) in enumerate(zip(self._stages, layout["nodes"])):
            cx, cy, r = area.left() + node["x"], area.top() + node["y"], node["r"]
            if i == self._ring and self._hover_k > 0.01:
                # hover ring eases out from the node (Material state change, gold ink)
                p.setPen(QtGui.QPen(_alpha(c["hero_gold"], 255 * self._hover_k), 1.6))
                p.setBrush(_alpha(c["hero_gold"], 22 * self._hover_k))
                grow = r + 2 + 6 * self._hover_k
                p.drawEllipse(QtCore.QPointF(cx, cy), grow, grow)
            if self.hasFocus() and i == self._focus and i != self._hover:
                pen = QtGui.QPen(ink, 1.6)
                pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QtCore.QPointF(cx, cy), r + 8, r + 8)
            lx, ly, lw, _lh = node["label"]
            block_w = min(lw, 214.0)
            bx = area.left() + lx + (max(0.0, lw - block_w) if node["side"] == "left" else 0.0)
            by = area.top() + ly
            done = stage.get("state") in ("done", "active")
            p.setFont(serif_font(30, True))
            p.setPen(gold if done else ink)
            p.drawText(QtCore.QRectF(bx, by - 2, 30, 40), flags(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignTop),
                       str(i + 1))
            tx, tw = bx + 34, block_w - 34
            p.setFont(sans_font(16, True))
            p.setPen(ink)
            p.drawText(QtCore.QRectF(tx, by + 4, tw, 24), _ALIGN_LEFT_TOP_WRAP, stage.get("title", ""))
            p.setFont(sans_font(12))
            p.setPen(muted)
            desc_rect = QtCore.QRectF(tx, by + 30, tw, 60)
            desc_h = p.boundingRect(desc_rect, _ALIGN_LEFT_TOP_WRAP, stage.get("desc", "")).height()
            p.drawText(desc_rect, _ALIGN_LEFT_TOP_WRAP, stage.get("desc", ""))
            headline = stage.get("headline", "")
            if headline:
                p.setFont(sans_font(12, True))
                p.setPen(gold if done else _alpha(ink, 190))
                p.drawText(QtCore.QRectF(tx, by + 34 + desc_h, tw, 20), _ALIGN_LEFT_TOP_WRAP, headline)
            hit = QtCore.QRectF(cx - r - 8, cy - r - 8, 2 * r + 16, 2 * r + 16)
            self._hits.append(hit.united(QtCore.QRectF(bx, by, block_w, 60 + desc_h)))

    def _hover_step(self, k):
        self._hover_k = self._hover_from + (self._hover_to - self._hover_from) * k
        self.update()

    def _set_hover(self, index):
        self._hover = index
        if index >= 0:
            self._ring = index
        self._hover_anim.stop()
        self._hover_from, self._hover_to = self._hover_k, (1.0 if index >= 0 else 0.0)
        if self._motion():
            self._hover_anim.start()
        else:
            self._hover_step(1.0)

    def _draw_step(self, k):
        for index in self._drawing:
            self._drawing[index] = k
        self.update()

    def _draw_done(self):
        self._drawing = {}
        self.update()

    def node_center(self, index):
        """Centre of stage ``index`` in this widget (origin of the page reveal)."""
        if 0 <= index < len(self._hits):
            return self._hits[index].center()
        return QtCore.QPointF(self.rect().center())

    def _hit(self, pos):
        return next((i for i, rect in enumerate(self._hits) if rect.contains(pos)), -1)

    def mouseMoveEvent(self, event):
        index = self._hit(event.position())
        if index != self._hover:
            self._set_hover(index)
            self.setCursor(Qt.CursorShape.PointingHandCursor if index >= 0 else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover != -1:
            self._set_hover(-1)
            self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        index = self._hit(event.position()) if event.button() == Qt.MouseButton.LeftButton else -1
        if index >= 0:
            self._focus = index
            self.stageActivated.emit(index)
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event):
        n, key = len(self._stages), event.key()
        if n and key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self._focus = (self._focus - 1) % n
            self.update()
        elif n and key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self._focus = (self._focus + 1) % n
            self.update()
        elif n and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.stageActivated.emit(self._focus)
        else:
            super().keyPressEvent(event)


class StatCard(QtWidgets.QPushButton):
    """One stage as a card: icon tile, tag, title, big number and a caption link."""
    linkClicked = QtCore.Signal()

    def __init__(self, icons, motion=None, parent=None):
        super().__init__(parent)
        self._icons, self._icon_name, self._link_icon = icons, None, None
        motion = motion or (lambda: True)
        self.setObjectName("stat_card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(156)
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(20, 18, 20, 14)
        column.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        self.icon = QtWidgets.QLabel()
        self.icon.setObjectName("stat_icon")
        self.icon.setFixedSize(40, 40)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tag = QtWidgets.QLabel()
        self.tag.setObjectName("stat_tag")
        top.addWidget(self.icon)
        top.addStretch(1)
        top.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignTop)
        column.addLayout(top)
        column.addSpacing(10)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("stat_title")
        column.addWidget(self.title)
        value_row = QtWidgets.QHBoxLayout()
        value_row.setSpacing(6)
        self.value = QtWidgets.QLabel("—")
        self.value.setObjectName("stat_value")
        self.unit = QtWidgets.QLabel()
        self.unit.setObjectName("stat_unit")
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBottom)
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBottom)
        value_row.addStretch(1)
        column.addLayout(value_row)
        column.addStretch(1)
        self.link = QtWidgets.QToolButton()
        self.link.setObjectName("stat_link")
        self.link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.link.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.link.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.link.clicked.connect(lambda _checked=False: self.linkClicked.emit())
        column.addWidget(self.link, 0, Qt.AlignmentFlag.AlignLeft)
        for label in (self.icon, self.tag, self.title, self.value, self.unit):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.counter = fx.CountUp(self.value, motion)
        self.ink = fx.InkLayer(self, icons.colors, motion, radius=14.0)

    def set_stage(self, stage):
        metric = stage.get("metric") or {}
        icon = stage.get("icon", "dot")
        if icon != self._icon_name:
            self._icon_name = icon
            self._icons.bind(self.icon, icon, 22, "tile_fg")
        self.tag.setText(str(metric.get("tag", "")))
        self.tag.setVisible(bool(metric.get("tag")))
        self.title.setText(stage.get("title", ""))
        self.counter.set_value(metric.get("value"))
        self.unit.setText(str(metric.get("unit", "")))
        caption = str(metric.get("caption", ""))
        self.link.setText(caption)
        self.link.setVisible(bool(caption))
        wants_icon = bool(metric.get("action"))
        if wants_icon != self._link_icon:
            self._link_icon = wants_icon
            if wants_icon:
                self._icons.bind(self.link, "arrow-right", 14, "muted", active_role="primary")
            else:
                self._icons.unbind(self.link)
        self.setToolTip(stage.get("headline", ""))
        self.setAccessibleName(f"{stage.get('title', '')}：{self.value.text()}{self.unit.text()}")


class DeviceGlyph(QtWidgets.QWidget):
    """SVG glyph of the brush link, with radar rings while scanning."""
    SIZE = 132

    def __init__(self, motion, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self._motion = motion
        self._state, self._colors = "idle", {}
        self._pix_key, self._pix = None, None
        self._old_pix, self._blend = None, 1.0
        self._crossfade = fx.animation(self, "crossfade", self._blend_step, self._blend_done)
        self._phase = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(42)
        self._timer.timeout.connect(self._tick)

    def set_state(self, state, colors):
        if state != self._state and self._pix is not None and self._motion() and self.isVisible():
            self._old_pix, self._blend = self._pix, 0.0     # crossfade, never a hard cut
            self._crossfade.stop()
            self._crossfade.start()
        self._state, self._colors = state, dict(colors)
        self._sync()
        self.update()

    def _blend_step(self, k):
        self._blend = k
        self.update()

    def _blend_done(self):
        self._old_pix, self._blend = None, 1.0
        self.update()

    def _sync(self):
        run = self._state == "scanning" and self._motion() and self.isVisible()
        if run and not self._timer.isActive():
            self._timer.start()
        elif not run and self._timer.isActive():
            self._timer.stop()
            self._phase = 0.0

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._sync()

    def _tick(self):
        self._phase = (self._phase + 0.02) % 1.0
        self.update()

    def paintEvent(self, _event):
        if not self._colors:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        size = float(self.SIZE)
        if self._timer.isActive():
            p.setBrush(Qt.BrushStyle.NoBrush)
            for k in range(2):
                t = (self._phase + k * 0.5) % 1.0
                p.setPen(QtGui.QPen(_alpha(self._colors["primary"], 150 * (1 - t)), 1.6))
                radius = size * 0.40 + t * size * 0.09
                p.drawEllipse(QtCore.QPointF(size / 2, size / 2), radius, radius)
        dpr = self.devicePixelRatioF()
        key = (self._state, self._colors.get("mode"), round(dpr, 2))
        if key != self._pix_key:
            self._pix = render_svg(art.device_svg(self._state, device_colors(self._colors), self.SIZE),
                                   self.SIZE, self.SIZE, dpr)
            self._pix_key = key
        if self._old_pix is not None and self._blend < 1.0:
            p.setOpacity(1.0 - self._blend)
            p.drawPixmap(0, 0, self._old_pix)
            p.setOpacity(self._blend)
        p.drawPixmap(0, 0, self._pix)
        p.end()


class DevicePanel(QtWidgets.QWidget):
    """Centred device state with its next action, as in the reference design."""
    actionRequested = QtCore.Signal(str)

    def __init__(self, icons, motion, parent=None):
        super().__init__(parent)
        self.setObjectName("device_panel")
        self._icons = icons
        self._actions = ("", "")
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(24, 8, 24, 8)
        column.setSpacing(10)
        column.addStretch(1)
        self.glyph = DeviceGlyph(motion)
        column.addWidget(self.glyph, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("device_title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setWordWrap(True)
        column.addWidget(self.title)
        self.desc = QtWidgets.QLabel()
        self.desc.setObjectName("device_desc")
        self.desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc.setWordWrap(True)
        self.desc.setMaximumWidth(470)
        column.addWidget(self.desc, 0, Qt.AlignmentFlag.AlignHCenter)
        chips = QtWidgets.QHBoxLayout()
        chips.setSpacing(6)
        chips.addStretch(1)
        self.chips = []
        for _ in range(4):
            chip = QtWidgets.QLabel()
            chip.setObjectName("device_chip")
            chip.hide()
            chips.addWidget(chip)
            self.chips.append(chip)
        chips.addStretch(1)
        column.addLayout(chips)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.primary = QtWidgets.QPushButton()
        self.primary.setObjectName("pill_primary")
        self.secondary = QtWidgets.QPushButton()
        self.secondary.setObjectName("pill_secondary")
        for index, button in enumerate((self.primary, self.secondary)):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, i=index: self._emit(i))
            buttons.addWidget(button)
        buttons.addStretch(1)
        column.addSpacing(4)
        column.addLayout(buttons)
        column.addStretch(1)

    def _emit(self, index):
        action = self._actions[index]
        if action:
            self.actionRequested.emit(action)

    def set_device(self, device, colors):
        device = device or {"state": "off", "title": "暂无设备模块",
                            "desc": "采集模块载入后，这里会显示毛笔的连接状态。"}
        self.glyph.set_state(device.get("state", "idle"), colors)
        self.title.setText(device.get("title", ""))
        text = device.get("desc", "")
        self.desc.setText(text)
        # A word-wrapped QLabel reports only one line of sizeHint, so the stretchy
        # device column squeezes it and the wrapped status line is clipped. Reserve
        # the real wrapped height so the grey description is never cut off.
        if text:
            wrap_w = self.desc.maximumWidth()
            if wrap_w >= 10000:
                wrap_w = self.desc.width() or 470
            need = self.desc.heightForWidth(wrap_w)
            if need > 0:
                self.desc.setMinimumHeight(need)
        data = list(device.get("chips") or [])[:len(self.chips)]
        for index, chip in enumerate(self.chips):
            if index < len(data):
                text, level = data[index].get("text", ""), data[index].get("level", "idle")
                if chip.text() != text or chip.property("level") != level:
                    chip.setText(text)
                    chip.setProperty("level", level)
                    repolish(chip)
                chip.show()
            else:
                chip.hide()
        specs = (device.get("primary") or {}, device.get("secondary") or {})
        self._actions = tuple(spec.get("action", "") for spec in specs)
        for button, spec, role in ((self.primary, specs[0], "on_primary"), (self.secondary, specs[1], "text")):
            button.setVisible(bool(spec))
            if spec:
                button.setText(spec.get("label", ""))
                self._icons.bind(button, spec.get("icon", "search"), 16, role)


class ModuleTile(QtWidgets.QPushButton):
    def __init__(self, icons, spec, motion=None, parent=None):
        super().__init__(parent)
        self.spec = dict(spec)
        self.setObjectName("module_tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(70)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)
        icon = QtWidgets.QLabel()
        icon.setObjectName("module_icon")
        icon.setFixedSize(38, 38)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icons.bind(icon, spec.get("icon", "dot"), 20, "tile_fg")
        texts = QtWidgets.QVBoxLayout()
        texts.setSpacing(2)
        title = QtWidgets.QLabel(spec.get("title", ""))
        title.setObjectName("module_title")
        desc = QtWidgets.QLabel(spec.get("desc", ""))
        desc.setObjectName("module_desc")
        desc.setWordWrap(True)
        texts.addWidget(title)
        texts.addWidget(desc)
        arrow = QtWidgets.QLabel()
        icons.bind(arrow, "arrow-right", 16, "muted")
        row.addWidget(icon)
        row.addLayout(texts, 1)
        row.addWidget(arrow)
        for label in (icon, title, desc, arrow):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setToolTip(spec.get("desc", ""))
        self.setAccessibleName(spec.get("title", ""))
        self.ink = fx.InkLayer(self, icons.colors, motion or (lambda: True), radius=11.0)


class _Canvas(QtWidgets.QWidget):
    """Home background: one soft mountain range and a few stars, each rendered once per size and theme.

    The range stands on the top of the 其他模块 title (``anchors`` returns base y, summit x and
    summit y in canvas pixels) so the device disc hangs in front of its summit like a moon.
    Stars live above the range's crest only and have no net, so nothing here competes with the
    cards; neither layer has grain, tiling or hard edges.
    """

    def __init__(self, anchors=None):
        super().__init__()
        self.setObjectName("home_canvas")
        self._anchors = anchors
        self._colors, self._stars_key, self._stars = {}, None, None
        self._range_key, self._range = None, None

    def set_colors(self, colors):
        if colors.get("mode") != self._colors.get("mode"):
            self._stars_key = self._range_key = None
        self._colors = dict(colors)
        self.update()

    def _range_pixmap(self):
        w, h = max(1, self.width()), max(1, self.height())
        base, peak, top = self._anchors() if self._anchors else (h * 0.58, w * 0.76, h * 0.12)
        # quantised, so a window drag does not re-render at every pixel
        base, peak, top = (int(base) // 6 * 6, int(peak) // 12 * 12, int(top) // 6 * 6)
        key = (w // 16, h // 16, base, peak, top, self._colors.get("mode"))
        if key != self._range_key:
            c = self._colors
            svg = art.far_range_svg(w, h, {"range_far": c["range_far"], "range_near": c["range_near"],
                                           "range_alpha": c["range_alpha"]}, base_y=base, peak_x=peak, top_y=top)
            self._range = render_svg(svg, w, h, self.devicePixelRatioF())
            self._range_key = key
        return self._range

    def _star_pixmap(self):
        key = (self.width() // 80 + 1, self.height() // 80 + 1, self._colors.get("mode"))
        if key != self._stars_key:
            w, h = key[0] * 80, key[1] * 80
            c = self._colors
            svg = art.constellation_svg(w, h, {"line": c["line"], "star": c["star"], "star_alpha": c["star_alpha"]},
                                        lines=False, y_max=h * 0.45, keep=0.45)
            self._stars = render_svg(svg, w, h, self.devicePixelRatioF())
            self._stars_key = key
        return self._stars

    def paintEvent(self, _event):
        if not self._colors:
            return
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self._star_pixmap())
        p.drawPixmap(0, 0, self._range_pixmap())
        p.end()


class HomePage(QtWidgets.QScrollArea):
    stageActivated = QtCore.Signal(dict)
    metricActivated = QtCore.Signal(dict)
    shortcutActivated = QtCore.Signal(dict)
    deviceAction = QtCore.Signal(str)

    def __init__(self, icons, motion, parent=None):
        super().__init__(parent)
        self.setObjectName("home_scroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self._icons, self._motion = icons, motion
        self._stages, self._cards, self._tiles, self._tile_keys = [], [], [], None
        self.canvas = _Canvas(self._range_anchors)
        self.canvas.setMinimumSize(1060, 640)
        self.setWidget(self.canvas)
        row = QtWidgets.QHBoxLayout(self.canvas)
        row.setContentsMargins(26, 18, 26, 22)
        row.setSpacing(20)
        self.hero = HeroCard(motion)
        self.hero.setMaximumWidth(440)
        self.hero.stageActivated.connect(self._hero_clicked)
        row.addWidget(self.hero, 27)
        stats = QtWidgets.QWidget()
        stats.setMinimumWidth(232)
        stats.setMaximumWidth(330)
        self._stats = QtWidgets.QVBoxLayout(stats)
        self._stats.setContentsMargins(0, 6, 0, 14)
        self._stats.setSpacing(16)
        row.addWidget(stats, 19)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(10)
        self.device = DevicePanel(icons, motion)
        self.device.actionRequested.connect(self.deviceAction.emit)
        right.addWidget(self.device, 6)
        self.modules_title = QtWidgets.QLabel("其他模块")
        self.modules_title.setObjectName("hub_section_title")
        right.addWidget(self.modules_title)
        tiles = QtWidgets.QWidget()
        self._grid = QtWidgets.QGridLayout(tiles)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        right.addWidget(tiles, 4)
        row.addLayout(right, 50)

    def _range_anchors(self):
        """(base y, summit x, summit y) of the far range, from where the widgets actually are."""
        canvas = self.canvas
        pt = self.modules_title.mapTo(canvas, QtCore.QPoint(0, 0))
        base = pt.y() - 10 if self.modules_title.isVisible() else canvas.height() * 0.58
        dev = self.device.mapTo(canvas, QtCore.QPoint(0, 0))
        # right of the device text, over the empty part of the panel
        peak = dev.x() + self.device.width() * 0.80
        top = dev.y() + self.device.height() * 0.06
        return base, peak, top

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.canvas.update()

    def update_view(self, view, brand, emblem, colors):
        self._stages = list(view.get("stages") or [])
        self.canvas.set_colors(colors)
        self.hero.set_content(brand, emblem, self._stages, colors)
        while len(self._cards) < len(self._stages):
            index = len(self._cards)
            card = StatCard(self._icons, self._motion)
            card.clicked.connect(lambda _checked=False, i=index: self._card_clicked(i))
            card.linkClicked.connect(lambda i=index: self._link_clicked(i))
            self._stats.addWidget(card, 1)
            self._cards.append(card)
        for index, card in enumerate(self._cards):
            card.setVisible(index < len(self._stages))
            if index < len(self._stages):
                card.set_stage(self._stages[index])
        self.device.set_device(view.get("device"), colors)
        shortcuts = list(view.get("shortcuts") or [])
        keys = [(s.get("module"), s.get("key")) for s in shortcuts]
        if keys != self._tile_keys:
            self._tile_keys = keys
            for tile in self._tiles:
                self._grid.removeWidget(tile)
                tile.deleteLater()
            self._tiles = []
            for index, spec in enumerate(shortcuts):
                tile = ModuleTile(self._icons, spec, self._motion)
                tile.clicked.connect(lambda _checked=False, s=dict(spec), t=tile:
                                     self.shortcutActivated.emit(dict(s, _origin=_origin(t))))
                self._grid.addWidget(tile, index // 2, index % 2)
                self._tiles.append(tile)
            self.modules_title.setVisible(bool(shortcuts))

    def _hero_clicked(self, index):
        if 0 <= index < len(self._stages):
            point = self.hero.mapToGlobal(self.hero.node_center(index).toPoint())
            self.stageActivated.emit(dict(self._stages[index], _origin=(point.x(), point.y())))

    def _card_clicked(self, index):
        if 0 <= index < len(self._stages):
            self.stageActivated.emit(dict(self._stages[index], _origin=_origin(self._cards[index])))

    def _link_clicked(self, index):
        if 0 <= index < len(self._stages):
            stage = dict(self._stages[index], _origin=_origin(self._cards[index]))
            if (stage.get("metric") or {}).get("action"):
                self.metricActivated.emit(stage)
            else:
                self.stageActivated.emit(stage)


def _origin(widget):
    """Global point a page reveal grows from: the pointer if it is on ``widget``, else its centre."""
    cursor = QtGui.QCursor.pos()
    if widget.rect().contains(widget.mapFromGlobal(cursor)):
        return (cursor.x(), cursor.y())
    centre = widget.mapToGlobal(widget.rect().center())
    return (centre.x(), centre.y())
