"""What a place shows when there is nothing in it yet."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.card import words_label
from characteranimator.window.material.painting import smooth_painter
from characteranimator.window.material.scheme import Type

DISC = 96
DRAWING = 40
LINE_WIDTH = 420


class EmptyState(QWidget):
    """A drawing, a title, what to do about it and, when given, the button that does it."""

    def __init__(self, drawing: Drawing, title: str, words: str, action: QWidget | None = None):
        super().__init__()
        centre = Qt.AlignmentFlag.AlignHCenter
        self._title = words_label(title, Type.TITLE_LARGE, wrap=True)
        self._words = words_label(words, Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        inside = QWidget()
        inside.setMaximumWidth(LINE_WIDTH)
        across = QHBoxLayout(self)
        across.addWidget(inside)
        layout = QVBoxLayout(inside)
        layout.setContentsMargins(0, 24, 0, 24)
        layout.setSpacing(8)
        layout.addStretch(1)
        layout.addWidget(_Disc(drawing), 0, centre)
        layout.addSpacing(8)
        for label in (self._title, self._words):
            label.setAlignment(centre)
            layout.addWidget(label)
        if action:
            layout.addSpacing(16)
            layout.addWidget(action, 0, centre)
        layout.addStretch(1)

    def set_words(self, title: str, words: str) -> None:
        self._title.setText(title)
        self._words.setText(words)


class _Disc(QLabel):
    def __init__(self, drawing: Drawing):
        super().__init__()
        self._drawing = picture(drawing, scheme.ON_SECONDARY_CONTAINER, DRAWING, 1.8)
        self.setFixedSize(DISC, DISC)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(scheme.SECONDARY_CONTAINER))
        painter.drawEllipse(QRectF(self.rect()))
        edge = round((DISC - DRAWING) / 2)
        painter.drawPixmap(edge, edge, self._drawing)
