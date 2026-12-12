"""Motion layer for the ink-stroke journey theme (山羊与黄貂, 水墨笔触).

Widgets here only *decorate*: none owns device state and each is safe to
remove.  Rules kept throughout:

* one orchestrated opening (``JourneySplash``); afterwards motion only answers
  the user (section change, click) or reports state (the journey chapter);
* ambient animation is confined to the header band and steps at 12 frames per
  second like a cut-out film, so it does not compete with the 16 ms
  acquisition tick;
* everything stops when the window is hidden or motion is switched off
  (header button, ``ui/motion`` setting, or ``EBRUSH_REDUCE_MOTION=1``); the
  header then shows the current chapter as a still picture.
"""
from __future__ import annotations

import math
import os
import random

from PySide6 import QtCore, QtGui, QtWidgets

import journey as J
import journey_stage as stage
import papercut_art as art
from material_theme import PALETTES, SERIF_FAMILIES


class _MotionState(QtCore.QObject):
    changed = QtCore.Signal()

    def __init__(self):
        super().__init__()
        self.mode = "dark"
        self.enabled = os.environ.get("EBRUSH_REDUCE_MOTION", "") not in ("1", "true", "yes")
        self.env_locked = not self.enabled

    def set_mode(self, mode):
        if mode in PALETTES and mode != self.mode:
            self.mode = mode
            self.changed.emit()

    def set_enabled(self, value):
        value = bool(value) and not self.env_locked
        if value != self.enabled:
            self.enabled = value
            self.changed.emit()


_STATE = None


def state():
    global _STATE
    if _STATE is None:
        _STATE = _MotionState()
    return _STATE


def serif_font(pixel_size, bold=True, spacing=0.0):
    font = QtGui.QFont()
    font.setFamilies(list(SERIF_FAMILIES))
    font.setPixelSize(int(pixel_size))
    font.setBold(bold)
    if spacing:
        font.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, spacing)
    return font


def _ease_out_cubic(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _span(t, start, end):
    """Normalised progress of ``t`` inside [start, end]."""
    return max(0.0, min(1.0, (t - start) / (end - start)))


# --------------------------------------------------------------------------
# Window ground: tiled stipple, painted from QMainWindow.paintEvent
# --------------------------------------------------------------------------
class JourneyBackdrop:
    """Window ground.  Standalone it keeps the tiled stipple; hosted by the workbench it is
    a plain gradient, because the home page paints its own single mountain range and a
    second, unrelated pattern under it read as noise (hard bands every 220 px, uneven grey
    at fractional display scaling, and grain showing through the cards)."""

    CELL = 220

    def __init__(self, plain=False):
        self._tiles = {}
        self.plain = bool(plain)

    def _tile(self, mode):
        if mode not in self._tiles:
            self._tiles[mode] = art.stipple_ground(2 * self.CELL, 2 * self.CELL, mode,
                                                   cell=self.CELL, strength=0.5)
        return self._tiles[mode]

    def paint(self, widget, painter=None):
        own = painter is None
        if own:
            painter = QtGui.QPainter(widget)
        mode = state().mode
        c = PALETTES[mode]
        rect = widget.rect()
        grad = QtGui.QLinearGradient(0, 0, 0, rect.height())
        grad.setColorAt(0.0, art.qcolor(c["sky_top"]))
        grad.setColorAt(0.45, art.qcolor(c["surface"]))
        grad.setColorAt(1.0, art.qcolor(c["sky_bottom"]))
        painter.fillRect(rect, grad)
        if not self.plain:
            painter.drawTiledPixmap(rect, self._tile(mode), QtCore.QPoint(60, 40))
        if own:
            painter.end()


# --------------------------------------------------------------------------
# Header: the goat and the marten on their journey.  The chapter comes from
# journey.JourneyDirector (real link / quality / recording state).
# --------------------------------------------------------------------------
class JourneyHeader(QtWidgets.QWidget):
    HEIGHT = 92
    FRAME_MS = 1000 // stage.FPS

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("studio_header")
        self.setFixedHeight(self.HEIGHT)
        self._clock = QtCore.QElapsedTimer()
        self._clock.start()
        self._stage = stage.JourneyStage()
        self._stage.set_view(J.JourneyView(J.REST, 0.0, None), 0.0)
        self._last_frame = -1
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(QtCore.Qt.CoarseTimer)
        self._timer.setInterval(self.FRAME_MS)
        self._timer.timeout.connect(self._advance)
        self.setToolTip(self.scene_tooltip())
        state().changed.connect(self._state_changed)

    # ---- public hooks -------------------------------------------------
    def now(self):
        """Stage clock in seconds (the same clock the views are stamped with)."""
        return self._clock.elapsed() / 1000.0

    def set_view(self, view):
        """Show a :class:`journey.JourneyView`.  Cheap; call as often as you like."""
        if view is None:
            return
        old = self._stage.view
        self._stage.set_view(view, self.now())
        if old is None or old.chapter != view.chapter or old.detail != view.detail:
            self.setToolTip(self.scene_tooltip())
            if not self._timer.isActive():
                self.update()          # reduced motion: repaint the still picture

    @property
    def view(self):
        return self._stage.view

    def scene_tooltip(self):
        view = self._stage.view
        return view.tooltip if view is not None else ""

    def nudge(self):
        """Kept for callers of the old header; the story only reports state."""
        self.update()

    # ---- lifecycle ----------------------------------------------------
    def _state_changed(self):
        self._sync_timer()
        self.update()

    def _sync_timer(self):
        run = state().enabled and self.isVisible() and not self.window().isMinimized()
        if run and not self._timer.isActive():
            self._timer.start()
        elif not run and self._timer.isActive():
            self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._sync_timer()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.WindowStateChange:
            self._sync_timer()

    def _advance(self):
        if self.window().isMinimized():
            return
        frame = stage.frame_of(self.now())
        if frame != self._last_frame:        # only repaint when the film advances a frame
            self._last_frame = frame
            self.update()

    def _free_span(self):
        """Horizontal gap between the brand block and the controls."""
        left, right = 0, self.width()
        for child in self.findChildren(QtWidgets.QWidget, options=QtCore.Qt.FindDirectChildrenOnly):
            if not child.isVisible():
                continue
            g = child.geometry()
            if g.center().x() < self.width() * 0.4:
                left = max(left, g.right())
            else:
                right = min(right, g.left())
        return left, right

    def paintEvent(self, _event):
        mode = state().mode
        w, h = self.width(), self.height()
        animate = bool(state().enabled)
        frame = stage.frame_of(self.now()) if animate else 0
        left, right = self._free_span()
        # One raster per animation frame: the strip is repainted more often than
        # its content changes (exposes, sibling updates, resizes), and a full
        # software paint of the papercut set is ~32 ms of GUI thread.
        key = (mode, w, h, frame, animate, id(self._stage.view),
               id(self._stage._prev_view), round(left, 1), round(right, 1))
        cache = getattr(self, "_raster", None)
        if cache is None or cache[0] != key:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            pm = QtGui.QPixmap(max(1, round(w * dpr)), max(1, round(h * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(QtCore.Qt.transparent)
            self._render(QtGui.QPainter(pm), mode, w, h, left, right)
            self._raster = (key, pm)
            cache = self._raster
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, cache[1])
        p.end()

    def _render(self, p, mode, w, h, left, right):
        c = PALETTES[mode]
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        clip = QtGui.QPainterPath()
        clip.addRoundedRect(QtCore.QRectF(0.5, 0.5, w - 1, h - 1), 6, 6)
        p.setClipPath(clip)
        sky = QtGui.QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0.0, art.qcolor(c["sky_top"]))
        sky.setColorAt(1.0, art.qcolor(c["sky_bottom"]))
        p.fillRect(QtCore.QRectF(0, 0, w, h), sky)

        rect = QtCore.QRectF(0, 0, w, h)
        if right - left >= 130:
            # the paper tag needs room; in a tight gap the lamp carries the chapter text
            self._stage.paint(p, rect, mode, self.now(), animate=state().enabled,
                              tag=right - left >= 330, focus=(left + 6, right - 6))
        p.setClipPath(clip)
        # Solid scrim under the brand and the controls, fading only in the last 30 px, so
        # tab and button text never sits on moving scenery.
        for edge, near_edge, far_edge in ((0.0, min(left + 4.0, w), min(left + 34.0, w)),
                                          (float(w), max(right - 4.0, 0.0), max(right - 34.0, 0.0))):
            solid = QtCore.QRectF(min(edge, near_edge), 0, abs(near_edge - edge), h)
            p.fillRect(solid, art.qcolor(c["sky_top"], 255))
            scrim = QtGui.QLinearGradient(near_edge, 0, far_edge, 0)
            scrim.setColorAt(0.0, art.qcolor(c["sky_top"], 255))
            scrim.setColorAt(1.0, art.qcolor(c["sky_top"], 0))
            p.fillRect(QtCore.QRectF(min(near_edge, far_edge), 0, abs(far_edge - near_edge), h), scrim)
        p.setClipping(False)
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(QtGui.QPen(art.qcolor(c["gold"], 110), 1))
        p.drawRoundedRect(QtCore.QRectF(0.5, 0.5, w - 1, h - 1), 6, 6)
        p.end()


# --------------------------------------------------------------------------
# Opening: hills laid down, the goat walks in and lies down, the marten curls
# up on its back, the goat looks up at the stars, the title is stamped.
# --------------------------------------------------------------------------
class JourneySplash(QtWidgets.QWidget):
    DURATION = stage.OpeningScene.DURATION
    FADE = 0.55
    finished = QtCore.Signal()

    def __init__(self, window, title="E·BRUSH STUDIO", subtitle="山羊与黄貂 · 一程采集"):
        super().__init__(window)
        self._title, self._subtitle = title, subtitle
        self._mode = state().mode
        self._scene = stage.OpeningScene()
        self._clock = QtCore.QElapsedTimer()
        self._offset = 0.0
        self._t = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(1000 // stage.FPS)
        self._timer.timeout.connect(self._tick)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setToolTip("点击或按任意键跳过")
        window.installEventFilter(self)
        self.setGeometry(window.rect())

    def start(self):
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        self._clock.start()
        self._timer.start()

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QtCore.QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def _tick(self):
        self._t = self._offset + self._clock.elapsed() / 1000.0
        if self._t >= self.DURATION:
            self._finish()
        else:
            self.update()

    def _finish(self):
        if not self._timer.isActive():
            return
        self._timer.stop()
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def mousePressEvent(self, _event):
        self._skip()

    def keyPressEvent(self, _event):
        self._skip()

    def _skip(self):
        # jump to the closing tableau and fade, instead of cutting hard
        fade_start = self.DURATION - self.FADE
        if self._t < fade_start:
            self._offset = fade_start
            self._clock.restart()

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        fade = 1.0 - _ease_in_out(_span(self._t, self.DURATION - self.FADE, self.DURATION))
        p.setOpacity(fade)
        # a skipped opening still shows the finished tableau while it fades
        t = self._t if self._offset == 0.0 else max(self._t, self.DURATION - 0.01)
        self._scene.paint(p, QtCore.QRectF(self.rect()), self._mode, t, self._title, self._subtitle)
        p.end()


# --------------------------------------------------------------------------
# Click answer: a few snips of gold paper fall where a button was pressed
# --------------------------------------------------------------------------
class _Snips(QtWidgets.QWidget):
    SIZE = 96

    def __init__(self, window, center):
        super().__init__(window)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.setGeometry(center.x() - self.SIZE // 2, center.y() - self.SIZE // 2, self.SIZE, self.SIZE)
        rng = random.Random(center.x() * 31 + center.y())
        self._bits = [(rng.uniform(0, 6.28), rng.uniform(0.55, 1.0), rng.uniform(2.0, 3.4), rng.uniform(0, 360))
                      for _ in range(7)]
        self._progress = 0.0
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(480)
        self._anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._step)
        self._anim.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self._anim.start()

    def _step(self, value):
        # paper moves in steps: snap progress to 12 frames per second
        stepped = round(float(value) * 6) / 6.0
        if stepped != self._progress:
            self._progress = stepped
            self.update()

    def paintEvent(self, _event):
        mode = state().mode
        p = QtGui.QPainter(self)
        mid = self.SIZE / 2
        k = self._progress
        fade = (1 - k) ** 1.2
        for ang, reach, size, spin in self._bits:
            r = (8 + 28 * k) * reach
            x = mid + math.cos(ang) * r
            y = mid + math.sin(ang) * r * 0.7 + 14 * k * k          # they flutter down
            p.setOpacity(fade)
            art.draw_seed(p, mode, x, y, size=size * 0.45, angle=spin + 140 * k)
        p.end()


class ClickBloom(QtCore.QObject):
    """Application event filter; add with ``ClickBloom.install(app)``."""
    _instance = None

    @classmethod
    def install(cls, app):
        if cls._instance is None:
            cls._instance = cls(app)
            app.installEventFilter(cls._instance)
        return cls._instance

    def eventFilter(self, obj, event):
        if (event.type() == QtCore.QEvent.MouseButtonRelease and state().enabled
                and isinstance(obj, QtWidgets.QAbstractButton) and obj.isEnabled()
                and obj.property("clickBloom") is not False
                and event.button() == QtCore.Qt.LeftButton and obj.rect().contains(event.position().toPoint())):
            window = obj.window()
            if window is not None and window.windowType() != QtCore.Qt.Popup:
                _Snips(window, obj.mapTo(window, event.position().toPoint()))
        return False


# --------------------------------------------------------------------------
# Section change: the workspace unrolls like a handscroll (展卷)
# --------------------------------------------------------------------------
class ScrollVeil(QtWidgets.QWidget):
    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self._progress = 1.0
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(460)
        self._anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._set_progress)
        self._anim.finished.connect(self.hide)
        host.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, event):
        if obj is self.parentWidget() and event.type() == QtCore.QEvent.Resize and self.isVisible():
            self.setGeometry(obj.rect())
        return False

    def play(self):
        if not state().enabled or not self.parentWidget().isVisible():
            return
        self.setGeometry(self.parentWidget().rect())
        self._progress = 0.0
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.start()

    def _set_progress(self, value):
        self._progress = float(value)
        self.update()

    def paintEvent(self, _event):
        c = PALETTES[state().mode]
        w, h = self.width(), self.height()
        p = QtGui.QPainter(self)
        front = self._progress * (w + 140) - 70
        veil = art.qcolor(c["surface"], 238 * (1 - self._progress * 0.35))
        soft = QtGui.QLinearGradient(front - 70, 0, front + 30, 0)
        soft.setColorAt(0.0, art.qcolor(c["surface"], 0))
        soft.setColorAt(1.0, veil)
        p.fillRect(QtCore.QRectF(front - 70, 0, 100, h), soft)
        if front + 30 < w:
            p.fillRect(QtCore.QRectF(front + 30, 0, w - front - 30, h), veil)
        glow = QtGui.QLinearGradient(front - 26, 0, front + 2, 0)
        glow.setColorAt(0.0, art.qcolor(c["gold"], 0))
        glow.setColorAt(1.0, art.qcolor(c["gold"], 120 * (1 - self._progress)))
        p.fillRect(QtCore.QRectF(front - 26, 0, 28, h), glow)
        p.setPen(QtGui.QPen(art.qcolor(c["gold"], 230 * (1 - self._progress ** 2)), 1.2))
        p.drawLine(QtCore.QPointF(front, 0), QtCore.QPointF(front, h))
        p.end()


# --------------------------------------------------------------------------
# Link lamp: a seal-like dot that breathes while data is flowing
# --------------------------------------------------------------------------
class SealLamp(QtWidgets.QWidget):
    LEVELS = {"good": "success", "warning": "warning", "off": "error", "idle": "muted"}

    def __init__(self, text="毛笔 · 检测中", parent=None):
        super().__init__(parent)
        self._text = text
        self._level = "idle"
        self._phase = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        state().changed.connect(self._sync)

    def set_state(self, level, text):
        if level not in self.LEVELS:
            level = "idle"
        if (level, text) != (self._level, self._text):
            self._level, self._text = level, text
            self.updateGeometry()
            self._sync()

    def _sync(self):
        run = state().enabled and self.isVisible() and self._level in ("good", "warning")
        if run and not self._timer.isActive():
            self._timer.start()
        elif not run and self._timer.isActive():
            self._timer.stop()
            self._phase = 0.0
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._sync()

    def _tick(self):
        self._phase = (self._phase + 0.05 * (0.55 if self._level == "good" else 1.3)) % 1.0
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        return QtCore.QSize(fm.horizontalAdvance(self._text) + 40, 30)

    def paintEvent(self, _event):
        c = PALETTES[state().mode]
        color = c[self.LEVELS[self._level]]
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        mid = QtCore.QPointF(13, self.height() / 2)
        if self._timer.isActive():
            k = self._phase
            p.setPen(QtGui.QPen(art.qcolor(color, 200 * (1 - k)), 1.2))
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawEllipse(mid, 4 + 7 * k, 4 + 7 * k)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(art.qcolor(color))
        p.drawEllipse(mid, 4, 4)
        p.setPen(art.qcolor(c["text"]))
        p.drawText(QtCore.QRectF(28, 0, self.width() - 28, self.height()),
                   QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, self._text)
        p.end()


# --------------------------------------------------------------------------
# Navigation marker: an ink stroke that slides under the current section
# --------------------------------------------------------------------------
class InkMarker(QtWidgets.QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setDuration(340)
        self._anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self.setGeometry)
        state().changed.connect(self.update)

    def move_under(self, button, animate=True):
        g = button.geometry()
        width = max(26, min(g.width() - 22, 64))
        target = QtCore.QRect(g.center().x() - width // 2, g.bottom() - 6, width, 6)
        self._anim.stop()
        if animate and state().enabled and self.isVisible() and self.geometry().isValid() and self.width() > 0:
            self._anim.setStartValue(self.geometry())
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self.setGeometry(target)
        self.show()
        self.raise_()

    def paintEvent(self, _event):
        c = PALETTES[state().mode]
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(art.qcolor(c["primary"]))
        p.drawPath(art.brush_stroke_path(self.width(), self.height()))
        p.end()
