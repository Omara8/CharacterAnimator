"""How large a window opens, worked out from the screen it opens on."""

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QWidget

TITLE_BAR = 40


def fit_to_screen(window: QWidget, share: float = 0.8, smallest: float = 0.35) -> None:
    """Open `window` in the middle of its screen. It can still be resized.

    `share` is how much of the free width and height it takes, `smallest` the least it can have.
    """
    free = window.screen().availableGeometry().adjusted(0, TITLE_BAR, 0, 0)
    window.setMinimumSize(free.size() * smallest)
    place = QRect(free.topLeft(), free.size() * share)
    place.moveCenter(free.center())
    window.setGeometry(place)
