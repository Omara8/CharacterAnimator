"""The recording a video has: its name, its length, and what can be done with it."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel

from characteranimator.app.video_summary import sound_seconds
from characteranimator.window.file_drop import DropTarget
from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.video_line import length_words
from characteranimator.window.widgets import button, column, open_outside, row, text


class RecordingView(DropTarget):
    """Another recording can be dropped on it to take its place."""

    replace_wanted = Signal()
    remove_wanted = Signal()

    def __init__(self, suffixes: tuple[str, ...]):
        super().__init__(suffixes, scheme.SURFACE_CONTAINER, scheme.SURFACE_CONTAINER)
        self._file = Path()
        self._name = text("", "heading", wrap=True)
        self._length = text("", "muted")
        drawing = QLabel()
        drawing.setPixmap(picture(Drawing.MICROPHONE, scheme.PRIMARY, 28, 1.8))
        words = column(self._name, self._length, gap=2)
        about = row(drawing, gap=16)
        about.addLayout(words, 1)
        self._remove = IconButton(Drawing.TRASH, "Remove the recording")
        self._remove.clicked.connect(self.remove_wanted)
        about.addWidget(self._remove)
        actions = row(
            button("Play", self._play, Look.TONAL, Drawing.PLAY),
            button("Replace…", self.replace_wanted.emit),
            None,
            gap=8,
        )
        layout = column(gap=16)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addLayout(about)
        layout.addLayout(actions)
        layout.addStretch(1)
        self.setLayout(layout)

    def show_file(self, file: Path) -> None:
        self._file = file
        self._name.setText(file.name)
        self._length.setText(f"Length {length_words(sound_seconds(file))}")

    def _play(self) -> None:
        open_outside(self._file)
