"""Small square pictures of characters, drawn when they are first needed."""

from pathlib import Path
from threading import Lock

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPaintEvent
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from characteranimator.app.characters import Character
from characteranimator.app.portraits import PORTRAIT_FILE, Portraits
from characteranimator.window.background import Background
from characteranimator.window.figure import bust, fill
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner
from characteranimator.window.rounded_picture import paint_rounded

ABOVE_HEAD = 0.15  # of the square, over the drawing of a person


class Face(QWidget):
    """A drawing of a person stands in while there is no picture."""

    def __init__(self, size: int):
        super().__init__()
        self._image = QImage()
        self._shown: tuple[Path, int] | None = None  # the file, and when it was written
        self.character: str | None = None
        self.setFixedSize(size, size)

    def show_file(self, file: Path) -> None:
        """The same file again changes nothing. One that is not there shows the drawing."""
        version = (file, file.stat().st_mtime_ns) if file.is_file() else None
        if version != self._shown:
            self._shown = version
            self._image = QImage(str(file)) if version else QImage()
            self.update()

    def clear(self) -> None:
        self.character, self._shown, self._image = None, None, QImage()
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        shape = rounded(area, Corner.SMALL)
        painter.fillPath(shape, QColor(scheme.SURFACE_CONTAINER_HIGHEST))
        if self._image.isNull():
            painter.setClipPath(shape)
            above = ABOVE_HEAD * area.height()
            fill(painter, bust(area.adjusted(0, above, 0, 0)), scheme.OUTLINE)
        else:
            paint_rounded(painter, area, self._image, Corner.SMALL)


class Faces:
    """Draws the picture of a character away from the window, one at a time."""

    def __init__(self, portraits: Portraits, background: Background):
        self._portraits = portraits
        self._background = background
        self._drawing = Lock()

    def show(self, character: Character | None, face: Face) -> None:
        if character is None:
            face.clear()
            return
        face.character = character.id
        face.show_file(character.folder / PORTRAIT_FILE)

        def draw() -> Path:
            with self._drawing:
                return self._portraits.of(character)

        def show(file: Path) -> None:
            if isValid(face) and face.character == character.id:
                face.show_file(file)

        self._background.run(draw, show, lambda _error: None)
