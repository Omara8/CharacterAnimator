"""Small coloured labels: what state something is in, notices, and filters."""

import re
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.card import colour_words, words_label
from characteranimator.window.material.painting import (
    rounded,
    smooth_painter,
)
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.theme import Tone

STATUS_HEIGHT = 28
TICK = 18
LONG_WORD = re.compile(r"[\\/]|[^\s\\/]{24}")


@dataclass(frozen=True)
class ToneLook:
    ground: str
    words: str
    drawing: Drawing


TONES = {
    Tone.GOOD: ToneLook(scheme.SUCCESS_CONTAINER, scheme.ON_SUCCESS_CONTAINER, Drawing.TICK),
    Tone.BAD: ToneLook(scheme.ERROR_CONTAINER, scheme.ON_ERROR_CONTAINER, Drawing.CROSS_RING),
    Tone.WARNING: ToneLook(scheme.WARNING_CONTAINER, scheme.ON_WARNING_CONTAINER, Drawing.WARNING),
    Tone.ACTIVE: ToneLook(scheme.PRIMARY_CONTAINER, scheme.ON_PRIMARY_CONTAINER, Drawing.CLOCK),
    Tone.QUIET: ToneLook(
        scheme.SURFACE_CONTAINER_HIGHEST, scheme.ON_SURFACE_VARIANT, Drawing.DASH_RING
    ),
}


class _Notice(QFrame):
    """A drawing and words on a coloured ground: never colour alone."""

    def __init__(self, words: str, tone: Tone, size: Type, drawing_size: int, wrap: bool):
        super().__init__()
        self._size, self._drawing_size = size, drawing_size
        self._ground = QColor(TONES[tone].ground)
        self._words = words
        self._drawing = QLabel()
        self._drawing.setStyleSheet("QLabel { background: transparent; border: 0; }")
        self._label = words_label("", size, wrap=wrap)
        self._parts = QHBoxLayout(self)
        self._parts.setSpacing(8)
        self._parts.addWidget(self._drawing)
        self._parts.addWidget(self._label, 1)
        self.show_words(words, tone)

    @property
    def words(self) -> str:
        return self._words

    def show_words(self, words: str, tone: Tone) -> None:
        look = TONES[tone]
        self._words = words
        self._ground = QColor(look.ground)
        self._drawing.setPixmap(picture(look.drawing, look.words, self._drawing_size, 2.4))
        self._label.setText(self._fitted(words))
        colour_words(self._label, self._size, look.words)
        self.setAccessibleName(words)
        self.update()

    def _fitted(self, words: str) -> str:
        return words

    def _fill(self, area: QRectF, corner: float) -> None:
        smooth_painter(self).fillPath(rounded(area, corner), self._ground)


class StatusChip(_Notice):
    """A pill, only as wide as its words even when there is more room."""

    def __init__(self, words: str, tone: Tone):
        super().__init__(words, tone, Type.LABEL_SMALL, 14, wrap=False)
        self._parts.setContentsMargins(10, 0, 12, 0)
        self._parts.setSpacing(6)
        self.setFixedHeight(STATUS_HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        width = min(self.width(), self.sizeHint().width())
        self._fill(QRectF(0, 0, width, self.height()), self.height() / 2)


class Banner(_Notice):
    """A notice over the full width; long words and paths continue on the next line."""

    def __init__(self, words: str, tone: Tone):
        super().__init__(words, tone, Type.BODY, 20, wrap=True)
        self._parts.setContentsMargins(16, 12, 16, 12)
        self._parts.setSpacing(12)
        for part in (self._drawing, self._label):
            part.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def show_words(self, words: str, tone: Tone) -> None:
        super().show_words(words, tone)
        self._keep_low()

    def resizeEvent(self, _event: QResizeEvent) -> None:
        self._keep_low()

    def paintEvent(self, _event: QPaintEvent) -> None:
        self._fill(QRectF(self.rect()), Corner.MEDIUM)

    def _keep_low(self) -> None:
        """Never higher than its words need, however much room there is."""
        self.setMaximumHeight(self.heightForWidth(self.width()))

    def _fitted(self, words: str) -> str:
        """With an invisible mark wherever a very long word may be broken."""
        return LONG_WORD.sub("\\g<0>\u200b", words)
