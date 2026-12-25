"""The buttons that go with a health item: open its download page, browse to it, re-check it."""

import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QPushButton, QWidget

from characteranimator.app.health import HealthItem, HealthReport, PlaceKind
from characteranimator.doctor.status import Status
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button

# Other systems do not mark programs by an ending, so there every file can be chosen.
PROGRAMS = "Programs (*.exe)" if sys.platform == "win32" else ""


def look_of(report: HealthReport) -> tuple[str, Tone]:
    """The word and the colour for a result. Something optional is never shown as an alarm."""
    if report.status is Status.READY:
        return "Ready", Tone.GOOD
    if report.status is Status.NOT_FULLY_READY:
        return "Not fully ready", Tone.WARNING if report.item.required else Tone.QUIET
    return ("Missing", Tone.BAD) if report.item.required else ("Missing, optional", Tone.QUIET)


def fixing_buttons(item: HealthItem, monitor: HealthMonitor, window: QWidget) -> list[QPushButton]:
    """What helps when `item` is not ready."""
    buttons = []
    if item.download_page:
        page = QUrl(item.download_page)
        buttons.append(
            button(
                "Open download page",
                lambda: QDesktopServices.openUrl(page),
                Look.TONAL,
                Drawing.OPEN_OUT,
            )
        )
    if item.place:
        browse = button(
            "Browse…", lambda: browse_for(item, monitor, window), Look.OUTLINED, Drawing.FOLDER
        )
        buttons.append(browse)
    buttons.append(button("Re-check", lambda: monitor.check(item), Look.TEXT, Drawing.AGAIN))
    return buttons


def browse_for(item: HealthItem, monitor: HealthMonitor, window: QWidget) -> None:
    """Let the user point at a program or folder, and use it."""
    title = f"Where is {item.title}?"
    if item.place.kind is PlaceKind.FOLDER:
        chosen = QFileDialog.getExistingDirectory(window, title)
    else:
        chosen, _ = QFileDialog.getOpenFileName(window, title, filter=PROGRAMS)
    if chosen:
        monitor.use_place(item, Path(chosen))
