"""Google-style detail motion for the shell, drawn in the ink / paper idiom.

* ``InkLayer``: Material state layer (hover 8 %, focus / pressed 10 %), a press
  ripple painted as an ink bloom (墨晕) with a soft edge, and a keyboard-only focus
  ring.  Its surface opts out of E-Brush's paper snips so a click answers once.
* ``PageReveal``: page change as an expanding ink circle from the click point
  (Material circular reveal), or from the side the page comes from for tabs and
  shortcuts.  No snapshots are taken, so OpenGL and WebEngine pages stay correct.
* ``CountUp``, ``fade_in`` / ``fade_out`` and easing helpers built on motion_tokens.

Everything is decoration: overlays never take mouse input, and with motion off
each change is applied at once (state layers still show, without fading).
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from . import motion_tokens as mt

Qt = QtCore.Qt


def easing(points):
    curve = QtCore.QEasingCurve(QtCore.QEasingCurve.Type.BezierSpline)
    x1, y1, x2, y2 = points
    curve.addCubicBezierSegment(QtCore.QPointF(x1, y1), QtCore.QPointF(x2, y2), QtCore.QPointF(1.0, 1.0))
    return curve


def animation(parent, token, on_value, on_done=None):
    """A float 0 -> 1 animation with the duration and easing of ``token``."""
    duration, curve = mt.TIMING[token]
    anim = QtCore.QVariantAnimation(parent)
    anim.setDuration(duration)
    anim.setEasingCurve(easing(curve))
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.valueChanged.connect(lambda value: on_value(float(value)))
    if on_done is not None:
        anim.finished.connect(on_done)
    return anim


def _color(hex_color, alpha):
    color = QtGui.QColor(hex_color)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


class _Tween(QtCore.QObject):
    """A value that eases towards a target (used for hover / focus levels)."""

    def __init__(self, parent, token, on_change, motion):
        super().__init__(parent)
        self.value = 0.0
        self._start = self._target = 0.0
        self._motion = motion
        self._on_change = on_change
        self._anim = animation(self, token, self._step)

    def to(self, target):
        target = float(target)
        if target == self._target and (self.value == target or self._anim.state() ==
                                       QtCore.QAbstractAnimation.State.Running):
            return
        self._anim.stop()
        self._start, self._target = self.value, target
        if not self._motion():
            self._step(1.0)
            return
        self._anim.start()

    def _step(self, k):
        self.value = self._start + (self._target - self._start) * k
        self._on_change()


class InkLayer(QtWidgets.QWidget):
    """State layer, ink ripple and focus ring painted above a host surface."""

    def __init__(self, host, colors, motion, radius=12.0, ripple=True, tint="primary"):
        super().__init__(host)
        self.setObjectName("ink_layer")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._host, self._colors, self._motion = host, colors, motion
        self.radius, self.ripple_enabled, self.tint = float(radius), bool(ripple), tint
        self.hover = _Tween(self, "hover", self.update, motion)
        self.focus = _Tween(self, "focus", self.update, motion)
        self.press = _Tween(self, "hover", self.update, motion)
        self._ripple_at = None
        self._ripple_r = self._ripple_alpha = 0.0
        self._grow = animation(self, "ripple_grow", self._grow_step)
        self._fade = animation(self, "ripple_fade", self._fade_step, self._fade_done)
        self._released = False
        host.setProperty("clickBloom", False)      # E-Brush paper snips skip this surface
        host.installEventFilter(self)
        self.setGeometry(host.rect())
        self.raise_()
        self.show()

    # ---- events ----------------------------------------------------------
    def eventFilter(self, obj, event):
        if obj is not self._host:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.Resize:
            self.setGeometry(self._host.rect())
        elif kind in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.ChildAdded):
            self.raise_()
        elif kind == QtCore.QEvent.Type.Enter:
            self.hover.to(1.0 if self._host.isEnabled() else 0.0)
        elif kind == QtCore.QEvent.Type.Leave:
            self.hover.to(0.0)
            self.release()
        elif kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self.press_at(event.position())
        elif kind == QtCore.QEvent.Type.MouseButtonRelease:
            self.release()
        elif kind == QtCore.QEvent.Type.FocusIn:
            keyboard = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                                          Qt.FocusReason.ShortcutFocusReason)
            self.focus.to(1.0 if keyboard else 0.0)      # focus-visible: keyboard only
        elif kind == QtCore.QEvent.Type.FocusOut:
            self.focus.to(0.0)
        elif kind == QtCore.QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return,
                                                                     Qt.Key.Key_Enter):
            self.press_at(QtCore.QPointF(self.rect().center()))
        elif kind == QtCore.QEvent.Type.KeyRelease and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return,
                                                                       Qt.Key.Key_Enter):
            self.release()
        return False

    def press_at(self, pos):
        self.press.to(1.0)
        if not self.ripple_enabled or not self._motion():
            return
        self._grow.stop()
        self._fade.stop()
        self._released = False
        self._ripple_at = QtCore.QPointF(pos)
        self._ripple_alpha = 1.0
        self._grow.start()

    def release(self):
        self.press.to(0.0)
        if self._ripple_at is None:
            return
        self._released = True
        if self._grow.state() != QtCore.QAbstractAnimation.State.Running:
            self._fade.start()

    def _grow_step(self, k):
        if self._ripple_at is None:
            return
        full = mt.ripple_radius(self.width(), self.height(), self._ripple_at.x(), self._ripple_at.y())
        self._ripple_r = full * (0.12 + 0.88 * k)
        if k >= 1.0 and self._released:
            self._fade.start()
        self.update()

    def _fade_step(self, k):
        self._ripple_alpha = 1.0 - k
        self.update()

    def _fade_done(self):
        self._ripple_at = None
        self.update()

    # ---- painting ------------------------------------------------------------
    def paintEvent(self, _event):
        colors = self._colors()
        ink = colors.get(self.tint) or colors.get("primary", "#1F5F5E")
        # While the bloom is on screen it carries the pressed level itself; the flat pressed
        # layer only shows when there is no bloom (motion off), so the two never stack.
        pressed = 0.0 if self._ripple_at is not None else self.press.value
        level = mt.state_alpha(self.hover.value, 0.0, pressed)
        if not (level or self._ripple_at is not None or self.focus.value):
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        shape = QtGui.QPainterPath()
        shape.addRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        p.setClipPath(shape)
        if level:
            p.fillRect(self.rect(), _color(ink, level))
        if self._ripple_at is not None and self._ripple_r > 0:
            peak = mt.RIPPLE_PEAK * self._ripple_alpha
            wash = QtGui.QRadialGradient(self._ripple_at, self._ripple_r)
            wash.setColorAt(0.0, _color(ink, peak))
            wash.setColorAt(mt.RIPPLE_EDGE, _color(ink, peak * 0.85))
            wash.setColorAt(0.92, _color(ink, peak * 0.35))   # the ink's soft, feathered rim
            wash.setColorAt(1.0, _color(ink, 0.0))
            p.fillRect(self.rect(), wash)
        p.setClipping(False)
        if self.focus.value > 0.01:
            pen = QtGui.QPen(_color(ink, 0.9 * self.focus.value), 2.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            inset = 2.0 + 2.0 * (1.0 - self.focus.value)       # the ring settles inward as it appears
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(inset, inset, -inset, -inset),
                              max(0.0, self.radius - inset + 1), max(0.0, self.radius - inset + 1))
        p.end()


class PageReveal(QtWidgets.QWidget):
    """Ink-circle reveal of the page underneath; transparent to input."""

    def __init__(self, host, colors, motion):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._colors, self._motion = colors, motion
        self._origin = QtCore.QPointF()
        self._radius = self._fade = 0.0
        self._full = 1.0
        self._grow = animation(self, "reveal", self._grow_step, self._grown)
        self._out = animation(self, "reveal_fade", self._fade_step, self.hide)
        self.hide()

    def play(self, target, origin=None, forward=True):
        """Cover ``target``'s area and open a circle from ``origin`` (target coordinates)."""
        if not self._motion() or not target.isVisible():
            return False
        self._grow.stop()
        self._out.stop()
        self.setGeometry(target.geometry())
        if origin is None:
            origin = QtCore.QPointF(*mt.reveal_origin(self.width(), self.height(), forward))
        self._origin = QtCore.QPointF(origin)
        self._full = mt.ripple_radius(self.width(), self.height(), self._origin.x(), self._origin.y()) + 24
        self._radius, self._fade = 0.0, 0.0
        self.show()
        self.raise_()
        self._grow.start()
        return True

    def _grow_step(self, k):
        self._radius = self._full * k
        self.update()

    def _grown(self):
        self._out.start()

    def _fade_step(self, k):
        self._fade = k
        self.update()

    def paintEvent(self, _event):
        c = self._colors()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        p.setOpacity(1.0 - self._fade)
        cover = QtGui.QPainterPath()
        cover.setFillRule(Qt.FillRule.OddEvenFill)
        cover.addRect(QtCore.QRectF(self.rect()))
        cover.addEllipse(self._origin, self._radius, self._radius)
        p.fillPath(cover, QtGui.QColor(c["surface"]))
        if self._radius > 1:
            rim = QtGui.QRadialGradient(self._origin, self._radius + 18)
            edge = self._radius / (self._radius + 18)
            rim.setColorAt(max(0.0, edge - 0.06), _color(c["primary"], 0.0))
            rim.setColorAt(edge, _color(c["primary"], 0.16))       # wet ink edge of the bloom
            rim.setColorAt(1.0, _color(c["primary"], 0.0))
            p.fillRect(self.rect(), rim)
        p.end()


class CountUp(QtCore.QObject):
    """Rolls a label's integer to a new value; first value and motion-off are immediate."""

    def __init__(self, label, motion, suffix=""):
        super().__init__(label)
        self._label, self._motion = label, motion
        self._from = self._to = None
        self._anim = animation(self, "count", self._step)

    def set_value(self, value):
        if not isinstance(value, int) or isinstance(value, bool):
            self._anim.stop()
            self._to = None
            self._label.setText("—" if value is None else str(value))
            return
        if value == self._to:
            return
        old, self._to = self._to, value
        if old is None or not self._motion():
            self._anim.stop()
            self._label.setText(str(value))
            return
        self._from = int(self._label.text()) if self._label.text().lstrip("-").isdigit() else old
        self._anim.stop()
        self._anim.start()

    def _step(self, k):
        if self._to is not None and self._from is not None:
            self._label.setText(str(mt.count_steps(self._from, self._to, k)))


def fade_in(widget, motion, rise=10):
    """Material enter: fade up from a small offset (widget keeps its final position)."""
    if not motion():
        widget.setGraphicsEffect(None)
        widget.show()
        return None
    effect = QtWidgets.QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    end = widget.pos()
    widget.move(end.x(), end.y() + rise)
    widget.show()

    def step(k):
        effect.setOpacity(k)
        widget.move(end.x(), int(round(end.y() + rise * (1 - k))))

    anim = animation(widget, "toast_in", step, lambda: widget.setGraphicsEffect(None))
    anim.start()
    return anim


def fade_out(widget, motion, done=None):
    """Material exit: quick fade with accelerate easing, then hide."""
    def finish():
        widget.hide()
        widget.setGraphicsEffect(None)
        if done is not None:
            done()
    if not motion() or not widget.isVisible():
        finish()
        return None
    effect = QtWidgets.QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    anim = animation(widget, "toast_out", lambda k: effect.setOpacity(1.0 - k), finish)
    anim.start()
    return anim
