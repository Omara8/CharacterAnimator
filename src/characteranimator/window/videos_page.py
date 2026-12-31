"""The Videos screen: every video, how far it is, and its finished file."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    JobEvent,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobStopped,
    LayerStarted,
    StageProgress,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.layered_summary import summarise_layers
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.video_stills import VideoStills
from characteranimator.app.video_summary import VideoSummary, summarise
from characteranimator.app.videos import Video, VideoLibrary
from characteranimator.window.background import Background
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import FloatingButton, Look
from characteranimator.window.material.empty_state import EmptyState
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.new_video import ask_new_video
from characteranimator.window.restore_dialog import RestoreDialog
from characteranimator.window.short_names import shortened
from characteranimator.window.video_line import VideoLine
from characteranimator.window.video_list import VideoList
from characteranimator.window.watching import watch
from characteranimator.window.widgets import button, column, error_words, row, text

MANY = 8  # with more videos than this, there is a search
EDGE = 24


class VideosPage(QWidget):
    opened = Signal(str)

    def __init__(
        self,
        videos: VideoLibrary,
        layered: LayeredVideos,
        jobs: JobRunner,
        background: Background,
        stills: VideoStills,
    ):
        """`layered` are the same videos, for those with several characters."""
        super().__init__()
        self.setProperty("role", "page")
        self._videos = videos
        self._layered = layered
        self._making: tuple[str, str] | None = None  # a video, and which layer is made now
        self._jobs = jobs
        self._background = background
        self._stills = stills
        self._search = SearchField("Search your videos")
        self._search.hide()
        self._list = VideoList(self._new_line)
        self._search.changed.connect(self._list.search)
        self._nothing = EmptyState(
            Drawing.VIDEO,
            "No videos yet",
            "Write a script or drop a recording, and your character acts it out.",
            button("New video", self._create, Look.FILLED, Drawing.PLUS),
        )
        self._problem = EmptyState(
            Drawing.WARNING,
            "Your videos could not be read",
            "",
            button("Try again", self.refresh, Look.TONAL, Drawing.AGAIN),
        )
        self._reading = QWidget()
        self._reading.setLayout(column(text("Reading your videos…", "muted"), None))
        self._views = QStackedWidget()
        for view in (self._reading, self._nothing, self._problem, self._list):
            self._views.addWidget(view)
        self._new = FloatingButton("New video", Drawing.PLUS)
        self._new.setParent(self)
        self._new.clicked.connect(lambda _checked: self._create())
        self._new.hide()
        self._snackbar = Snackbar(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(EDGE, 16, EDGE // 2, 0)
        layout.setSpacing(16)
        layout.addLayout(self._top())
        layout.addWidget(self._views, 1)
        self._new.raise_()  # it floats over the list

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._new.adjustSize()
        self._new.move(
            self.width() - self._new.width() - EDGE, self.height() - self._new.height() - EDGE
        )

    def refresh(self) -> None:
        self._background.run(
            lambda: [self._summarise(video) for video in self._videos.all()],
            self.show_videos,
            self._show_problem,
        )

    def _summarise(self, video: Video) -> VideoSummary:
        if self._layered.is_layered(video.name):
            return summarise_layers(video, self._layered.layers(video.name).all())
        return summarise(video)

    def job_happened(self, event: JobEvent) -> None:
        """A step that ends changes what a video's line says."""
        match event:
            case LayerStarted(job, _, number, count):
                self._making = (job.request.video, f"Making {number} of {count}")
                self._show_making()
            case JobFinished() | JobNeedsApproval() | JobStopped() | JobFailed() if (
                self._making and self._making[0] == event.job.request.video
            ):
                self._making = None
                self._show_making()
        if self.isVisible() and not isinstance(event, StageProgress):
            self.refresh()

    def show_videos(self, videos: list[VideoSummary]) -> None:
        many = len(videos) > MANY
        if not many:
            self._search.set_text("")
        self._search.setVisible(many)
        self._list.show_videos(videos)
        self._show_making()
        self._show_view(self._list if videos else self._nothing)
        for video in videos:
            self._ask_still(video)

    def _show_making(self) -> None:
        video, words = self._making or ("", "")
        for name, line in self._list.lines.items():
            line.show_making(words if name == video else "")

    def _top(self) -> QHBoxLayout:
        top = row(None, gap=8)
        top.setContentsMargins(0, 0, EDGE // 2, 0)
        top.addWidget(self._search)
        top.addWidget(button("Deleted", self._show_deleted, Look.TEXT, Drawing.TRASH))
        return top

    def _show_view(self, view: QWidget) -> None:
        self._views.setCurrentWidget(view)
        self._new.setVisible(view is self._list)

    def _show_problem(self, error: Exception) -> None:
        self._problem.set_words("Your videos could not be read", error_words(error))
        self._show_view(self._problem)

    def _new_line(self, video: VideoSummary) -> VideoLine:
        name = video.name
        line = VideoLine(video)
        line.pressed.connect(lambda: self.opened.emit(name))
        line.play_wanted.connect(lambda: watch(self, name, line.video.finished_file, self._jobs))
        line.rename_wanted.connect(lambda: self._rename(name))
        line.copy_wanted.connect(lambda: self._copy(name))
        line.delete_wanted.connect(lambda: self._delete(name))
        return line

    def _ask_still(self, video: VideoSummary) -> None:
        """Not while the video is being made: its file must stay free to be replaced."""

        def find() -> Path | None:
            return None if self._jobs.is_busy_with(video.name) else self._stills.of(video)

        def show(still: Path | None) -> None:
            line = self._list.lines.get(video.name)
            if line and still:
                line.show_still(still)

        self._background.run(find, show, lambda _error: None)

    def _create(self) -> None:
        if wanted := ask_new_video(self):
            kind = self._layered if wanted.has_layers else self._videos
            self._change(lambda: self.opened.emit(kind.create(wanted.name).name))

    def _rename(self, name: str) -> None:
        wanted = dialogs.ask_text(self, "Rename", "New name", "Rename", name)
        if wanted:
            self._change(lambda: self._give_name(name, wanted))

    def _give_name(self, name: str, wanted: str) -> None:
        self._refuse_while_busy(name)
        self._videos.rename(name, wanted)
        self.refresh()

    def _copy(self, name: str) -> None:
        def copy() -> None:
            kind = self._layered if self._layered.is_layered(name) else self._videos
            kind.duplicate(name)

        self._background.run(copy, lambda _done: self.refresh(), self._warn)

    def _show_deleted(self) -> None:
        dialog = RestoreDialog("Deleted videos", self._videos.deleted, self._videos.restore, self)
        dialog.exec()
        dialog.deleteLater()
        self.refresh()

    def _delete(self, name: str) -> None:
        question = "You can put it back later with the Deleted button."
        if dialogs.ask(self, f"Delete {name}?", question, "Delete", danger=True):
            self._change(lambda: self._remove(name))

    def _remove(self, name: str) -> None:
        self._refuse_while_busy(name)
        self._videos.remove(name)
        self.refresh()
        self._snackbar.say(
            f"{shortened(name)} was deleted",
            "Undo",
            lambda: self._change(lambda: self._put_back(name)),
        )

    def _put_back(self, name: str) -> None:
        self._videos.restore(name)
        self.refresh()

    def _refuse_while_busy(self, name: str) -> None:
        if self._jobs.is_busy_with(name):
            raise AppError(f"'{name}' is being made", "Stop it first")

    def _change(self, change: Callable[[], object]) -> None:
        try:
            change()
        except AppError as error:
            self._warn(error)

    def _warn(self, error: Exception) -> None:
        dialogs.tell(self, "That did not work", error_words(error))
