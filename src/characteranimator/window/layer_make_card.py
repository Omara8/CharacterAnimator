"""How far one layer of a video is, and its finished file."""

from PySide6.QtCore import Signal

from characteranimator.app.video_summary import Progress, VideoSummary
from characteranimator.window.faces import Face
from characteranimator.window.icons import Drawing
from characteranimator.window.job_bar import TITLES
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import Card, words_label
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.material.scheme import Type
from characteranimator.window.short_names import shortened
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.video_line import NOTES, TONES, length_words
from characteranimator.window.widgets import button, column, row

FACE = 48


class LayerMakeCard(Card):
    make_wanted = Signal()
    play_wanted = Signal()
    folder_wanted = Signal()

    def __init__(self):
        super().__init__()
        self.face = Face(FACE)
        self._name = ShortText("", Type.TITLE_MEDIUM)
        self._words = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self.chip = StatusChip("", Tone.QUIET)
        self.bar = LinearProgress()
        self._play = button("Play", self.play_wanted.emit, Look.TONAL, Drawing.PLAY)
        self._make = button("", self.make_wanted.emit, Look.TEXT)
        self._folder = IconButton(Drawing.FOLDER, "Open folder")
        self._folder.clicked.connect(self.folder_wanted)
        top = row(gap=12)
        top.addWidget(self._name, 1)
        for part in (self.chip, self._folder):
            top.addWidget(part)
        below = row(gap=8)
        below.addWidget(self._words, 1)
        for part in (self._make, self._play):
            below.addWidget(part)
        layout = row(self.face, gap=16)
        middle = column(gap=6)
        middle.addLayout(top)
        middle.addLayout(below)
        middle.addWidget(self.bar)
        layout.addLayout(middle, 1)
        self.setLayout(layout)
        layout.setContentsMargins(16, 12, 12, 12)

    @property
    def words(self) -> str:
        return self._words.text()

    def show_name(self, name: str) -> None:
        self._name.set_words(name)
        self.bar.setAccessibleName(name)

    def allow(self, may_make: bool) -> None:
        """Whether the layer has all it needs."""
        self._make.setEnabled(may_make)

    def show_result(self, layer: VideoSummary, problem: str, may_ask: bool) -> None:
        """What there is of it. `problem` is why it failed just now, `may_ask` whether it can be
        made now."""
        self.bar.hide()
        progress = Progress.FAILED if problem else layer.progress
        is_ready = progress is Progress.READY
        self.chip.show_words("Finished" if is_ready else progress.value, TONES[progress])
        self._words.setText(problem or _result_words(layer))
        has_failed = progress is Progress.FAILED
        self._make.setText("Try again" if has_failed else "Make it again" if is_ready else "Make")
        self._show_buttons(layer.finished_file is not None, may_ask)

    def show_making(self, step: str, fraction: float) -> None:
        self.chip.show_words(f"{fraction:.0%}", Tone.ACTIVE)
        self._words.setText(TITLES.get(step, "Getting ready"))
        self.bar.set_fraction(fraction)
        self.bar.show()
        self._show_buttons(has_file=False, may_ask=False)

    def show_waiting(self, name: str) -> None:
        """`name` is the one that is made before it. Empty when it is the first."""
        self.chip.show_words("Waiting", Tone.QUIET)
        words = f"Starts when {shortened(name)} is finished" if name else "Starts next"
        self._words.setText(words)
        self.bar.hide()
        self._show_buttons(has_file=False, may_ask=False)

    def _show_buttons(self, has_file: bool, may_ask: bool) -> None:
        """A file that is about to be made anew cannot be played."""
        self._play.setVisible(has_file)
        self._make.setVisible(may_ask)


def _result_words(layer: VideoSummary) -> str:
    if layer.progress is Progress.READY and layer.finished_file:
        return f"{layer.finished_file.name} · {length_words(layer.seconds)}"
    return layer.note or NOTES.get(layer.progress, "")
