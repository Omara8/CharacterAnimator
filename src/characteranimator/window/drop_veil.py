"""Lets files be dropped anywhere on a screen, and shows that it takes them."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QDropEvent, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, tint, type_font
from characteranimator.window.material.pressable import draw_drawing
from characteranimator.window.material.scheme import Corner, Type

DIMMED = 0.85
DRAWING = 40


def paths_in(event: QDropEvent) -> list[Path]:
    return [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]


class DropVeil(QWidget):
    """Covers `host` while something it takes is held over it."""

    dropped = Signal(list)  # what `taken_from` left of the dropped files and folders

    def __init__(self, host: QWidget, words: str, taken_from: Callable[[list[Path]], list[Path]]):
        super().__init__(host)
        self._words = words
        self._taken_from = taken_from
        self._strength = Motion(self, lambda _value: self.update(), Speed.SHORT)
        self._strength.finished.connect(self._hide_when_gone)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        host.setAcceptDrops(True)
        host.installEventFilter(self)

    def eventFilter(self, host: QObject, event: QEvent) -> bool:
        match event.type():
            case QEvent.Type.Resize:
                self.resize(host.size())
            case QEvent.Type.DragEnter if self._taken_from(paths_in(event)):
                event.acceptProposedAction()
                self.resize(host.size())
                self.show()
                self.raise_()
                self._strength.glide_to(1)
                return True
            case QEvent.Type.DragLeave:
                self._strength.glide_to(0)
            case QEvent.Type.Drop:
                self._strength.glide_to(0)
                if taken := self._taken_from(paths_in(event)):
                    event.setDropAction(Qt.DropAction.CopyAction)
                    event.accept()
                    self.dropped.emit(taken)
                return True
        return False

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        painter.setOpacity(self._strength.now)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(area, Corner.LARGE)
        painter.fillPath(shape, tint(scheme.SURFACE_CONTAINER_LOWEST, DIMMED))
        painter.strokePath(shape, QPen(QColor(scheme.PRIMARY), 2, Qt.PenStyle.DashLine))
        middle = area.center()
        place = QRectF(middle.x() - DRAWING / 2, middle.y() - DRAWING, DRAWING, DRAWING)
        draw_drawing(painter, place, Drawing.UPLOAD, QColor(scheme.PRIMARY))
        painter.setFont(type_font(Type.TITLE_LARGE))
        painter.setPen(QColor(scheme.ON_SURFACE))
        below = QRectF(area.left(), middle.y() + 12, area.width(), 32)
        painter.drawText(below, Qt.AlignmentFlag.AlignCenter, self._words)

    def _hide_when_gone(self) -> None:
        if not self._strength.now:
            self.hide()
