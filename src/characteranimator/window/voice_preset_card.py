"""The voice preset of one video: how its finished voice is changed."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.sound.effects import NORMAL
from characteranimator.window.folding import Notice
from characteranimator.window.preset_list import PresetChoice
from characteranimator.window.settings_parts import card
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, error_words

SETTING = "sound.preset"
ABOUT = (
    "Changes how the voice sounds, for example like a giant or an old radio. Only the sound is "
    "made again, not the picture."
)


class VoicePresetCard(QWidget):
    changed = Signal()

    def __init__(self, choices: VideoChoices, presets: PresetLibrary):
        super().__init__()
        self._choices = choices
        self._presets = presets
        self._video = ""
        self._message = Notice(Tone.BAD, gap=12)
        self._list = PresetChoice(presets)
        self._list.picked.connect(self._pick)
        content = column(self._list, self._message, gap=0)
        self.setLayout(column(card("Change the voice", ABOUT, content)))

    def open_video(self, video: str) -> None:
        self._video = video
        preset = self._choices.settings(video).sound.preset
        self._list.choose(preset or NORMAL)
        self._check(preset)

    def _check(self, preset: str | None) -> None:
        """A preset that was removed stays chosen until the user picks another one."""
        try:
            self._presets.effects(preset)
        except AppError as error:
            self._message.say(error_words(error), Tone.BAD)
        else:
            self._message.leave()

    def _pick(self, preset: str) -> None:
        self._choices.change(self._video, SETTING, None if preset == NORMAL else preset)
        self._message.leave()
        self.changed.emit()
