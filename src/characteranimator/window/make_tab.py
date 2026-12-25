"""Make the video: its steps, how far each one is, and the finished file."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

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
    LogLine,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.video_summary import Progress, summarise
from characteranimator.app.videos import Video, VideoLibrary
from characteranimator.window.background import Background
from characteranimator.window.details_part import DetailsPart
from characteranimator.window.finished_card import FinishedCard
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import JobEvents
from characteranimator.window.make_words import needed_steps, plan_words
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card, words_label
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.step_list import StepList
from characteranimator.window.steps import STEPS
from characteranimator.window.theme import Tone
from characteranimator.window.watching import watch
from characteranimator.window.widgets import button, column, error_words, open_outside, row

WIDEST = 840
WAITS_FOR_ITS_TURN = "It starts when the one before it is finished."
RUNS = "You can keep using the app meanwhile."


class MakeTab(QWidget):
    changed = Signal()

    def __init__(
        self,
        videos: VideoLibrary,
        jobs: JobRunner,
        events: JobEvents,
        background: Background,
        needs: NeedsCard,
    ):
        super().__init__()
        self._videos = videos
        self._jobs = jobs
        self._background = background
        self._needs = needs
        needs.changed.connect(self._allow)
        self._video = ""
        self._job: Job | None = None
        self._first_step: str | None = None  # where to start again when every step is done
        self._finished_file: Path | None = None
        self._plan = ""
        self._title = words_label("", Type.TITLE_LARGE)
        self._words = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._make = button("Make the video", self._start, Look.FILLED, Drawing.CLAPPER)
        self._stop = button("Stop", self._ask_to_stop, Look.TONAL, Drawing.STOP)
        self._folder = IconButton(Drawing.FOLDER, "Open folder")
        self._folder.clicked.connect(self._open_folder)
        self._message = Banner("", Tone.QUIET)
        self._finished = FinishedCard()
        self._finished.play_wanted.connect(
            lambda: watch(self, self._video, self._finished_file, self._jobs)
        )
        self._finished.folder_wanted.connect(self._open_folder)
        self._finished.hide()
        self._steps = StepList()
        self._details = DetailsPart()
        parts = column(self._message, self._needs, Card(self._top()), self._finished, gap=12)
        parts.addWidget(self._steps_card())
        parts.addWidget(self._details)
        parts.addStretch(1)
        inside = QWidget()
        inside.setMaximumWidth(WIDEST)
        inside.setLayout(parts)
        across = QHBoxLayout()
        across.addWidget(inside, 1)
        across.addStretch(0)  # the free room at the right of a wide window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(ScrollArea(across))
        events.happened.connect(self._follow)

    def open_video(self, video: str) -> None:
        if video != self._video:
            self._details.clear()
            self._details.fold()
        self._video = video
        self._message.hide()
        self._steps.end_running()
        self._needs.open_video(video)
        self._allow()
        current = self._jobs.current
        ours = [job for job in (current, *self._jobs.waiting) if job and self._is_ours(job)]
        self._show_job(ours[0] if ours else None, RUNS if current in ours else WAITS_FOR_ITS_TURN)
        self._refresh()

    def _allow(self) -> None:
        self._make.setEnabled(self._needs.is_clear)

    def _top(self) -> QHBoxLayout:
        layout = row(gap=8)
        layout.addLayout(column(None, self._title, self._words, None, gap=4), 1)
        layout.addSpacing(8)
        for part in (self._folder, self._make, self._stop):
            layout.addWidget(part)
        return layout

    def _steps_card(self) -> Card:
        """Every step has its own room above and below."""
        layout = column(self._steps)
        card = Card(layout)
        layout.setContentsMargins(16, 4, 16, 4)
        return card

    def _refresh(self) -> None:
        name = self._video
        self._background.run(
            lambda: self._videos.get(name),
            self._show_video,
            lambda error: self._say(error_words(error), Tone.BAD),
        )

    def _show_video(self, video: Video) -> None:
        if video.name != self._video:
            return
        summary = summarise(video)
        ready = summary.progress is Progress.READY
        steps = needed_steps(video)
        self._first_step = steps[0].stage if steps and ready else None
        if summary.finished_file != self._finished_file:
            self._finished_file = summary.finished_file
            self.changed.emit()
        self._finished.setVisible(summary.finished_file is not None)
        self._folder.setVisible(summary.finished_file is None)
        self._finished.show_video(summary)
        self._make.setText("Make it again" if ready else "Make the video")
        self._make.set_look(Look.TONAL if ready and summary.finished_file else Look.FILLED)
        self._make.set_drawing(Drawing.AGAIN if ready else Drawing.CLAPPER)
        self._steps.show_steps(steps)
        self._plan = plan_words(video)
        if self._job is None:
            self._show_plan()
        if video.problem:
            self._say(video.problem, Tone.BAD)

    def _start(self) -> None:
        self._details.clear()
        self._message.hide()
        request = JobRequest(self._video, from_stage=self._first_step)
        try:
            job = self._jobs.submit(request)
        except AppError as error:
            self._say(error_words(error), Tone.BAD)
            return
        self._show_job(job, WAITS_FOR_ITS_TURN)

    def _ask_to_stop(self) -> None:
        self._stop.setEnabled(False)
        self._jobs.stop(self._job)

    def _open_folder(self) -> None:
        open_outside(self._videos.folder(self._video))

    def _show_job(self, job: Job | None, words: str = "") -> None:
        self._job = job
        self._make.setVisible(job is None)
        self._stop.setVisible(job is not None)
        self._stop.setEnabled(True)
        if job is None:
            self._show_plan()
        else:
            self._title.setText("Making your video")
            self._words.setText(words)

    def _show_plan(self) -> None:
        self._title.setText("Make your video")
        self._words.setText(self._plan)

    def _is_ours(self, job: Job) -> bool:
        return job.request.video == self._video and not job.request.preview

    def _follow(self, event: JobEvent) -> None:
        if not self._is_ours(event.job):
            return
        match event:
            case JobStarted(job):
                self._show_job(job, RUNS)
            case LogLine(_, words):
                self._details.add(words)
            case StageStarted(_, stage):
                self._steps.show_running(stage)
            case StageProgress(_, stage, fraction):
                self._steps.show_running(stage, fraction)
            case StageFinished():
                self._steps.end_running()
                self._refresh()
            case JobFinished() | JobNeedsApproval() | JobStopped() | JobFailed():
                self._end(event)

    def _end(self, event: JobEvent) -> None:
        self._steps.end_running()
        self._show_job(None)
        self._refresh()
        match event:
            case JobNeedsApproval(_, stage):
                self._say(f"{STEPS[stage][0]} waits for approval", Tone.WARNING)
            case JobStopped():
                self._say("Stopped. What was done is kept for the next time.", Tone.QUIET)
            case JobFailed(_, message, fix, details):
                self._say(f"{message}. {fix}" if fix else message, Tone.BAD)
                if details:
                    self._details.add(details)
                self._details.unfold()

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()
