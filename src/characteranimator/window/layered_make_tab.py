"""Make the layers of a video one after the other, and see how far each of them is."""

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
    LayerFinished,
    LogLine,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.app.jobs import JobRunner
from characteranimator.app.video_summary import Progress, VideoSummary, summarise
from characteranimator.app.videos import Video
from characteranimator.window.background import Background
from characteranimator.window.details_part import DetailsPart
from characteranimator.window.faces import Faces
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import TITLES, JobEvents
from characteranimator.window.layer_make_card import LayerMakeCard
from characteranimator.window.layer_progress import LayerProgress
from characteranimator.window.layered_needs import LayeredNeeds
from characteranimator.window.make_words import needed_steps
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card, words_label
from characteranimator.window.material.checkbox import Checkbox
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.open_layers import OpenLayer, OpenLayers
from characteranimator.window.settings_parts import card
from characteranimator.window.theme import Tone
from characteranimator.window.watching import WatchDialog
from characteranimator.window.widgets import button, column, error_words, open_outside, row, text

WIDEST = 840
ONE_BY_ONE = "One layer after the other, never two at once. You can keep using the app meanwhile."
WAITS = "It starts when the video before it is finished."
SOUND_OFF = (
    "Off: each layer becomes two files, a silent video and a .wav. It can also be set for each "
    "layer under Look."
)
SOUND_DIFFERS = "It is on for some layers and off for others. Press it to set all of them."


class LayeredMakeTab(QWidget):
    changed = Signal()  # there may be another finished file

    def __init__(
        self,
        layers: OpenLayers,
        jobs: JobRunner,
        events: JobEvents,
        background: Background,
        faces: Faces,
        needs: LayeredNeeds,
        needs_card: NeedsCard,
    ):
        super().__init__()
        self._layers = layers
        self._jobs = jobs
        self._background = background
        self._faces = faces
        self._needs = needs
        self._needs_card = needs_card
        needs_card.changed.connect(self._allow)
        self._job: Job | None = None  # the one for this video, also while it waits for its turn
        self._progress = LayerProgress()
        self._open: list[OpenLayer] = []
        self._found: dict[str, Video] = {}  # what there is of each layer
        self._cards: dict[str, LayerMakeCard] = {}
        self._title = words_label("", Type.TITLE_LARGE)
        self._words = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._percent = words_label("", Type.TITLE_MEDIUM)
        self._bar = LinearProgress()
        self._bar.setAccessibleName("All layers")
        self._make = button("", self._make_all, Look.FILLED, Drawing.CLAPPER)
        self._stop = button("Stop", self._ask_to_stop, Look.TONAL, Drawing.STOP)
        self._message = Banner("", Tone.QUIET)
        self._column = QVBoxLayout()
        self._column.setSpacing(12)
        self._sound = Checkbox("Put the sound inside each video file")
        self._sound.clicked.connect(self._keep_sound)
        self._sound_note = text("", "muted", wrap=True)
        self._details = DetailsPart()
        self._lay_out()
        events.happened.connect(self._follow)

    @property
    def cards(self) -> dict[str, LayerMakeCard]:
        """By the id of the layer."""
        return self._cards

    def open_video(self, video: str) -> None:
        self._message.hide()
        self._stop.setEnabled(True)
        self._details.clear()
        self._details.fold()
        self._found = {}
        if self._progress.job is None:
            self._progress.forget()
        self._open = self._layers.all()
        self._job = next((job for job in self._all_jobs() if self._is_ours(job)), None)
        self._needs_card.open_video(video)
        self._make_cards()
        self._show_sound()
        self._show()
        self._refresh()

    # --- what is shown -----------------------------------------------------------------------

    def _lay_out(self) -> None:
        folder = IconButton(Drawing.FOLDER, "Open folder")
        folder.clicked.connect(self._open_folder)
        top = row(gap=8)
        top.addLayout(column(None, self._title, self._words, None, gap=4), 1)
        for part in (self._percent, folder, self._make, self._stop):
            top.addWidget(part)
        overall = column(gap=12)
        overall.addLayout(top)
        overall.addWidget(self._bar)
        parts = column(self._message, self._needs_card, Card(overall), gap=12)
        parts.addLayout(self._column)
        parts.addWidget(card("Sound of the layers", "", self._sound, self._sound_note))
        parts.addWidget(self._details)
        parts.addStretch(1)
        inside = QWidget()
        inside.setMaximumWidth(WIDEST)
        inside.setLayout(parts)
        across = QHBoxLayout()
        across.addWidget(inside, 1)
        across.addStretch(0)
        self.setLayout(column(ScrollArea(across)))

    def _make_cards(self) -> None:
        for gone in self._cards.keys() - {layer.id for layer in self._open}:
            old = self._cards.pop(gone)
            old.hide()  # it is only thrown away a moment later
            old.deleteLater()
        for place, layer in enumerate(self._open):
            if layer.id not in self._cards:
                self._cards[layer.id] = self._new_card(layer.id)
            each = self._cards[layer.id]
            if self._column.indexOf(each) != place:
                self._column.insertWidget(place, each)
            each.show_name(layer.name)
            self._faces.show(layer.character, each.face)

    def _new_card(self, layer: str) -> LayerMakeCard:
        new = LayerMakeCard()
        new.make_wanted.connect(lambda: self._make_one(layer))
        new.play_wanted.connect(lambda: self._play(layer))
        new.folder_wanted.connect(lambda: open_outside(self._layers.library.folder(layer)))
        return new

    def _refresh(self) -> None:
        video, library = self._layers.video, self._layers.library
        self._background.run(
            library.all,
            lambda found: self._take(video, found),
            lambda error: self._say(error_words(error), Tone.BAD),
        )

    def _take(self, video: str, found: list[Video]) -> None:
        if video == self._layers.video:
            self._found = {layer.name: layer for layer in found}
            self._show()
            self.changed.emit()

    def _show(self) -> None:
        self._show_overall()
        in_job = self._layers_in_job()
        names = {layer.id: layer.name for layer in self._open}
        for layer, each in self._cards.items():
            is_left = layer in in_job and layer not in self._progress.ended
            if is_left and self._runs and layer == self._progress.layer:
                each.show_making(self._progress.step, self._progress.fraction)
            elif is_left:
                place = in_job.index(layer)
                each.show_waiting(names[in_job[place - 1]] if place else "")
            elif layer in self._found:
                problem = self._problem_of(layer)
                each.show_result(summarise(self._found[layer]), problem, self._job is None)
        self._allow()

    def _problem_of(self, layer: str) -> str:
        """Why the last job could not make it. Layers of other videos can have the same id."""
        is_ours = self._progress.video == self._layers.video
        return self._progress.ended.get(layer, "") if is_ours else ""

    def _show_running(self) -> None:
        self._show_overall()
        if self._runs and self._progress.layer in self._cards:
            running = self._cards[self._progress.layer]
            running.show_making(self._progress.step, self._progress.fraction)

    def _show_overall(self) -> None:
        progress = self._progress
        is_ours = self._job is not None
        for part in (self._bar, self._percent, self._stop):
            part.setVisible(is_ours)
        self._make.setVisible(not is_ours)
        self._sound.setEnabled(not is_ours)
        if not is_ours:
            self._show_plan()
            return
        overall = progress.overall if self._runs else 0
        self._bar.set_fraction(overall)
        self._percent.setText(f"{overall:.0%}")
        self._words.setText(ONE_BY_ONE if self._runs else WAITS)
        if self._runs and progress.count:
            self._title.setText(f"Making layer {progress.number} of {progress.count}")
        else:
            step = progress.step if self._runs else ""
            self._title.setText(TITLES.get(step, "Making your layers"))

    def _show_plan(self) -> None:
        count = len(self._open)
        ready = sum(layer.progress is Progress.READY for layer in self._summaries())
        is_done = bool(count) and ready == count
        self._title.setText("Your layers are finished" if is_done else "Make your layers")
        self._words.setText(f"{ready} of {count} are ready. {ONE_BY_ONE}")
        self._make.setText("Make all again" if is_done else "Make the layers")
        self._make.set_look(Look.TONAL if is_done else Look.FILLED)
        self._make.set_drawing(Drawing.AGAIN if is_done else Drawing.CLAPPER)

    def _summaries(self) -> list[VideoSummary]:
        return [summarise(layer) for layer in self._found.values()]

    def _allow(self) -> None:
        """A layer can be made by itself while another one still misses something."""
        self._make.setEnabled(self._needs_card.is_clear)
        has_downloads = self._needs_card.is_clear or bool(self._needs_card.words)
        for layer, each in self._cards.items():
            each.allow(has_downloads and not self._needs.of_layer(layer))

    # --- the job -----------------------------------------------------------------------------

    @property
    def _runs(self) -> bool:
        return self._job is not None and self._job == self._progress.job

    def _all_jobs(self) -> list[Job]:
        current = self._jobs.current
        return [*([current] if current else []), *self._jobs.waiting]

    def _is_ours(self, job: Job) -> bool:
        return job.request.video == self._layers.video and not job.request.preview

    def _layers_in_job(self) -> list[str]:
        if self._job is None:
            return []
        only = self._job.request.layer
        return [only] if only else list(self._cards)

    def _make_all(self) -> None:
        is_done = all(layer.progress is Progress.READY for layer in self._summaries())
        self._submit(JobRequest(self._layers.video, from_stage=self._first_step(is_done)))

    def _make_one(self, layer: str) -> None:
        is_done = summarise(self._found[layer]).progress is Progress.READY
        first = self._first_step(is_done)
        self._submit(JobRequest(self._layers.video, from_stage=first, layer=layer))

    def _first_step(self, is_done: bool) -> str | None:
        """Where to start again when nothing is left to do. Every kind of layer starts alike."""
        steps = [step for layer in self._found.values() for step in needed_steps(layer)]
        return steps[0].stage if is_done and steps else None

    def _submit(self, request: JobRequest) -> None:
        self._details.clear()
        self._message.hide()
        if self._progress.job is None:
            self._progress.forget()
        try:
            self._job = self._jobs.submit(request)
        except AppError as error:
            self._say(error_words(error), Tone.BAD)
        self._show()

    def _ask_to_stop(self) -> None:
        self._stop.setEnabled(False)
        self._jobs.stop(self._job)

    def _follow(self, event: JobEvent) -> None:
        """Every job is followed, so that one that began before its video was opened shows too."""
        if event.job.request.preview:
            return
        self._progress.follow(event)
        if not self._is_ours(event.job):
            return
        match event:
            case LogLine(_, words):
                self._details.add(words)
                return
            case StageStarted() | StageProgress():
                self._show_running()
                return
            case StageFinished():
                return
            case JobStarted(job):
                self._job = job
            case LayerFinished():
                self._refresh()
            case JobFinished() | JobNeedsApproval() | JobStopped() | JobFailed():
                self._end(event)
        self._show()

    def _end(self, event: JobEvent) -> None:
        self._job = next((job for job in self._all_jobs() if self._is_ours(job)), None)
        self._stop.setEnabled(True)
        self._refresh()
        match event:
            case JobNeedsApproval(_, stage):
                self._say(f"{TITLES[stage]} waits for approval", Tone.WARNING)
            case JobStopped():
                self._say("Stopped. What was done is kept for the next time.", Tone.QUIET)
            case JobFailed(_, message, fix, details):
                self._say(f"{message}. {fix}" if fix else message, Tone.BAD)
                if details:
                    self._details.add(details)
                    self._details.unfold()

    # --- the files ---------------------------------------------------------------------------

    def _show_sound(self) -> None:
        inside = self._layers.videos.sound_inside(self._layers.video)
        self._sound.setChecked(bool(inside))
        self._sound_note.setText(SOUND_DIFFERS if inside is None else SOUND_OFF)

    def _keep_sound(self, is_inside: bool) -> None:
        self._layers.videos.set_sound_inside(self._layers.video, is_inside)
        self._show_sound()
        self._refresh()

    def _play(self, layer: str) -> None:
        name = next(each.name for each in self._open if each.id == layer)
        dialog = WatchDialog(name, summarise(self._found[layer]).finished_file, self)
        dialog.exec()
        dialog.deleteLater()

    def _open_folder(self) -> None:
        open_outside(self._layers.videos.folder(self._layers.video))

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()
