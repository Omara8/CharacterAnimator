"""Surfaces that hold things, and the words that lie on them."""

from typing import Literal

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QFrame, QLabel, QLayout

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, tint
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.state_layer import StateLayer

CardLook = Literal["filled", "outlined", "elevated"]
GROUNDS = {
    "filled": scheme.SURFACE_CONTAINER_LOW,
    "outlined": scheme.SURFACE,
    "elevated": scheme.SURFACE_CONTAINER_HIGH,
}
MARGIN = 16
CHOSEN_LINE = 2.0
PRESS_KEYS = (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)


def words_label(
    words: str, size: Type, colour: str = scheme.ON_SURFACE, wrap: bool = False
) -> QLabel:
    """Plain words without a background, whatever the rest of the window looks like."""
    label = QLabel(words)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    colour_words(label, size, colour)
    return label


def colour_words(label: QLabel, size: Type, colour: str) -> None:
    label.setStyleSheet(
        f"QLabel {{ background: transparent; border: 0; padding: 0; color: {colour}; "
        f'font-family: "{scheme.FONT}"; font-size: {size.pixels}px; '
        f"font-weight: {size.weight}; }}"
    )


class Pressing:
    """Makes a frame act like a button. The frame has a `pressed` signal."""

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self.pressed.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() not in PRESS_KEYS:
            super().keyPressEvent(event)
        elif not event.isAutoRepeat():
            self.pressed.emit()


class Card(QFrame):
    """A rounded surface. A chosen card has a bright line around it."""

    def __init__(self, layout: QLayout | None = None, look: CardLook = "filled"):
        super().__init__()
        self._look = look
        self._chosen = False
        self._border = Motion(self, lambda _value: self.update(), Speed.SHORT)
        if layout:
            layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
            self.setLayout(layout)

    @property
    def is_chosen(self) -> bool:
        return self._chosen

    def set_chosen(self, chosen: bool) -> None:
        self._chosen = chosen
        self._border.glide_to(float(chosen))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.fillPath(self._shape(), QColor(GROUNDS[self._look]))
        if self._look == "outlined":
            painter.strokePath(self._shape(0.5), QPen(QColor(scheme.OUTLINE_VARIANT), 1))
        if self._border.now:
            line = QPen(tint(scheme.PRIMARY, self._border.now), CHOSEN_LINE)
            painter.strokePath(self._shape(CHOSEN_LINE / 2), line)

    def _shape(self, inset: float = 0) -> QPainterPath:
        area = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        return rounded(area, Corner.MEDIUM - inset)


class ClickCard(Pressing, Card):
    """A card that can be pressed as a whole, with the mouse or the keyboard."""

    pressed = Signal()

    def __init__(self, layout: QLayout | None = None, look: CardLook = "filled"):
        super().__init__(layout, look)
        self._layer = StateLayer(self, scheme.ON_SURFACE)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        painter = smooth_painter(self)
        self._layer.paint(painter, self._shape())
        self._layer.paint_focus_ring(painter, self._shape(1))
