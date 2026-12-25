"""The small building blocks every screen is made of."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QRect, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLayout, QVBoxLayout, QWidget

from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Button, Look


def text(words: str, role: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(words)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", role)
    label.setWordWrap(wrap)
    return label


def breakable(path: str) -> str:
    """Lets a long path continue on the next line, by an invisible mark after each folder."""
    return path.replace("\\", "\\\u200b").replace("/", "/\u200b").replace("-", "-\u200b")


def error_words(error: Exception) -> str:
    """What went wrong and, when it is known, what to do about it."""
    fix = getattr(error, "fix", "")
    return f"{error}. {fix}." if fix else str(error)


def empty(layout: QLayout) -> None:
    """Take every widget out of a layout and throw it away."""
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget:
            widget.deleteLater()


def button(
    words: str,
    on_click: Callable[[], object],
    look: Look = Look.OUTLINED,
    drawing: Drawing | None = None,
) -> Button:
    result = Button(words, look, drawing)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    result.clicked.connect(lambda _checked: on_click())
    return result


def open_outside(path: Path) -> None:
    """Open a file or folder in the program Windows uses for it."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def row(*parts: QWidget | None, gap: int = 10) -> QHBoxLayout:
    """Side by side. None is a gap that takes all the free room."""
    return _fill(QHBoxLayout(), parts, gap)


class Column(QVBoxLayout):
    """Never squeezes its parts: with too little room, as while one unfolds, the end is cut off."""

    def setGeometry(self, area: QRect) -> None:
        if self.hasHeightForWidth():
            least = self.minimumHeightForWidth(area.width())
        else:
            least = self.minimumSize().height()
        area.setHeight(max(area.height(), least))
        super().setGeometry(area)


def column(*parts: QWidget | None, gap: int = 8) -> Column:
    return _fill(Column(), parts, gap)


def _fill[Box: (QHBoxLayout, Column)](
    layout: Box, parts: tuple[QWidget | None, ...], gap: int
) -> Box:
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(gap)
    for part in parts:
        if part is None:
            layout.addStretch(1)
        else:
            layout.addWidget(part)
    return layout


def sign(drawing: Drawing, size: int = 24) -> QLabel:
    """A small drawing beside words."""
    result = QLabel()
    result.setPixmap(picture(drawing, scheme.ON_SURFACE_VARIANT, size, 1.8))
    return result
