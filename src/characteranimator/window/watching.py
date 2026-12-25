"""Plays a finished video in front of the app."""

from pathlib import Path

from PySide6.QtWidgets import QWidget

from characteranimator.app.jobs import JobRunner
from characteranimator.app.video_summary import VoicePlace, voice_place
from characteranimator.window.material import dialogs, scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import words_label
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.scheme import Type
from characteranimator.window.video_player import VideoPlayer
from characteranimator.window.widgets import button

WIDTH, HEIGHT = 1200, 820
NOTES = {
    VoicePlace.BESIDE: "The background is transparent and shows black here. "
    "The voice comes from voice.wav, in the same folder.",
    VoicePlace.MISSING: "This plays without sound: its voice was changed or removed after the "
    "video was made. Make the video again to hear it.",
}


class WatchDialog(Dialog):
    """Starts as soon as it is shown, and lets go of the files when it closes."""

    def __init__(self, title: str, file: Path, parent: QWidget | None):
        super().__init__(title, parent)
        place = voice_place(file)
        self.player = VideoPlayer()
        self.content.addWidget(self.player, 1)
        if note := NOTES.get(place):
            self.content.addWidget(
                words_label(note, Type.BODY, scheme.ON_SURFACE_VARIANT, wrap=True)
            )
        self.add_action(button("Close", self.accept, Look.TEXT))
        self.set_sheet_size(WIDTH, HEIGHT)
        self.finished.connect(self.player.release)
        self.player.open(file, place.file_for(file))
        self.player.play()
        self.player.setFocus()


def watch(parent: QWidget, video: str, file: Path, jobs: JobRunner) -> None:
    """Not while the video is being made: its files must stay free to be replaced."""
    if jobs.is_busy_with(video):
        dialogs.tell(parent, f"'{video}' is being made", "You can play it when that is done.")
        return
    dialog = WatchDialog(video, file, parent)
    dialog.exec()
    dialog.deleteLater()
