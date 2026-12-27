"""The first start: welcome, download what is missing, check the PC, choose the first things."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QWidget

from characteranimator.window.first_start_check import CheckStep
from characteranimator.window.first_start_fix import FixStep
from characteranimator.window.first_start_get import GetStep
from characteranimator.window.first_start_setup import SetupStep
from characteranimator.window.first_start_welcome import WelcomeStep
from characteranimator.window.health_monitor import HealthMonitor
from characteranimator.window.logo import logo
from characteranimator.window.material.page_stack import PageRoom, PageStack
from characteranimator.window.step_indicator import StepIndicator
from characteranimator.window.widgets import column, text
from characteranimator.window.window_size import fit_to_screen

STEP_NAMES = ("Welcome", "Download", "Check", "Fix", "Set up")
WELCOME, GET, CHECK, FIX, SETUP = range(5)


class FirstStartWindow(QMainWindow):
    finished = Signal()
    closed = Signal()

    def __init__(self, monitor: HealthMonitor, get: GetStep, setup: SetupStep):
        super().__init__()
        self.setWindowTitle("CharacterAnimator")
        fit_to_screen(self)
        self._monitor = monitor
        self._get = get
        self._is_finished = False
        self._indicator = StepIndicator(STEP_NAMES)
        self._steps = PageStack()
        welcome, check, fix = WelcomeStep(), CheckStep(monitor), FixStep(monitor)
        for step in (welcome, get, check, fix, setup):
            self._steps.addWidget(step)
        welcome.start.connect(self._show_downloads)
        welcome.skipped.connect(self._finish)
        get.done.connect(self._start_checking)
        get.skipped.connect(self._finish)
        get.brought.connect(setup.look)
        check.done.connect(self._after_check)
        fix.done.connect(lambda: self._show_step(SETUP))
        fix.skipped.connect(self._finish)
        fix.downloads_wanted.connect(self._show_downloads)
        setup.done.connect(self._finish)
        body = QWidget()
        body.setProperty("role", "page")
        layout = column(self._top_bar(), PageRoom(self._steps), gap=0)
        layout.setStretch(1, 1)
        body.setLayout(layout)
        self.setCentralWidget(body)
        self._show_step(WELCOME)

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        if not self._is_finished:
            self.closed.emit()

    def _top_bar(self) -> QWidget:
        drawing = QLabel()
        drawing.setPixmap(logo(32))
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(12)
        layout.addWidget(drawing)
        layout.addWidget(text("CharacterAnimator", "name"))
        layout.addStretch(1)
        layout.addWidget(self._indicator)
        return bar

    def _show_step(self, step: int) -> None:
        self._indicator.show_step(step)
        self._steps.show_page(self._steps.widget(step))

    def _show_downloads(self) -> None:
        self._show_step(GET)
        self._get.look()

    def _start_checking(self) -> None:
        self._show_step(CHECK)
        self._monitor.check_all()

    def _after_check(self) -> None:
        self._show_step(FIX if self._monitor.blockers else SETUP)

    def _finish(self) -> None:
        self._is_finished = True
        self.finished.emit()
        self.close()
