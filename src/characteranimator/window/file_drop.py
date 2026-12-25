"""Places where a file can be dropped, and the area that asks for one."""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDropEvent,
    QMouseEvent,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.card import words_label
from characteranimator.window.material.motion import Motion
from characteranimator.window.material.painting import mix, rounded, smooth_painter
from characteranimator.window.material.scheme import Corner, Type

DRAWING = 36
DASHES = [5.0, 4.0]  # line and gap, counted in line widths
THIN, THICK = 1.5, 2.5


class DropTarget(QFrame):
    """Takes one file of the right kind, and lights up while one is held over it."""

    dropped = Signal(Path)

    def __init__(self, suffixes: tuple[str, ...], ground: str, border: str):
        super().__init__()
        self._suffixes = suffixes
        self._ground, self._border = QColor(ground), QColor(border)
        self._light = Motion(self, lambda _value: self.update())
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self._file_in(event):
            self._light.glide_to(1)
            event.acceptProposedAction()

    def dragLeaveEvent(self, _event: QDragLeaveEvent) -> None:
        self._light.glide_to(0)

    def dropEvent(self, event: QDropEvent) -> None:
        self._light.glide_to(0)
        file = self._file_in(event)
        if file:
            event.acceptProposedAction()
            self.dropped.emit(file)

    def paintEvent(self, _event: QPaintEvent) -> None:
        light = self._light.now
        painter = smooth_painter(self)
        thickness = THIN + (THICK - THIN) * light
        inset = thickness / 2
        area = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        shape = rounded(area, Corner.LARGE)
        painter.fillPath(shape, mix(self._ground, QColor(scheme.PRIMARY_CONTAINER), light))
        line = QPen(mix(self._border, QColor(scheme.PRIMARY), light), thickness)
        line.setDashPattern(DASHES)
        painter.strokePath(shape, line)

    def _file_in(self, event: QDropEvent) -> Path | None:
        files = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        fits = len(files) == 1 and files[0].suffix.lower() in self._suffixes
        return files[0] if fits else None


class FileDrop(DropTarget):
    """Asks for a file. A click anywhere on it is a click on its `browse` button."""

    def __init__(self, suffixes: tuple[str, ...], title: str, note: str, browse: QPushButton):
        super().__init__(suffixes, scheme.SURFACE_CONTAINER, scheme.OUTLINE)
        self._browse = browse
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        drawing = QLabel()
        drawing.setPixmap(picture(Drawing.UPLOAD, scheme.PRIMARY, DRAWING, 1.6))
        drawing.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 20, 16, 20)
        layout.setSpacing(4)
        layout.addStretch(1)
        layout.addWidget(drawing)
        layout.addSpacing(4)
        for words, size, colour in (
            (title, Type.TITLE_MEDIUM, scheme.ON_SURFACE),
            (note, Type.BODY, scheme.ON_SURFACE_VARIANT),
        ):
            label = words_label(words, size, colour, wrap=True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        layout.addSpacing(8)
        layout.addWidget(browse, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.setAccepted(event.button() == Qt.MouseButton.LeftButton)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside:
            self._browse.click()
