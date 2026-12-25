"""The steps of a video as tabs: numbered, with a tick on those that need nothing more."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPaintEvent

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, words_width
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.tabs import HEIGHT, RING_INSET, SIDE, Tab, Tabs

CIRCLE, TICK, GAP = 22, 13, 8


class StepTab(Tab):
    def __init__(self, words: str, number: int):
        super().__init__(words)
        self._number = number
        self._is_done = False

    @property
    def is_done(self) -> bool:
        return self._is_done

    def set_done(self, is_done: bool) -> None:
        self._is_done = is_done
        self.setAccessibleDescription("Done" if is_done else "")
        self.update()

    def sizeHint(self) -> QSize:
        words = words_width(self.text(), Type.LABEL)
        return QSize(2 * SIDE + CIRCLE + GAP + words, HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            area = QRectF(self.rect())
            self._layer.paint(painter, rounded(area, 0))
            colour = self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.PRIMARY)
            circle = QRectF(SIDE, (area.height() - CIRCLE) / 2, CIRCLE, CIRCLE)
            painter.setPen(Qt.PenStyle.NoPen)
            if self._is_done:
                painter.setBrush(QColor(scheme.PRIMARY))
                painter.drawEllipse(circle)
                edge = (CIRCLE - TICK) / 2
                place = circle.adjusted(edge, edge, -edge, -edge)
                draw_drawing(painter, place, Drawing.TICK, QColor(scheme.ON_PRIMARY))
            else:
                painter.setBrush(QColor(scheme.SURFACE_CONTAINER_HIGHEST))
                painter.drawEllipse(circle)
                middle = Qt.AlignmentFlag.AlignHCenter
                draw_words(painter, circle, str(self._number), Type.LABEL_SMALL, colour, middle)
            words = area.adjusted(SIDE + CIRCLE + GAP, 0, 0, 0)
            draw_words(painter, words, self.text(), Type.LABEL, colour)
            inner = area.adjusted(RING_INSET, RING_INSET, -RING_INSET, -RING_INSET)
            self._layer.paint_focus_ring(painter, rounded(inner, Corner.SMALL))


class VideoSteps(Tabs):
    def _new_tab(self, title: str, index: int) -> Tab:
        return StepTab(title, index + 1)

    def show_done(self, done: list[bool]) -> None:
        for index, is_done in enumerate(done):
            self._group.button(index).set_done(is_done)
