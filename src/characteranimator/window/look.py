"""Gives the whole application its look, before the first window opens."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from characteranimator.window.logo import app_icon
from characteranimator.window.material import scheme
from characteranimator.window.theme import STYLE_SHEET

COLOURS = {
    QPalette.ColorRole.Window: scheme.SURFACE,
    QPalette.ColorRole.WindowText: scheme.ON_SURFACE,
    QPalette.ColorRole.Base: scheme.SURFACE_CONTAINER_LOW,
    QPalette.ColorRole.Text: scheme.ON_SURFACE,
    QPalette.ColorRole.Button: scheme.SURFACE_CONTAINER_HIGH,
    QPalette.ColorRole.ButtonText: scheme.ON_SURFACE,
    QPalette.ColorRole.Highlight: scheme.PRIMARY_CONTAINER,
    QPalette.ColorRole.HighlightedText: scheme.ON_PRIMARY_CONTAINER,
    QPalette.ColorRole.Link: scheme.PRIMARY,
    QPalette.ColorRole.LinkVisited: scheme.PRIMARY,
}


def apply_look(application: QApplication) -> None:
    application.setWindowIcon(app_icon())
    application.setStyle("Fusion")
    palette = application.palette()
    for role, colour in COLOURS.items():
        palette.setColor(role, QColor(colour))
    application.setPalette(palette)
    application.setStyleSheet(STYLE_SHEET)
