"""The left side of the window: the app's name, the menu, and the licence below it."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from characteranimator.window.logo import logo
from characteranimator.window.material import scheme
from characteranimator.window.material.navigation import NARROW, WIDE, NavigationMenu
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import row, text

LOGO = 32


class SideMenu(QWidget):
    """Holds the menu; the window itself listens to it."""

    def __init__(self, menu: NavigationMenu):
        super().__init__()
        self._menu = menu
        drawing = QLabel()
        drawing.setPixmap(logo(LOGO))
        self._name = text("CharacterAnimator", "name")
        self._heading = row(drawing, self._name, None, gap=12)
        self._licence = text("Works offline. Open source, MIT licence.", "faint", wrap=True)
        self._licence.setContentsMargins(24, 0, 24, 16)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(self._heading)
        layout.addWidget(self._scrolling(menu), 1)
        layout.addWidget(self._licence)
        self.set_narrow(False)

    def set_narrow(self, narrow: bool) -> None:
        self._menu.set_narrow(narrow)
        self.setFixedWidth(NARROW if narrow else WIDE)
        self._name.setVisible(not narrow)
        side = (NARROW - LOGO) // 2 if narrow else 20
        self._heading.setContentsMargins(side, 20, 0, 20)
        self._licence.setVisible(not narrow)

    def _scrolling(self, menu: NavigationMenu) -> ScrollArea:
        """For a very low window. The menu is too narrow to give a scroll bar any room."""
        result = ScrollArea(menu)
        result.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        result.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return result

    def paintEvent(self, _event: QPaintEvent) -> None:
        QPainter(self).fillRect(self.rect(), scheme.SURFACE_CONTAINER_LOW)
