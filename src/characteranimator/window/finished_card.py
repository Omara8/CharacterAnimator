"""The finished video: what it is, and the buttons to play it and to find its file."""

from PySide6.QtCore import Signal

from characteranimator.app.video_summary import Progress, VideoSummary
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card, words_label
from characteranimator.window.material.scheme import Type
from characteranimator.window.video_line import length_words
from characteranimator.window.widgets import button, column, row


class FinishedCard(Card):
    play_wanted = Signal()
    folder_wanted = Signal()

    def __init__(self):
        super().__init__()
        self._title = words_label("", Type.TITLE_MEDIUM)
        self._words = words_label("", Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._play = button("Play the video", self.play_wanted.emit, Look.FILLED, Drawing.PLAY)
        folder = button("Open folder", self.folder_wanted.emit, Look.OUTLINED, Drawing.FOLDER)
        layout = row(gap=8)
        layout.addLayout(column(None, self._title, self._words, None, gap=2), 1)
        layout.addSpacing(8)
        layout.addWidget(self._play)
        layout.addWidget(folder)
        self.setLayout(layout)
        layout.setContentsMargins(16, 16, 16, 16)

    def show_video(self, video: VideoSummary) -> None:
        """Only one filled button on the screen: playing, when there is nothing left to make."""
        ready = video.progress is Progress.READY
        self._play.set_look(Look.FILLED if ready else Look.TONAL)
        if ready:
            self._title.setText("Your video is ready")
            self._words.setText(f"{video.note}. Length {length_words(video.seconds)}")
        else:
            self._title.setText("Your last finished video")
            self._words.setText("The next one you make takes its place.")
