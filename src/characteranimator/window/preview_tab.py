"""A quick, small version of the video, to judge the movements before the full one is made."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QStackedWidget, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    Job,
    JobEvent,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobRequest,
    JobStarted,
    JobStopped,
    StageProgress,
    StageStarted,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.preview import Preview, read_preview
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.videos import VideoLibrary
from characteranimator.window.background import Background
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import TITLES, JobEvents
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner, StatusChip
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.theme import Tone
from characteranimator.window.video_player import VideoPlayer
from characteranimator.window.widgets import button, column, error_words, row, text

ABOUT = "Small and quick, with the voice. The steps before filming run first when they have to."
BAR_WIDTH = 320


@dataclass(frozen=True)
class Filmed:
    """What the preview is of: a video, or one layer of a video."""

    videos: VideoLibrary  # the one that holds it
    choices: VideoChoices
    name: str
    request: JobRequest  # makes the preview

    def read(self) -> Preview:
        return read_preview(self.videos.get(self.name), self.choices.settings(self.name))


class PreviewTab(QWidget):
    def __init__(
        self,
        videos: VideoLibrary,
        choices: VideoChoices,
        jobs: JobRunner,
        events: JobEvents,
        background: Background,
        needs: NeedsCard,
    ):
        super().__init__()
        self._videos = videos
        self._choices = choices
        self._jobs = jobs
        self._background = background
        self._needs = needs
        needs.changed.connect(self._allow)
        self._filmed: Filmed | None = None
        self._job: Job | None = None
        self._make = button("Make a quick preview", self._start, Look.FILLED, Drawing.PLAY)
        self._again = button("Make it again", self._start, Look.TONAL, Drawing.AGAIN)
        self._stop = button("Stop", self._ask_to_stop, Look.TONAL, Drawing.STOP)
        self._step = StatusChip("", Tone.ACTIVE)
        self._bar = LinearProgress()
        self._bar.setAccessibleName("Preview")
        self._bar.setFixedWidth(BAR_WIDTH)
        self._message = Banner("", Tone.QUIET)
        self._player = VideoPlayer()
        self._reading = QWidget()
        self._empty = ScrollArea(EmptyState(Drawing.PLAY, "No preview yet", ABOUT, self._make))
        self._working = ScrollArea(
            EmptyState(
                Drawing.CLAPPER,
                "Making the preview",
                "It appears here. You can keep using the app meanwhile.",
                self._progress(),
            )
        )
        self._ready = QWidget()
        about = row(text(ABOUT, "muted", wrap=True), self._again, gap=16)
        about.setStretch(0, 1)
        ready = column(gap=12)
        ready.addLayout(about)
        ready.addWidget(self._player, 1)
        self._ready.setLayout(ready)
        self._views = QStackedWidget()
        for view in (self._reading, self._empty, self._working, self._ready):
            self._views.addWidget(view)
        layout = column(self._message, self._needs, gap=12)
        layout.addWidget(self._views, 1)
        self.setLayout(layout)
        events.happened.connect(self._follow)

    def open_video(self, video: str) -> None:
        request = JobRequest(video, preview=True)
        self.open(Filmed(self._videos, self._choices, video, request))

    def open(self, filmed: Filmed) -> None:
        self._filmed = filmed
        self._message.hide()
        self._needs.open_video(filmed.name)
        self._allow()
        self._player.release()
        self._views.setCurrentWidget(self._reading)
        current = self._jobs.current
        ours = [job for job in (current, *self._jobs.waiting) if job and self._is_ours(job)]
        self._show_job(ours[0] if ours else None)
        if ours and ours[0] == current:
            self._show_step("Running")
        self._refresh()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._filmed and not event.spontaneous():
            self._refresh()

    def hideEvent(self, event: QHideEvent) -> None:
        """An open file would keep its video from being renamed or deleted."""
        super().hideEvent(event)
        if event.spontaneous():  # the window was made small
            self._player.pause()
        else:
            self._player.release()

    def _allow(self) -> None:
        for each in (self._make, self._again):
            each.setEnabled(self._needs.is_clear)

    def _progress(self) -> QWidget:
        result = QWidget()
        layout = column(self._step, self._bar, self._stop, gap=16)
        for part in (self._step, self._bar, self._stop):
            layout.setAlignment(part, Qt.AlignmentFlag.AlignHCenter)
        result.setLayout(layout)
        return result

    def _refresh(self) -> None:
        filmed = self._filmed
        self._background.run(
            filmed.read,
            lambda preview: self._show_preview(filmed, preview),
            lambda error: self._say(error_words(error), Tone.BAD),
        )

    def _show_preview(self, filmed: Filmed, preview: Preview) -> None:
        if filmed != self._filmed or self._job or not self.isVisible():
            return
        if preview.file is None:
            self._views.setCurrentWidget(self._empty)
            return
        self._views.setCurrentWidget(self._ready)
        self._player.open(preview.file)
        if not preview.is_current:
            self._say("You changed the video after this preview was made.", Tone.WARNING)

    def _start(self) -> None:
        self._message.hide()
        self._player.release()  # Windows does not let an open file be replaced
        try:
            job = self._jobs.submit(self._filmed.request)
        except AppError as error:
            self._say(error_words(error), Tone.BAD)
            return
        self._show_job(job)

    def _ask_to_stop(self) -> None:
        self._stop.setEnabled(False)
        self._jobs.stop(self._job)

    def _show_job(self, job: Job | None) -> None:
        self._job = job
        self._stop.setEnabled(True)
        self._bar.set_fraction(0)
        self._step.show_words("Waiting for its turn", Tone.QUIET)
        if job:
            self._views.setCurrentWidget(self._working)

    def _show_step(self, words: str) -> None:
        """How far it is becomes known with the first progress."""
        self._step.show_words(words, Tone.ACTIVE)
        self._bar.set_busy(True)

    def _is_ours(self, job: Job) -> bool:
        return self._filmed is not None and job.request == self._filmed.request

    def _follow(self, event: JobEvent) -> None:
        if not self._is_ours(event.job):
            return
        match event:
            case JobStarted():
                self._show_step("Running")
            case StageStarted(_, stage):
                self._show_step(TITLES[stage])
            case StageProgress(_, _, fraction):
                self._bar.set_fraction(fraction)
            case JobFinished() | JobNeedsApproval() | JobStopped() | JobFailed():
                self._end(event)

    def _end(self, event: JobEvent) -> None:
        self._show_job(None)
        match event:
            case JobNeedsApproval(_, stage):
                self._say(f"{TITLES[stage]} waits for approval", Tone.WARNING)
            case JobStopped():
                self._say("Stopped. There is no new preview.", Tone.QUIET)
            case JobFailed(_, message, fix):
                self._say(f"{message}. {fix}" if fix else message, Tone.BAD)
        self._refresh()

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()
