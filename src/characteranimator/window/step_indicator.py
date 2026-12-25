"""Shows which step of several is open: numbered circles, with a tick on those behind."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import mix, smooth_painter, words_width
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Type

CIRCLE, TICK = 28, 16
GAP = 8  # between a circle and its name
LINE, LINE_GAP = 32, 12  # between two steps


class StepIndicator(QWidget):
    def __init__(self, names: tuple[str, ...]):
        super().__init__()
        self._names = names
        self._step = 0
        self._reached = Motion(self, lambda _value: self.update(), Speed.MEDIUM)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.show_step(0)

    def show_step(self, step: int) -> None:
        self._step = step
        self.setAccessibleName(f"Step {step + 1} of {len(self._names)}: {self._names[step]}")
        self._reached.glide_to(step)

    def sizeHint(self) -> QSize:
        steps = sum(CIRCLE + GAP + words_width(name, Type.LABEL) for name in self._names)
        lines = (len(self._names) - 1) * (LINE + 2 * LINE_GAP)
        return QSize(steps + lines, CIRCLE)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        left = 0
        for number, name in enumerate(self._names):
            if number:
                self._paint_line(painter, left + LINE_GAP, self._share(number))
                left += LINE + 2 * LINE_GAP
            self._paint_circle(painter, left, number)
            width = words_width(name, Type.LABEL)
            colour = scheme.ON_SURFACE if number == self._step else scheme.ON_SURFACE_VARIANT
            place = QRectF(left + CIRCLE + GAP, 0, width, CIRCLE)
            draw_words(painter, place, name, Type.LABEL, QColor(colour))
            left += CIRCLE + GAP + width

    def _share(self, number: int) -> float:
        """How far this step is reached, from 0 to 1."""
        return max(0.0, min(1.0, self._reached.now - number + 1))

    def _paint_line(self, painter: QPainter, left: int, share: float) -> None:
        middle = CIRCLE / 2 - 1
        painter.fillRect(QRectF(left, middle, LINE, 2), QColor(scheme.OUTLINE_VARIANT))
        painter.fillRect(QRectF(left, middle, LINE * share, 2), QColor(scheme.PRIMARY))

    def _paint_circle(self, painter: QPainter, left: int, number: int) -> None:
        share = self._share(number)
        circle = QRectF(left, 0, CIRCLE, CIRCLE)
        resting, reached = QColor(scheme.SURFACE_CONTAINER_HIGHEST), QColor(scheme.PRIMARY)
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mix(resting, reached, share))
        painter.drawEllipse(circle)
        painter.restore()
        content = mix(QColor(scheme.ON_SURFACE_VARIANT), QColor(scheme.ON_PRIMARY), share)
        if number < self._step:
            edge = (CIRCLE - TICK) / 2
            place = circle.adjusted(edge, edge, -edge, -edge)
            draw_drawing(painter, place, Drawing.TICK, content)
        else:
            middle = Qt.AlignmentFlag.AlignHCenter
            draw_words(painter, circle, str(number + 1), Type.LABEL_SMALL, content, middle)
