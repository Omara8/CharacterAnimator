"""Buttons to press: with words, with only a drawing, and the large one for the main action."""

from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QPainter, QPainterPath, QPaintEvent, QPen

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, tint, words_width
from characteranimator.window.material.pressable import (
    Pressable,
    draw_drawing,
    draw_words,
)
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.state_layer import RING_WIDTH

RING_ROOM = 4.0  # the shape shrinks by this much to make room for its focus ring
ICON_BUTTON = 40
ICON_BUTTON_DRAWING = 20


@dataclass(frozen=True)
class Paints:
    """The colours of one kind of button. Empty means there is none."""

    container: str
    content: str
    border: str = ""


class Look(Enum):
    FILLED = Paints(scheme.PRIMARY, scheme.ON_PRIMARY)
    TONAL = Paints(scheme.SECONDARY_CONTAINER, scheme.ON_SECONDARY_CONTAINER)
    OUTLINED = Paints("", scheme.PRIMARY, scheme.OUTLINE)
    TEXT = Paints("", scheme.PRIMARY)
    DANGER = Paints(scheme.ERROR_CONTAINER, scheme.ON_ERROR_CONTAINER)


@dataclass(frozen=True)
class Measures:
    """Sizes in pixels. `before_drawing` is the space at the left when there is a drawing."""

    height: int
    drawing: int
    gap: int
    side: int
    before_drawing: int
    corner: Corner | None = None


NORMAL = Measures(height=40, drawing=18, gap=8, side=24, before_drawing=16)
SLIM = Measures(height=40, drawing=18, gap=8, side=12, before_drawing=12)
LARGE = Measures(56, drawing=24, gap=12, side=20, before_drawing=16, corner=Corner.LARGE)


class RoundedButton(Pressable):
    """A button with a filled or outlined shape that makes room for its focus ring."""

    def __init__(self, words: str, paints: Paints, corner: Corner | None = None):
        super().__init__(words, paints.content)
        self._paints = paints
        self._corner = corner

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            area = QRectF(self.rect())
            self._paint_shape(painter, area)
            self._paint_content(painter, area)
            ring = RING_WIDTH / 2
            self._layer.paint_focus_ring(
                painter, self._outline(area.adjusted(ring, ring, -ring, -ring))
            )

    def _paint_shape(self, painter: QPainter, area: QRectF) -> None:
        room = RING_ROOM * self._layer.focus_shown
        inner = area.adjusted(room, room, -room, -room)
        shape = self._outline(inner)
        if self._paints.container:
            painter.fillPath(
                shape,
                tint(self._paints.container, 1)
                if self.isEnabled()
                else tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER),
            )
        painter.fillPath(shape, self._chosen_colour())
        self._layer.paint(painter, shape)
        if self._paints.border:
            colour = (
                tint(self._paints.border, 1 - max(self._chosen.now, self._layer.focus_shown))
                if self.isEnabled()
                else tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)
            )
            painter.strokePath(self._outline(inner.adjusted(0.5, 0.5, -0.5, -0.5)), QPen(colour, 1))

    def _outline(self, area: QRectF) -> QPainterPath:
        return rounded(area, self._corner or area.height() / 2)

    def _paint_content(self, painter: QPainter, area: QRectF) -> None:
        raise NotImplementedError


class WordButton(RoundedButton):
    """A button with words and, before them, an optional drawing."""

    def __init__(self, words: str, drawing: Drawing | None, paints: Paints, measures: Measures):
        super().__init__(words, paints, measures.corner)
        self._drawing = drawing
        self._measures = measures

    def set_drawing(self, drawing: Drawing | None) -> None:
        self._drawing = drawing
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(
            self._left_side() + self._content_width() + self._measures.side, self._measures.height
        )

    def _left_side(self) -> int:
        return self._measures.before_drawing if self._drawing else self._measures.side

    def _before_words(self) -> int:
        return self._measures.drawing + self._measures.gap if self._drawing else 0

    def _content_width(self) -> int:
        return self._before_words() + words_width(self.text(), Type.LABEL)

    def _paint_content(self, painter: QPainter, area: QRectF) -> None:
        colour = self._content_colour(self._paints.content, scheme.ON_SECONDARY_CONTAINER)
        spare = max(0.0, area.width() - self.sizeHint().width())
        left = self._left_side() + spare / 2
        if self._drawing:
            size = self._measures.drawing
            place = QRectF(round(left), (area.height() - size) / 2, size, size)
            draw_drawing(painter, place, self._drawing, colour)
        words = area.adjusted(
            left + self._before_words(), 0, -self._measures.side - spare / 2 + 1, 0
        )
        draw_words(painter, words, self.text(), Type.LABEL, colour)


class Button(WordButton):
    """The everyday button. `look` says how important it is."""

    def __init__(self, words: str, look: Look = Look.OUTLINED, drawing: Drawing | None = None):
        super().__init__(words, drawing, look.value, _measures(look))

    def set_look(self, look: Look) -> None:
        self._paints = look.value
        self._measures = _measures(look)
        self._layer.set_colour(look.value.content)
        self.updateGeometry()


def _measures(look: Look) -> Measures:
    return SLIM if look is Look.TEXT else NORMAL


class FloatingButton(WordButton):
    """The large button for the one thing a screen is for."""

    def __init__(self, words: str, drawing: Drawing):
        paints = Paints(scheme.PRIMARY_CONTAINER, scheme.ON_PRIMARY_CONTAINER)
        super().__init__(words, drawing, paints, LARGE)


class IconButton(RoundedButton):
    """A round button with only a drawing. Its tooltip is also its name for screen readers."""

    def __init__(self, drawing: Drawing, tooltip: str, checkable: bool = False):
        super().__init__("", Paints("", scheme.ON_SURFACE_VARIANT))
        self._drawing = drawing
        self.setCheckable(checkable)
        self.setToolTip(tooltip)
        self.setFixedSize(ICON_BUTTON, ICON_BUTTON)

    def setToolTip(self, words: str) -> None:
        super().setToolTip(words)
        self.setAccessibleName(words)

    def set_drawing(self, drawing: Drawing) -> None:
        self._drawing = drawing
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(ICON_BUTTON, ICON_BUTTON)

    def _paint_content(self, painter: QPainter, area: QRectF) -> None:
        margin = (ICON_BUTTON - ICON_BUTTON_DRAWING) / 2
        colour = self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.ON_SECONDARY_CONTAINER)
        place = area.adjusted(margin, margin, -margin, -margin)
        draw_drawing(painter, place, self._drawing, colour)
