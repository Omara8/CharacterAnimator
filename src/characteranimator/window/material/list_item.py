"""One line of a list: a picture, a title with a note, and controls at the end."""

from collections.abc import Sequence

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPaintEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.card import Pressing, words_label
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.state_layer import StateLayer

ONE_LINE, TWO_LINES = 56, 72


class ListItem(Pressing, QFrame):
    """`pressed` is only sent when the line was made with `clickable=True`."""

    pressed = Signal()

    def __init__(
        self,
        title: str,
        note: str = "",
        leading: QWidget | None = None,
        trailing: Sequence[QWidget] = (),
        clickable: bool = False,
    ):
        super().__init__()
        self._title = words_label("", Type.BODY_LARGE, wrap=True)
        self._note = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._layer = StateLayer(self, scheme.ON_SURFACE) if clickable else None
        if clickable:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._note.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(self._title)
        words.addWidget(self._note)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(16)
        if leading:
            layout.addWidget(leading, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(words, 1)
        for control in trailing:
            layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_words(title, note)

    def set_words(self, title: str, note: str = "") -> None:
        self._title.setText(title)
        self._note.setText(note)
        self._note.setVisible(bool(note))
        upright = Qt.AlignmentFlag.AlignBottom if note else Qt.AlignmentFlag.AlignVCenter
        self._title.setAlignment(Qt.AlignmentFlag.AlignLeft | upright)
        self.setMinimumHeight(TWO_LINES if note else ONE_LINE)
        self.setAccessibleName(title)
        self.setAccessibleDescription(note)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._layer:
            super().mousePressEvent(event)
        else:
            event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._layer:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._layer:
            super().keyPressEvent(event)
        else:
            event.ignore()

    def paintEvent(self, _event: QPaintEvent) -> None:
        if not self._layer:
            return
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        self._layer.paint(painter, rounded(area, Corner.MEDIUM))
        ring = rounded(area.adjusted(1, 1, -1, -1), Corner.MEDIUM - 1)
        self._layer.paint_focus_ring(painter, ring)
