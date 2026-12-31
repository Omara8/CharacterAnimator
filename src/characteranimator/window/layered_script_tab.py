"""What the characters of a video say: in one script for all, or in one for each of them."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.jobs import JobRunner
from characteranimator.window.apart_scripts import ApartScripts
from characteranimator.window.each_layer import no_layers
from characteranimator.window.folding import Notice
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.open_layers import OpenLayers
from characteranimator.window.shared_script_tab import SharedScriptTab
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, error_words, row

TOGETHER, APART = "together", "apart"
BUSY = "This video is being made. You can change this when that is done or stopped."


class LayeredScriptTab(QWidget):
    changed = Signal()  # after each save
    layers_wanted = Signal()  # there are none yet

    def __init__(
        self, layers: OpenLayers, jobs: JobRunner, shared: SharedScriptTab, apart: ApartScripts
    ):
        super().__init__()
        self._layers = layers
        self._jobs = jobs
        self._shared = shared
        self._apart = apart
        self._ways = Segmented({TOGETHER: "One script for all", APART: "A script for each layer"})
        self._ways.picked.connect(self._write)
        self._message = Notice(Tone.WARNING, gap=12)
        self._waiting = Notice(Tone.ACTIVE, gap=12)
        self._nobody = no_layers(self.layers_wanted.emit)
        self._views = QStackedWidget()
        for view in (self._nobody, shared, apart):
            self._views.addWidget(view)
        layout = column(gap=0)
        layout.addLayout(row(self._ways, None, gap=0))
        layout.addWidget(self._message)
        layout.addWidget(self._waiting)
        layout.addSpacing(12)
        layout.addWidget(self._views, 1)
        self.setLayout(layout)
        for part in (shared, apart):
            part.changed.connect(self.changed)

    def open_video(self, video: str) -> None:
        self._message.leave()
        self._show(video)

    def save(self) -> None:
        """Safe to call at any time."""
        self._shared.save()
        self._apart.save()

    def _show(self, video: str) -> None:
        """A part is filled before it is shown, because it reads again what it last held."""
        shares = self._layers.share_a_script
        self._ways.choose(TOGETHER if shares else APART)
        self._waiting.say_if_any(self._layers.waiting_words(), Tone.ACTIVE)
        if not self._layers.library.names():
            self._views.setCurrentWidget(self._nobody)
            return
        part = self._shared if shares else self._apart
        part.open_video(video)
        self._views.setCurrentWidget(part)

    def _write(self, way: str) -> None:
        """What was written the other way is kept."""
        self.save()
        self._message.leave()
        video = self._layers.video
        if self._jobs.is_busy_with(video):
            self._message.say(BUSY, Tone.WARNING)
        else:
            try:
                self._layers.videos.set_writing(video, way)
            except (AppError, OSError) as error:
                self._message.say(error_words(error), Tone.BAD)
        self._show(video)
        self.changed.emit()
