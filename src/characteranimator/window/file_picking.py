"""Asks for a file, starting where new files usually are."""

from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog, QWidget

START_FOLDERS = (
    QStandardPaths.StandardLocation.DownloadLocation,
    QStandardPaths.StandardLocation.DesktopLocation,
)


def start_folder() -> str:
    """The downloads folder, else the desktop. Empty, for the usual folder, when neither exists."""
    folders = (QStandardPaths.writableLocation(location) for location in START_FOLDERS)
    return next((folder for folder in folders if folder and Path(folder).is_dir()), "")


def choose_file(parent: QWidget, title: str, kinds: str) -> Path | None:
    """`kinds` is such as "Sound (*.wav *.mp3)". None when the dialog is cancelled."""
    chosen, _ = QFileDialog.getOpenFileName(parent, title, start_folder(), kinds)
    return Path(chosen) if chosen else None
