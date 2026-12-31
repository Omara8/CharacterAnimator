"""Chips in a line: some to choose one from, and some that do something."""

from PySide6.QtCore import QRect, QRectF, QSize, Signal
from PySide6.QtGui import QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import QButtonGroup, QLayout, QLayoutItem, QSizePolicy, QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, tint, words_width
from characteranimator.window.material.pressable import Pressable, draw_drawing, draw_words, pill
from characteranimator.window.material.scheme import Corner, Type

HEIGHT = 32
SIDE, DRAWING_SIDE = 16, 8  # room at an end with words, and at one with a drawing
DRAWING, GAP = 18, 8
CROSS = 24
LINE_GAP = 8


class Chip(Pressable):
    """A drawing in front, or the tick while it is chosen, and words."""

    def __init__(self, words: str, drawing: Drawing | None = None):
        super().__init__(words.replace("&", "&&"), scheme.ON_SURFACE_VARIANT)
        self.setAccessibleName(words)
        self.setAutoDefault(False)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._drawing = drawing
        self._end = SIDE

    def sizeHint(self) -> QSize:
        """There is always room for the tick, so choosing never moves the others."""
        words = words_width(self.text(), Type.LABEL)
        return QSize(DRAWING_SIDE + DRAWING + GAP + words + self._end, HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            shape = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), Corner.SMALL)
            painter.fillPath(shape, self._chosen_colour())
            self._layer.paint(painter, shape)
            if self.isEnabled():
                border = tint(scheme.OUTLINE, 1 - self._chosen.now)
            else:
                border = tint(scheme.ON_SURFACE, scheme.DISABLED_CONTAINER)
            painter.strokePath(shape, QPen(border, 1))
            colour = self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.ON_SECONDARY_CONTAINER)
            shown = 1.0 if self._drawing else self._chosen.now
            words = words_width(self.text(), Type.LABEL)
            room = self.width() - words - self._end
            left = room if self._drawing else room - (DRAWING + GAP) / 2 * (1 - shown)
            if shown:
                painter.setOpacity(shown)
                place = QRectF(DRAWING_SIDE, (self.height() - DRAWING) / 2, DRAWING, DRAWING)
                draw_drawing(painter, place, self._drawing or Drawing.TICK, colour)
                painter.setOpacity(1)
            area = QRectF(left, 0, words + 1, self.height())
            draw_words(painter, area, self.text(), Type.LABEL, colour)
            self._layer.paint_focus_ring(painter, shape)


class _Cross(Pressable):
    def __init__(self, parent: QWidget, words: str):
        super().__init__("", scheme.ON_SURFACE_VARIANT)
        self.setParent(parent)
        self.setAutoDefault(False)
        self.setAccessibleName(words)
        self.setToolTip(words)

    def sizeHint(self) -> QSize:
        return QSize(CROSS, CROSS)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            shape = pill(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            self._layer.paint(painter, shape)
            inset = (CROSS - DRAWING) / 2
            colour = self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.ON_SURFACE_VARIANT)
            draw_drawing(painter, QRectF(inset, inset, DRAWING, DRAWING), Drawing.CROSS, colour)
            self._layer.paint_focus_ring(painter, shape)


class RemovableChip(Chip):
    remove_wanted = Signal()

    def __init__(self, words: str):
        super().__init__(words)
        self._end = GAP + CROSS + (HEIGHT - CROSS) // 2
        self.cross = _Cross(self, f"Remove {words}")
        self.cross.clicked.connect(self.remove_wanted)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        edge = (HEIGHT - CROSS) // 2
        self.cross.setGeometry(self.width() - CROSS - edge, edge, CROSS, CROSS)


class ChipLine(QLayout):
    """Side by side, and on the next line when there is no more room."""

    def __init__(self):
        super().__init__()
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, place: int) -> QLayoutItem | None:
        return self._items[place] if 0 <= place < len(self._items) else None

    def takeAt(self, place: int) -> QLayoutItem | None:
        return self._items.pop(place) if 0 <= place < len(self._items) else None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max((place.bottom() + 1 for place in self._places(width)), default=0)

    def minimumSize(self) -> QSize:
        return QSize(max((item.sizeHint().width() for item in self._items), default=0), HEIGHT)

    def sizeHint(self) -> QSize:
        width = sum(item.sizeHint().width() + GAP for item in self._items) - GAP
        return QSize(max(width, 0), HEIGHT)

    def setGeometry(self, area: QRect) -> None:
        super().setGeometry(area)
        for item, place in zip(self._items, self._places(area.width()), strict=True):
            item.setGeometry(place.translated(area.topLeft()))

    def _places(self, width: int) -> list[QRect]:
        left, top, result = 0, 0, []
        for item in self._items:
            size = item.sizeHint()
            if left and left + size.width() > width:
                left, top = 0, top + HEIGHT + LINE_GAP
            result.append(QRect(left, top, min(size.width(), width), HEIGHT))
            left += size.width() + GAP
        return result


class ChoiceChips(QWidget):
    """One choice, or none, out of chips that can come and go; then chips that do something."""

    picked = Signal(str)
    remove_wanted = Signal(str)

    def __init__(self, *actions: Chip):
        super().__init__()
        self._group = QButtonGroup(self)
        self._actions = actions
        self.chips: dict[str, Chip] = {}
        self._line = ChipLine()
        self.setLayout(self._line)
        for action in actions:
            self._line.addWidget(action)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def offer(self, fixed: dict[str, str], removable: dict[str, str]) -> None:
        """Both map each value to the words on its chip. Nothing changes when they are there."""
        if list(self.chips) == [*fixed, *removable]:
            return
        for chip in self.chips.values():
            self._group.removeButton(chip)
            self._line.removeWidget(chip)
            chip.hide()
            chip.deleteLater()
        self.chips = {value: Chip(words) for value, words in fixed.items()}
        for value, words in removable.items():
            chip = self.chips[value] = RemovableChip(words)
            chip.remove_wanted.connect(lambda value=value: self.remove_wanted.emit(value))
        for value, chip in self.chips.items():
            chip.setCheckable(True)
            chip.clicked.connect(lambda _checked, value=value: self.picked.emit(value))
            self._group.addButton(chip)
        for action in self._actions:
            self._line.removeWidget(action)
        for chip in (*self.chips.values(), *self._actions):
            self._line.addWidget(chip)
        self.updateGeometry()

    def choose(self, value: str | None) -> None:
        """Show a value as chosen, or none of them, without telling anyone."""
        self._group.setExclusive(value is not None)
        for option, chip in self.chips.items():
            chip.setChecked(option == value)
        self._group.setExclusive(True)
