"""A scrolling place whose mouse wheel glides, with a thin bar at its side."""

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QEnterEvent, QKeyEvent, QPaintEvent, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLayout,
    QScrollArea,
    QScrollBar,
    QStyle,
    QStyleOptionSlider,
    QWidget,
)

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.painting import smooth_painter, tint

BAR_ROOM = 12
THIN, THICK = 4, 8
RESTING = 0.45  # how visible the bar is while nothing happens
LINGER = 900  # milliseconds the bar stays clear after the last movement
LINE_STEP = 32
WHEEL_NOTCH = 120  # what one step of an ordinary mouse wheel reports
BAR_STYLE = f"""
QScrollBar {{ background: transparent; border: 0; width: {BAR_ROOM}px; margin: 0; }}
QScrollBar::handle {{ min-height: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


SIDEWAYS_STYLE = f"""
QScrollBar {{ background: transparent; border: 0; height: {BAR_ROOM}px; margin: 0; }}
QScrollBar::handle {{
    background: {scheme.OUTLINE}; border-radius: {THIN // 2}px; min-width: 40px;
    margin: {(BAR_ROOM - THIN) // 2}px 0;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


class GlidingBar(QScrollBar):
    """An upright scroll bar. Wheel steps glide and add up; a touchpad moves it directly."""

    def __init__(self):
        super().__init__(Qt.Orientation.Vertical)
        self.setStyleSheet(BAR_STYLE)
        self._goal = self._shown = 0
        self._rest = 0.0  # the part of a pixel a touchpad movement left over
        self._way = Motion(self, self._follow, Speed.SHORT, Curve.ENTER)
        self._strength = Motion(self, self._redraw, Speed.SHORT, start=RESTING)
        self._thickness = Motion(self, self._redraw, Speed.QUICK, start=THIN)
        self._calm = QTimer(self, singleShot=True, interval=LINGER)
        self._calm.timeout.connect(self._fade)
        self.valueChanged.connect(self._wake)

    def glide_to(self, goal: int) -> None:
        self._goal = max(self.minimum(), min(self.maximum(), goal))
        self._shown = self.value()
        if not Motion.is_on:
            self.setValue(self._goal)
            return
        self._way.jump_to(self._shown)
        self._way.glide_to(self._goal)

    def glide_by(self, distance: int) -> None:
        """Further than it is already on its way to."""
        start = self._goal if self._is_gliding() else self.value()
        self.glide_to(start + distance)

    def wheelEvent(self, event: QWheelEvent) -> None:
        turn = event.angleDelta().y()
        pixels = event.pixelDelta().y()
        event.ignore()
        if not turn and not pixels:
            return
        at_end = self.value() == (self.minimum() if (turn or pixels) > 0 else self.maximum())
        if at_end and not self._is_gliding():
            return
        event.accept()
        step = QApplication.wheelScrollLines() * self.singleStep()
        if pixels:
            self._move_directly(-pixels)
        elif turn % WHEEL_NOTCH:
            self._move_directly(-turn / WHEEL_NOTCH * step)
        else:
            self.glide_by(-turn // WHEEL_NOTCH * step)

    def enterEvent(self, event: QEnterEvent) -> None:
        super().enterEvent(event)
        self._thickness.glide_to(THICK)
        self._wake()

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self._thickness.glide_to(THIN)
        self._wake()

    def paintEvent(self, _event: QPaintEvent) -> None:
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = QRectF(
            self.style().subControlRect(
                QStyle.ComplexControl.CC_ScrollBar,
                option,
                QStyle.SubControl.SC_ScrollBarSlider,
                self,
            )
        )
        thickness = self._thickness.now
        handle.setLeft(handle.left() + (handle.width() - thickness) / 2)
        handle.setWidth(thickness)
        painter = smooth_painter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tint(scheme.OUTLINE, self._strength.now))
        painter.drawRoundedRect(handle, thickness / 2, thickness / 2)

    def _is_gliding(self) -> bool:
        return self._way.state() == Motion.State.Running

    def _move_directly(self, distance: float) -> None:
        self._way.stop()
        self._rest += distance
        whole = int(self._rest)
        self._rest -= whole
        self.setValue(self.value() + whole)

    def _follow(self, value: float) -> None:
        """One step of the glide. Someone else moving the bar ends it."""
        if not self._is_gliding():
            return
        if self.value() != self._shown:
            self._way.stop()
            return
        self._shown = round(value)
        self.setValue(self._shown)

    def _wake(self) -> None:
        self._strength.glide_to(1)
        self._calm.start()

    def _fade(self) -> None:
        if self.underMouse() or self.isSliderDown():
            self._calm.start()
        else:
            self._strength.glide_to(RESTING)

    def _redraw(self, _value: float) -> None:
        self.update()


class ScrollArea(QScrollArea):
    """What is inside takes the full width. It scrolls sideways only when it cannot get narrower."""

    def __init__(self, content: QLayout | QWidget):
        super().__init__()
        self._bar = GlidingBar()
        self.setVerticalScrollBar(self._bar)
        self._bar.setSingleStep(LINE_STEP)
        self.horizontalScrollBar().setStyleSheet(SIDEWAYS_STYLE)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QScrollArea { background: transparent; border: 0; }")
        self.setWidgetResizable(True)
        inside = content if isinstance(content, QWidget) else _holding(content)
        self.setWidget(inside)
        for part in (self.viewport(), inside):
            part.setAutoFillBackground(False)

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._bar.wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        bar = self._bar
        moves = {
            Qt.Key.Key_Up: -bar.singleStep(),
            Qt.Key.Key_Down: bar.singleStep(),
            Qt.Key.Key_PageUp: -bar.pageStep(),
            Qt.Key.Key_PageDown: bar.pageStep(),
            Qt.Key.Key_Home: -bar.maximum(),
            Qt.Key.Key_End: bar.maximum(),
        }
        if event.key() in moves and bar.maximum():
            bar.glide_by(moves[event.key()])
        else:
            super().keyPressEvent(event)


def _holding(layout: QLayout) -> QWidget:
    layout.setContentsMargins(0, 0, 8, 0)
    result = QWidget()
    result.setLayout(layout)
    return result
