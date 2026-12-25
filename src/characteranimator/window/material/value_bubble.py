"""The bubble above a slider that tells its value while it is moved."""

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, words_width
from characteranimator.window.material.pressable import draw_words
from characteranimator.window.material.scheme import Type

HEIGHT = 32
PADDING = 14
NARROWEST = 48
ABOVE = 4


class ValueBubble(QWidget):
    """A small window of its own, because a playing video would cover anything else."""

    def __init__(self, parent: QWidget):
        super().__init__(
            parent,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._words = ""
        self._shown = Motion(self, lambda _value: self.update(), Speed.QUICK)
        self._shown.finished.connect(self._hide_when_gone)

    @property
    def words(self) -> str:
        return self._words

    def tell(self, words: str, over: QPoint) -> None:
        """Show the words above a place on the screen."""
        self._words = words
        width = max(words_width(words, Type.LABEL) + 2 * PADDING, NARROWEST)
        self.setFixedSize(width, HEIGHT)
        self.move(over.x() - width // 2, over.y() - HEIGHT - ABOVE)
        self.update()
        self.show()
        self._shown.glide_to(1)

    def leave(self) -> None:
        self._shown.glide_to(0)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setOpacity(self._shown.now)
        area = QRectF(self.rect())
        painter.fillPath(rounded(area, HEIGHT / 2), QColor(scheme.INVERSE_SURFACE))
        colour = QColor(scheme.INVERSE_ON_SURFACE)
        draw_words(painter, area, self._words, Type.LABEL, colour, Qt.AlignmentFlag.AlignHCenter)

    def _hide_when_gone(self) -> None:
        if not self._shown.now:
            self.hide()
