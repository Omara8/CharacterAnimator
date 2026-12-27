"""The main window: the menu, the bar on top, the open screen and the job bar."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QWidget

from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import JobBar
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner, StatusChip
from characteranimator.window.material.navigation import NavigationMenu
from characteranimator.window.material.page_stack import PageRoom, PageStack
from characteranimator.window.side_menu import SideMenu
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text
from characteranimator.window.window_size import fit_to_screen

NARROW_BELOW = 1150  # a window narrower than this gets the narrow menu


@dataclass(frozen=True)
class Screen:
    title: str
    subtitle: str
    drawing: Drawing
    page: QWidget
    offers_setup: Callable[[], bool] = lambda: False  # what is missing, right where it is needed


class MainWindow(QMainWindow):
    closed = Signal()

    def __init__(
        self,
        screens: list[Screen],
        health: Screen,
        monitor: HealthMonitor,
        jobs: JobBar,
        offer_download: Callable[[QWidget], bool] = lambda _window: False,
    ):
        """`health` is one of the `screens`: the warnings lead to it.

        `offer_download` offers what is missing, and says whether there was anything to offer.
        """
        super().__init__()
        self.setWindowTitle("CharacterAnimator")
        self._screens = screens
        self._health = health
        self._monitor = monitor
        self._offer_download = offer_download
        self._title, self._subtitle = text("", "huge"), text("", "muted")
        self._light = StatusChip("Checking", Tone.ACTIVE)
        self._warning = Banner("", Tone.WARNING)
        self._fix = button("Set up", self._set_up, Look.TONAL)
        self._warning_row = QWidget()
        self._warning_row.setLayout(row(self._warning, self._fix))
        self._warning_row.layout().setContentsMargins(24, 0, 24, 8)
        self._warning_row.layout().setStretch(0, 1)
        self._warning_row.hide()
        self._pages = PageStack()
        for screen in screens:
            self._pages.addWidget(screen.page)
        self._menu = NavigationMenu([(screen.title, screen.drawing) for screen in screens])
        self._menu.picked.connect(self._open_picked)
        self._side = SideMenu(self._menu)
        content = column(self._top_bar(), self._warning_row, PageRoom(self._pages), jobs, gap=0)
        content.setStretch(2, 1)
        body = QWidget()
        body.setProperty("role", "page")
        layout = row(self._side, gap=0)
        layout.addLayout(content, 1)
        body.setLayout(layout)
        self.setCentralWidget(body)
        fit_to_screen(self)
        monitor.changed.connect(self._show_health)
        monitor.checking.connect(self._show_health)
        self.open_screen(screens[0])
        self._show_health()

    @property
    def screens(self) -> list[Screen]:
        return self._screens

    def open_screen(self, screen: Screen) -> None:
        self._title.setText(screen.title)
        self._subtitle.setText(screen.subtitle)
        self._menu.choose(self._screens.index(screen))
        self._fix.setVisible(screen is not self._health)
        glide = not (_shows_video(self._pages.currentWidget()) or _shows_video(screen.page))
        self._pages.show_page(screen.page, glide)
        self.show_warning()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._side.set_narrow(self.width() < NARROW_BELOW)

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        self.closed.emit()

    def show_warning(self) -> None:
        """Not on a page that offers the same itself."""
        page = self._pages.currentWidget()
        screen = next(each for each in self._screens if each.page is page)
        self._warning_row.setVisible(bool(self._monitor.blockers) and not screen.offers_setup())

    def _set_up(self) -> None:
        if not self._offer_download(self):
            self.open_screen(self._health)

    def _open_picked(self, index: int) -> None:
        self.open_screen(self._screens[index])

    def _top_bar(self) -> QWidget:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(16)
        layout.addWidget(self._title)
        layout.addWidget(self._subtitle, 1, Qt.AlignmentFlag.AlignBottom)
        self._subtitle.setContentsMargins(0, 0, 0, 5)  # on the same line as the large title
        layout.addWidget(self._light)
        return bar

    def _show_health(self) -> None:
        blockers = self._monitor.blockers
        if blockers:
            names = ", ".join(report.item.title for report in blockers)
            self._warning.show_words(f"Still needed to make videos: {names}.", Tone.WARNING)
            self._light.show_words("Setup not finished", Tone.WARNING)
        elif self._monitor.is_checking or not self._monitor.reports:
            self._light.show_words("Checking", Tone.ACTIVE)
        else:
            self._light.show_words("Ready to make videos", Tone.GOOD)
        self.show_warning()
        self._menu.set_badge(self._screens.index(self._health), bool(blockers))


def _shows_video(page: QWidget) -> bool:
    """A playing picture cannot be part of a page that glides."""
    return any(video.isVisibleTo(page) for video in page.findChildren(QVideoWidget))
