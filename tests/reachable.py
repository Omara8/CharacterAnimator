"""Whether every button in a window can be reached: seen, or scrolled to."""

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QLineEdit, QScrollArea, QWidget

SIZES = [(680, 380), (880, 480), (1000, 640), (1280, 800), (1920, 1000), (2560, 1360)]
LEAST_TO_SCROLL_IN = 24  # pixels; less than this is no use


def settle():
    for _ in range(4):
        QApplication.processEvents()


def cut_off(widget: QWidget) -> str:
    """Why `widget` cannot be reached, or nothing. A scrolling place shows all it can scroll to."""
    area, inside = widget.rect(), widget
    while not inside.isWindow():
        parent = inside.parentWidget()
        scroller = parent.parentWidget() if parent else None
        area = QRect(inside.mapTo(parent, area.topLeft()), area.size())
        if isinstance(scroller, QScrollArea) and scroller.viewport() is parent:
            never = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            if scroller.horizontalScrollBarPolicy() == never and area.right() >= parent.width():
                return f"wider than its scrolling place: {area}"
            if parent.height() < LEAST_TO_SCROLL_IN:
                return f"its scrolling place is only {parent.height()} high"
            area = parent.rect()
        elif not parent.rect().contains(area):
            return f"{area} is outside {type(parent).__name__} {parent.size()}"
        inside = parent
    return ""


def lost_parts(window: QWidget) -> dict[str, str]:
    parts = [*window.findChildren(QAbstractButton), *window.findChildren(QLineEdit)]
    return {
        f"{part.metaObject().className()} '{part.text()}'": reason
        for part in parts
        if part.isVisible() and (reason := cut_off(part))
    }


def assert_reachable(window: QWidget, where: str, resized: QWidget | None = None) -> None:
    """At every size of the window, or of `resized` when that one decides."""
    lost = {}
    for size in SIZES:
        (resized or window).resize(*size)
        settle()
        if parts := lost_parts(window):
            lost[size] = parts
    assert not lost, f"{where}: {lost}"
