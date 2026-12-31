"""Lays cards out in as many equal columns as the width allows."""

from collections.abc import Sequence

from PySide6.QtCore import QRect, QSize
from PySide6.QtWidgets import QLayout, QLayoutItem, QWidget


class CardGrid(QLayout):
    """Every card gets the same width, and every card on a line the same height."""

    def __init__(self, narrowest: int, gap: int, most: int | None = None):
        """`most` is how many columns there can be at the widest."""
        super().__init__()
        self._most = most
        self._narrowest = narrowest
        self._items: list[QLayoutItem] = []
        self.setSpacing(gap)

    def set_cards(self, cards: Sequence[QWidget]) -> None:
        """Show exactly these, in this order. Cards that are already here stay as they are."""
        known = {item.widget() for item in self._items}
        for card in cards:
            if card not in known:
                self.addWidget(card)
        items = {item.widget(): item for item in self._items}
        self._items = [items[card] for card in cards]
        self.invalidate()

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
        heights = self._line_heights(width)
        return sum(heights) + self.spacing() * max(len(heights) - 1, 0)

    def minimumSize(self) -> QSize:
        return QSize(self._narrowest, 0)

    def sizeHint(self) -> QSize:
        return QSize(self._narrowest, self.heightForWidth(self._narrowest))

    def setGeometry(self, area: QRect) -> None:
        super().setGeometry(area)
        across, gap = self._across(area.width()), self.spacing()
        room = area.width() + gap
        top = area.top()
        for line, height in enumerate(self._line_heights(area.width())):
            for column, item in enumerate(self._items[line * across : (line + 1) * across]):
                left, right = column * room // across, (column + 1) * room // across - gap
                item.setGeometry(QRect(area.left() + left, top, right - left, height))
            top += height + gap

    def _across(self, width: int) -> int:
        fitting = max(1, (width + self.spacing()) // (self._narrowest + self.spacing()))
        return min(fitting, self._most or fitting)

    def _line_heights(self, width: int) -> list[int]:
        across = self._across(width)
        # The narrowest column of a line decides, so that no words are cut off in it.
        each = (width + self.spacing()) // across - self.spacing()
        heights = [_height_of(item, each) for item in self._items]
        return [max(heights[first : first + across]) for first in range(0, len(heights), across)]


def _height_of(item: QLayoutItem, width: int) -> int:
    return item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height()
