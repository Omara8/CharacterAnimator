"""One line of words that ends in dots when there is no room for all of them."""

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import smooth_painter, words_width
from characteranimator.window.material.pressable import draw_words
from characteranimator.window.material.scheme import Type

SMALLEST = 48
LINE_HEIGHT = 1.4  # times the size of the letters


class ShortText(QWidget):
    """The whole text is in the tooltip while it is cut off."""

    def __init__(self, words: str, size: Type, colour: str = scheme.ON_SURFACE):
        super().__init__()
        self._size, self._colour = size, QColor(colour)
        self._words = ""
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.set_words(words)

    @property
    def words(self) -> str:
        return self._words

    def set_words(self, words: str) -> None:
        self._words = words
        self.setAccessibleName(words)
        self._tell_the_rest()
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(self._wanted_width(), round(LINE_HEIGHT * self._size.pixels))

    def minimumSizeHint(self) -> QSize:
        return QSize(min(SMALLEST, self._wanted_width()), self.sizeHint().height())

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self._tell_the_rest()

    def paintEvent(self, _event: QPaintEvent) -> None:
        with smooth_painter(self) as painter:
            draw_words(painter, QRectF(self.rect()), self._drawn(), self._size, self._colour)

    def _wanted_width(self) -> int:
        return words_width(self._drawn(), self._size)

    def _drawn(self) -> str:
        """A single "&" would be taken for the mark of a shortcut."""
        return self._words.replace("&", "&&")

    def _tell_the_rest(self) -> None:
        self.setToolTip(self._words if self.width() < self._wanted_width() else "")
