"""The menu at the side of the window: wide with words, or narrow with small labels."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QButtonGroup, QSizePolicy, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.pressable import (
    Pressable,
    draw_drawing,
    draw_words,
    pill,
)
from characteranimator.window.material.scheme import Type

WIDE = 220
NARROW = 80
WIDE_ITEM = 56
NARROW_ITEM = 64
DRAWING = 24
WIDE_PILL_MARGINS = (12, 4, -12, -4)
NARROW_PILL = QSize(56, 32)
NARROW_LABEL_HEIGHT = 16
RING_GAP = 3.0
PILL_START = 0.6  # the pill grows from this much of its width
BADGE = 8
BADGE_WORDS = "Needs your attention"


class NavigationItem(Pressable):
    """One line of the menu, with a pill behind it when it is chosen."""

    def __init__(self, words: str, drawing: Drawing):
        super().__init__(words, scheme.ON_SURFACE)
        self._drawing = drawing
        self._is_narrow = self._has_badge = False
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_narrow(self, narrow: bool) -> None:
        self._is_narrow = narrow
        self._keep_height()
        self.update()

    def set_badge(self, shown: bool) -> None:
        """A dot on the drawing, with words for the mouse and for screen readers."""
        self._has_badge = shown
        words = BADGE_WORDS if shown else ""
        self.setToolTip(words)
        self.setAccessibleDescription(words)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(NARROW, NARROW_ITEM) if self._is_narrow else QSize(WIDE, WIDE_ITEM)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            area = self._pill()
            missing = area.width() * (1 - PILL_START) * (1 - self._chosen.now) / 2
            painter.fillPath(pill(area.adjusted(missing, 0, -missing, 0)), self._chosen_colour())
            self._layer.paint(painter, pill(area))
            place = self._drawing_place(area)
            colour = self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.ON_SECONDARY_CONTAINER)
            draw_drawing(painter, place, self._drawing, colour)
            if self._has_badge:
                self._paint_badge(painter, place)
            self._paint_label(painter, area, place, colour)
            ring = area.adjusted(-RING_GAP, -RING_GAP, RING_GAP, RING_GAP)
            self._layer.paint_focus_ring(painter, pill(ring))

    def _pill(self) -> QRectF:
        if not self._is_narrow:
            return QRectF(self.rect()).adjusted(*WIDE_PILL_MARGINS)
        left = (self.width() - NARROW_PILL.width()) / 2
        return QRectF(left, 4, NARROW_PILL.width(), NARROW_PILL.height())

    def _drawing_place(self, behind: QRectF) -> QRectF:
        left = behind.center().x() - DRAWING / 2 if self._is_narrow else behind.left() + 16
        return QRectF(left, behind.center().y() - DRAWING / 2, DRAWING, DRAWING)

    def _paint_label(
        self, painter: QPainter, behind: QRectF, drawing: QRectF, colour: QColor
    ) -> None:
        if self._is_narrow:
            area = QRectF(0, behind.bottom() + 4, self.width(), NARROW_LABEL_HEIGHT)
            middle = Qt.AlignmentFlag.AlignHCenter
            draw_words(painter, area, self.text(), Type.LABEL_SMALL, colour, middle)
        else:
            left = drawing.right() + 12
            area = QRectF(left, behind.top(), behind.right() - 16 - left, behind.height())
            draw_words(painter, area, self.text(), Type.LABEL, colour)

    def _paint_badge(self, painter: QPainter, drawing: QRectF) -> None:
        dot = QRectF(drawing.right() - BADGE / 2, drawing.top() - BADGE / 4, BADGE, BADGE)
        painter.fillPath(pill(dot), QColor(scheme.ERROR))


class NavigationMenu(QWidget):
    """The first item is chosen at the start."""

    picked = Signal(int)

    def __init__(self, items: list[tuple[str, Drawing]]):
        super().__init__()
        self._group = QButtonGroup(self)
        self._items = [NavigationItem(words, drawing) for words, drawing in items]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for index, item in enumerate(self._items):
            self._group.addButton(item, index)
            layout.addWidget(item)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_narrow(False)
        self.choose(0)
        self._group.idClicked.connect(self.picked)

    def choose(self, index: int) -> None:
        """Show an item as chosen, without telling anyone."""
        self._items[index].setChecked(True)

    def set_badge(self, index: int, shown: bool) -> None:
        self._items[index].set_badge(shown)

    def set_narrow(self, narrow: bool) -> None:
        for item in self._items:
            item.set_narrow(narrow)
        self.setFixedWidth(NARROW if narrow else WIDE)
