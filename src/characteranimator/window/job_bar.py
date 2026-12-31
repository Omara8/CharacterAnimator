"""The bar below every screen: what is being made, and how far it is. Hidden until needed."""

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.job_events import (
    Job,
    JobEvent,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobStarted,
    JobStopped,
    LayerStarted,
    StageProgress,
    StageStarted,
)
from characteranimator.app.preview import PREVIEW_STEP
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import IconButton
from characteranimator.window.material.card import Card
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.steps import STEPS
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row, text

TITLES = {step: title for step, (title, _) in STEPS.items()} | {PREVIEW_STEP: "Preview"}
SIDE, ABOVE, BELOW = 24, 8, 16  # free space around the card


class JobEvents(QObject):
    """Carries job news from the job's thread to the window's thread."""

    happened = Signal(object)


class JobBar(QWidget):
    """Slides in when a job starts. The result stays until it is closed."""

    def __init__(self, events: JobEvents, stop: Callable[[Job], None]):
        super().__init__()
        self._stop = stop
        self._job: Job | None = None
        self._result = StatusChip("", Tone.QUIET)
        self._title, self._step = text("", "heading", wrap=True), text("", "muted", wrap=True)
        self._line = LinearProgress()
        self._percent = text("", "name")
        self._percent.setFixedWidth(44)
        self._percent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._stop_button = button("Stop", self._ask_to_stop, drawing=Drawing.STOP)
        self._close_button = IconButton(Drawing.CROSS, "Close this message")
        self._close_button.clicked.connect(self._slide_out)
        layout = row(self._result, gap=16)
        layout.addLayout(column(self._title, self._step, gap=2), 2)
        layout.addWidget(self._line, 3)
        for part in (self._percent, self._stop_button, self._close_button):
            layout.addWidget(part)
        self._card = Card(layout, "elevated")
        self._card.setParent(self)
        self._way = Motion(self, self._place, Speed.MEDIUM, Curve.ENTER)
        self._way.finished.connect(self._hide_when_out)
        self.hide()
        events.happened.connect(self.show_event)

    def show_event(self, event: JobEvent) -> None:
        video = event.job.request.video
        what = f"The preview of {video}" if event.job.request.preview else video
        match event:
            case JobStarted(job):
                self._begin(job, what)
            case _ if self._job and event.job != self._job:
                return  # another one, stopped while it waited for its turn
            case LayerStarted(_, _, number, count):
                self._title.setText(f"{what}, layer {number} of {count}")
                self._show_step("Getting ready")
            case StageStarted(_, stage):
                self._show_step(TITLES[stage])
            case StageProgress(_, stage, fraction):
                self._step.setText(TITLES[stage])
                self._percent.setText(f"{fraction:.0%}")
                self._line.set_fraction(fraction)
            case JobFinished():
                self._end("Done", Tone.GOOD, f"{what} is finished")
            case JobNeedsApproval():
                self._end("Needs approval", Tone.WARNING, f"{video} is waiting for you")
            case JobStopped():
                self._end("Stopped", Tone.QUIET, f"{what} was stopped")
            case JobFailed(_, message):
                self._end("Failed", Tone.BAD, video, message)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._place(self._way.now)

    def _begin(self, job: Job, title: str) -> None:
        self._job = job
        self._title.setText(title)
        self._show_step("Getting ready")
        self._stop_button.setEnabled(True)
        self._show_running(True)

    def _show_step(self, title: str) -> None:
        """A step that just began: nobody knows yet how far it is."""
        self._step.setText(title)
        self._percent.setText("")
        self._line.set_fraction(0)
        self._line.set_busy(True)

    def _end(self, word: str, tone: Tone, title: str, note: str = "") -> None:
        self._job = None
        self._result.show_words(word, tone)
        self._title.setText(title)
        self._step.setText(note)
        self._show_running(False)

    def _show_running(self, running: bool) -> None:
        for part in (self._line, self._percent, self._stop_button):
            part.setVisible(running)
        for part in (self._result, self._close_button):
            part.setVisible(not running)
        self._step.setVisible(bool(self._step.text()))
        self.show()
        self._place(self._way.now)
        self._way.glide_to(1)

    def _ask_to_stop(self) -> None:
        self._stop_button.setEnabled(False)
        self._stop(self._job)

    def _slide_out(self) -> None:
        self._way.glide_to(0)

    def _place(self, way: float) -> None:
        """0 is out of the window, 1 is completely there."""
        width = max(0, self.width() - 2 * SIDE)
        layout = self._card.layout()
        layout.activate()
        height = layout.totalHeightForWidth(width)
        self._card.setGeometry(SIDE, ABOVE, width, height)
        self.setFixedHeight(round(way * (ABOVE + height + BELOW)))

    def _hide_when_out(self) -> None:
        if not self._way.now:
            self.hide()
