"""The veil a control lays over itself while the mouse, the keyboard or a press is on it."""

from math import hypot

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.painting import tint

KEYBOARD_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)
# Coming back from another window or a menu: the ring is as it was before.
RETURN_REASONS = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)
PRESS_KEYS = (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Select)
RING_WIDTH = 2.0
RIPPLE_START = 0.2  # of its final size
SOFT_EDGE = 0.25  # how far the ripple fades out beyond its full strength


class StateLayer(QObject):
    """Watches one widget for hover, focus and presses, and paints what they look like."""

    def __init__(self, widget: QWidget, colour: str):
        super().__init__(widget)
        self._widget = widget
        self._colour = colour
        self._hovered = self._focused = self._by_keyboard = self._held = False
        self._centre = QPointF()
        self._veil = Motion(widget, self._redraw, Speed.QUICK)
        self._ring = Motion(widget, self._redraw, Speed.SHORT)
        self._growth = Motion(widget, self._redraw, Speed.LONG)
        self._ripple = Motion(widget, self._redraw, Speed.SHORT, Curve.LEAVE)
        self._growth.finished.connect(self._fade_ripple)
        widget.installEventFilter(self)

    @property
    def focus_shown(self) -> float:
        """How visible the focus ring is, from 0 to 1."""
        return self._ring.now

    def set_colour(self, colour: str) -> None:
        self._colour = colour
        self._widget.update()

    def paint(self, painter: QPainter, path: QPainterPath) -> None:
        """Lay the hover and focus colour, and the ripple, over `path`."""
        if self._veil.now:
            painter.fillPath(path, tint(self._colour, self._veil.now))
        if self._ripple.now:
            painter.fillPath(path, self._ripple_brush(path))

    def paint_focus_ring(self, painter: QPainter, path: QPainterPath) -> None:
        """Draw the ring along `path`; its middle lies on the path."""
        if not self._ring.now:
            return
        painter.strokePath(path, QPen(tint(scheme.SECONDARY, self._ring.now), RING_WIDTH))

    def eventFilter(self, _widget: QObject, event: QEvent) -> bool:
        if not self._can_be_drawn():
            return False
        match event.type():
            case QEvent.Type.Enter:
                self._hovered = True
                self._show_state()
            case QEvent.Type.Leave:
                self._hovered = False
                self._show_state()
            case QEvent.Type.FocusIn:
                self._take_focus(event.reason())
            case QEvent.Type.FocusOut:
                self._focused = False
                self._let_go()
                self._show_state()
            case QEvent.Type.MouseButtonPress | QEvent.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._by_keyboard = False
                    self._show_state()
                    self._press(event.position())
            case QEvent.Type.KeyPress:
                if event.key() in PRESS_KEYS and not event.isAutoRepeat():
                    self._press(QPointF(self._widget.rect().center()))
            case QEvent.Type.MouseButtonRelease:
                self._let_go()
            case QEvent.Type.KeyRelease:
                if not event.isAutoRepeat():
                    self._let_go()
            case QEvent.Type.Hide:
                self._hovered = False
                self._settle()
            case QEvent.Type.EnabledChange:
                self._hovered = self._widget.underMouse()
                self._settle()
        return False

    def _can_be_drawn(self) -> bool:
        """A widget still loses its focus while it, or this layer, is being thrown away."""
        widget = getattr(self, "_widget", None)
        return widget is not None and isValid(widget)

    def _take_focus(self, reason: Qt.FocusReason) -> None:
        self._focused = True
        if reason not in RETURN_REASONS:
            self._by_keyboard = reason in KEYBOARD_REASONS
        self._show_state()

    def _show_state(self) -> None:
        self._veil.glide_to(self._veil_goal())
        self._ring.glide_to(self._ring_goal())

    def _settle(self) -> None:
        """Stop all movement and show the state as it is."""
        self._held = False
        self._growth.stop()
        self._ripple.jump_to(0)
        self._veil.jump_to(self._veil_goal())
        self._ring.jump_to(self._ring_goal())

    def _veil_goal(self) -> float:
        if not self._widget.isEnabled():
            return 0.0
        if self._ring_goal():
            return scheme.FOCUS
        return scheme.HOVER if self._hovered else 0.0

    def _ring_goal(self) -> float:
        return float(self._focused and self._by_keyboard and self._widget.isEnabled())

    def _press(self, centre: QPointF) -> None:
        if not self._widget.isEnabled():
            return
        self._held = True
        self._centre = centre
        self._ripple.jump_to(1)
        self._growth.jump_to(0)
        self._growth.glide_to(1)

    def _let_go(self) -> None:
        self._held = False
        if self._growth.state() != Motion.State.Running:
            self._fade_ripple()

    def _fade_ripple(self) -> None:
        """A short press still shows the whole ripple; a long one keeps it until let go."""
        if not self._held:
            self._ripple.glide_to(0)

    def _ripple_brush(self, path: QPainterPath) -> QBrush:
        area = path.boundingRect()
        corners = (area.topLeft(), area.topRight(), area.bottomLeft(), area.bottomRight())
        far = max(hypot(p.x() - self._centre.x(), p.y() - self._centre.y()) for p in corners)
        size = RIPPLE_START + (1 - RIPPLE_START) * self._growth.now
        gradient = QRadialGradient(self._centre, far * size * (1 + SOFT_EDGE))
        full = tint(self._colour, scheme.PRESSED * self._ripple.now)
        gradient.setColorAt(0, full)
        gradient.setColorAt(1 / (1 + SOFT_EDGE), full)
        gradient.setColorAt(1, tint(self._colour, 0))
        return QBrush(gradient)

    def _redraw(self, _value: float) -> None:
        self._widget.update()
