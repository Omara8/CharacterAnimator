"""Asks for the pictures of a 2D puppet: many at once, or the folder they are in."""

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPaintEvent, QPen
from PySide6.QtWidgets import QFileDialog, QFrame, QVBoxLayout, QWidget

from characteranimator.puppet.keyer import EXTENSIONS
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.painting import rounded, smooth_painter
from characteranimator.window.material.scheme import Corner
from characteranimator.window.widgets import button, row

LINE = 1.5


class PictureInvitation(QFrame):
    """The large area a new puppet starts with."""

    chosen = Signal(list)  # files and folders, as paths

    def __init__(self):
        super().__init__()
        buttons = QWidget()
        buttons.setLayout(
            row(
                button("Pictures…", self._ask_pictures, Look.FILLED),
                button("Folder…", self._ask_folder),
            )
        )
        invitation = EmptyState(
            Drawing.UPLOAD,
            "Drop the pictures or their folder here",
            "One part in each picture, in its own place, all of the same size, "
            "on flat green or see-through.",
            buttons,
        )
        QVBoxLayout(self).addWidget(invitation)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        shape = rounded(QRectF(self.rect()).adjusted(1, 1, -1, -1), Corner.LARGE)
        painter.fillPath(shape, QColor(scheme.SURFACE_CONTAINER_LOW))
        painter.strokePath(shape, QPen(QColor(scheme.OUTLINE), LINE, Qt.PenStyle.DashLine))

    def _ask_pictures(self) -> None:
        if chosen := ask_pictures(self):
            self.chosen.emit(chosen)

    def _ask_folder(self) -> None:
        if chosen := ask_folder(self):
            self.chosen.emit(chosen)


def ask_pictures(parent: QWidget) -> list[Path]:
    kinds = " ".join(f"*{suffix}" for suffix in sorted(EXTENSIONS))
    chosen, _ = QFileDialog.getOpenFileNames(
        parent, "Choose the pictures", filter=f"Pictures ({kinds})"
    )
    return [Path(file) for file in chosen]


def ask_folder(parent: QWidget) -> list[Path]:
    chosen = QFileDialog.getExistingDirectory(parent, "Choose the folder with the pictures")
    return [Path(chosen)] if chosen else []


def pictures_and_folders(paths: list[Path]) -> list[Path]:
    return [path for path in paths if path.is_dir() or path.suffix.lower() in EXTENSIONS]
