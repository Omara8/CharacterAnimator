"""Connected buttons of which exactly one is chosen, with a tick on it."""

from PySide6.QtCore import QRectF, QSize, Signal
from PySide6.QtGui import QPainterPath, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import QButtonGroup, QSizePolicy, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import tint, words_width
from characteranimator.window.material.pressable import (
    Pressable,
    draw_drawing,
    draw_words,
)
from characteranimator.window.material.scheme import Type

HEIGHT = 40
SIDE = 14
TICK = 18
TICK_ROOM = TICK + 8
LINE_GAP = 8
OVERLAP = 1  # neighbours share their border
RING_INSET = 1.0


class Segment(Pressable):
    """One of the connected buttons. It is only round where the line of buttons ends."""

    def __init__(self, words: str):
        super().__init__(words, scheme.ON_SURFACE)
        self.setCheckable(True)
        self.setAutoDefault(False)
        self._is_first = self._is_last = True

    def set_place(self, is_first: bool, is_last: bool) -> None:
        self._is_first, self._is_last = is_first, is_last
        self.update()

    def sizeHint(self) -> QSize:
        """There is always room for the tick, so choosing never moves the others."""
        return QSize(2 * SIDE + TICK_ROOM + words_width(self.text(), Type.LABEL), HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            shape = self._shape(0.5)
            painter.fillPath(shape, self._chosen_colour())
            self._layer.paint(painter, shape)
            border = (
                tint(scheme.OUTLINE, 1)
                if self.isEnabled()
                else tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)
            )
            painter.strokePath(shape, QPen(border, 1))
            colour = self._content_colour(scheme.ON_SURFACE, scheme.ON_SECONDARY_CONTAINER)
            shown = self._chosen.now
            tick_room = TICK_ROOM * shown
            words = words_width(self.text(), Type.LABEL)
            left = max(SIDE, (self.width() - words - tick_room) / 2)
            if shown:
                painter.setOpacity(shown)
                place = QRectF(round(left), (self.height() - TICK) / 2, TICK, TICK)
                draw_drawing(painter, place, Drawing.TICK, colour)
                painter.setOpacity(1)
            area = QRectF(self.rect()).adjusted(left + tick_room, 0, 1 - SIDE, 0)
            draw_words(painter, area, self.text(), Type.LABEL, colour)
            self._layer.paint_focus_ring(painter, self._shape(RING_INSET))

    def _shape(self, inset: float) -> QPainterPath:
        area = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        round_size = area.height() / 2
        left = round_size if self._is_first else 0
        right = round_size if self._is_last else 0
        path = QPainterPath()
        path.moveTo(area.left() + left, area.top())
        path.lineTo(area.right() - right, area.top())
        if right:
            path.arcTo(area.right() - 2 * right, area.top(), 2 * right, 2 * right, 90, -180)
        else:
            path.lineTo(area.bottomRight())
        path.lineTo(area.left() + left, area.bottom())
        if left:
            path.arcTo(area.left(), area.top(), 2 * left, 2 * left, 270, -180)
        else:
            path.lineTo(area.bottomLeft())
        path.closeSubpath()
        return path


class Segmented(QWidget):
    """One choice out of a few. With too little room it continues on the next line."""

    picked = Signal(str)

    def __init__(self, options: dict[str, str], across: int | None = None):
        """`options` maps each value to the words on its button, `across` of them on a line."""
        super().__init__()
        self._across = across or len(options)
        self._group = QButtonGroup(self)
        self._segments = {value: Segment(words) for value, words in options.items()}
        for value, segment in self._segments.items():
            segment.setParent(self)
            self._group.addButton(segment)
            segment.clicked.connect(lambda _checked, value=value: self.picked.emit(value))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def choose(self, value: str | None) -> None:
        """Show a value as chosen, or none of them, without telling anyone."""
        self._group.setExclusive(value is not None)
        for option, segment in self._segments.items():
            segment.setChecked(option == value)
        self._group.setExclusive(True)

    def sizeHint(self) -> QSize:
        return QSize(self._line_width(self._across), self._height_of(self._across))

    def minimumSizeHint(self) -> QSize:
        return QSize(self._line_width(1), HEIGHT)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._place_segments()

    def _place_segments(self) -> None:
        across = self._fitting(self.width())
        self.setFixedHeight(self._height_of(across))
        widths = self._column_widths(across)
        last = len(self._segments) - 1
        for place, segment in enumerate(self._segments.values()):
            line, column = divmod(place, across)
            left = sum(widths[:column]) - column * OVERLAP
            segment.setGeometry(
                left, line * (HEIGHT + LINE_GAP), min(widths[column], self.width()), HEIGHT
            )
            segment.set_place(column == 0, column == across - 1 or place == last)

    def _fitting(self, width: int) -> int:
        """How many buttons on a line fit into this width."""
        fits = (n for n in range(self._across, 1, -1) if self._line_width(n) <= width)
        return next(fits, 1)

    def _column_widths(self, across: int) -> list[int]:
        hints = [segment.sizeHint().width() for segment in self._segments.values()]
        return [max(hints[column::across]) for column in range(min(across, len(hints)))]

    def _line_width(self, across: int) -> int:
        widths = self._column_widths(across)
        return sum(widths) - (len(widths) - 1) * OVERLAP

    def _height_of(self, across: int) -> int:
        lines = -(-len(self._segments) // across)
        return lines * (HEIGHT + LINE_GAP) - LINE_GAP
