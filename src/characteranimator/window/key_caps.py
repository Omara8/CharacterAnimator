"""Keys drawn as the caps of a keyboard."""

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, smooth_painter, words_width
from characteranimator.window.material.pressable import draw_words
from characteranimator.window.material.scheme import Type

NOT_SET = "Not set"
HEIGHT, SIDE, GAP = 26, 10, 8
CORNER, THICKNESS = 6, 2


class KeyCaps(QWidget):
    """One cap for each key, or the words "Not set"."""

    def __init__(self):
        super().__init__()
        self._keys: list[str] = []
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def show_keys(self, keys: str | None) -> None:
        """Keys as they are written in the settings, such as "Ctrl+Alt+K"."""
        self._keys = keys.split("+") if keys else []
        self.setAccessibleName(keys or NOT_SET)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        if not self._keys:
            return QSize(words_width(NOT_SET, Type.BODY), HEIGHT)
        return QSize(sum(map(_width, self._keys)) + GAP * (len(self._keys) - 1), HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        if not self._keys:
            colour = QColor(scheme.ON_SURFACE_VARIANT)
            draw_words(painter, QRectF(self.rect()), NOT_SET, Type.BODY, colour)
            return
        left = 0
        for key in self._keys:
            cap = QRectF(left, 0, _width(key), HEIGHT)
            painter.fillPath(rounded(cap, CORNER), QColor(scheme.OUTLINE_VARIANT))
            top = cap.adjusted(0, 0, 0, -THICKNESS)
            painter.fillPath(rounded(top, CORNER), QColor(scheme.SURFACE_CONTAINER_HIGHEST))
            words = top.adjusted(SIDE, 0, 0, 0)
            draw_words(painter, words, key, Type.LABEL_SMALL, QColor(scheme.ON_SURFACE))
            left += _width(key) + GAP


def _width(key: str) -> int:
    return words_width(key, Type.LABEL_SMALL) + 2 * SIDE
