"""Settings: one spoken sentence, to hear how the chosen voice sounds."""

from pathlib import Path

from PySide6.QtWidgets import QWidget

from characteranimator.app.voice_keeping import VoiceKeeper
from characteranimator.app.voices import TEST_SENTENCE, VoiceService
from characteranimator.window.background import Background
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.progress import LinearProgress
from characteranimator.window.settings_parts import card, scroll_into_view, setting_line
from characteranimator.window.sound_player import SoundPlayer
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, error_words


class VoiceTestCard(QWidget):
    def __init__(self, keeper: VoiceKeeper, voices: VoiceService, background: Background):
        super().__init__()
        self._keeper = keeper
        self._voices = voices
        self._background = background
        self._player = SoundPlayer(self)
        self._can_speak = False
        self._button = button("Test voice", self._start, Look.FILLED, Drawing.PLAY)
        self._progress = LinearProgress()
        self._message = Banner("", Tone.QUIET)
        content = card(
            "Hear it",
            "",
            setting_line("One sentence", f"“{TEST_SENTENCE}”", self._button),
            self._progress,
            self._message,
        )
        self.setLayout(column(content))
        self.forget()

    def forget(self) -> None:
        """What was said about an earlier test is no longer true."""
        self._message.hide()
        self._progress.hide()

    def allow(self, can_speak: bool) -> None:
        """Whether the chosen voice model is there to speak."""
        self._can_speak = can_speak
        self._button.setEnabled(can_speak)

    def _start(self) -> None:
        voice = self._keeper.read()
        self._player.stop()
        self._button.setEnabled(False)
        self._say("Making one sentence. The first time takes longest.", Tone.ACTIVE)
        self._progress.show()
        self._progress.set_busy(True)
        self._background.run(lambda: self._voices.test(voice), self._play, self._fail)

    def _play(self, file: Path) -> None:
        self._end("This is how it sounds.", Tone.GOOD)
        self._player.play(file)

    def _fail(self, error: Exception) -> None:
        self._end(error_words(error), Tone.BAD)

    def _end(self, words: str, tone: Tone) -> None:
        self._progress.set_busy(False)
        self._progress.hide()
        self._button.setEnabled(self._can_speak)
        self._say(words, tone)

    def _say(self, words: str, tone: Tone) -> None:
        self._message.show_words(words, tone)
        self._message.show()
        scroll_into_view(self)
