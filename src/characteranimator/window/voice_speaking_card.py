"""Settings: the language, the speed and the loudness of a voice made from a script."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget

from characteranimator.config import VoiceSettings
from characteranimator.window.material import dialogs
from characteranimator.window.material.slider import Slider
from characteranimator.window.settings_parts import ValueList, card, setting_line
from characteranimator.window.widgets import column, text

SPEED_STEPS = 20  # to the usual speed; the slider goes from half to double
SLIDER_WIDTH = 240
SPEED_WIDTH = 48  # keeps the slider in its place while the words beside it change
LOUDNESS = {-20.0: "Quieter", -15.0: "Normal", -12.0: "Louder"}
LANGUAGES = (
    "English",
    "Arabic",
    "Chinese",
    "Dutch",
    "French",
    "German",
    "Hindi",
    "Italian",
    "Japanese",
    "Korean",
    "Polish",
    "Portuguese",
    "Russian",
    "Spanish",
    "Turkish",
)
ANOTHER = "another"  # never a language itself: those start with a capital letter


class VoiceSpeakingCard(QWidget):
    changed = Signal(dict)  # the voice settings to save

    def __init__(self):
        super().__init__()
        self._voice = VoiceSettings()
        self._language = ValueList({})
        self._language.picked.connect(self._pick_language)
        self._speed = Slider(SPEED_STEPS // 2, 2 * SPEED_STEPS)
        self._speed.setFixedWidth(SLIDER_WIDTH)
        self._speed.set_value_words(_speed_words)
        self._speed_words = text("", "name")
        self._speed_words.setFixedWidth(SPEED_WIDTH)
        self._speed_words.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._speed.sliderReleased.connect(lambda: self._save_speed(self._speed.value()))
        self._speed.valueChanged.connect(self._save_speed)
        self._loudness = ValueList({})
        self._loudness.picked.connect(lambda level: self.changed.emit({"loudness_lufs": level}))
        content = card(
            "How it speaks",
            "",
            setting_line("Language", "The language of your script.", self._language),
            setting_line("Speed", "", self._speed_words, self._speed),
            setting_line("Loudness", "", self._loudness),
        )
        self.setLayout(column(content))

    def show_choice(self, voice: VoiceSettings) -> None:
        self._voice = voice
        self._show_language()
        self._speed.blockSignals(True)
        self._speed.setValue(round(voice.speed * SPEED_STEPS))
        self._speed.blockSignals(False)
        self._speed_words.setText(f"{voice.speed:g} ×")
        self._loudness.offer(LOUDNESS)
        self._loudness.choose(voice.loudness_lufs, f"Your own ({voice.loudness_lufs:g})")

    def _show_language(self) -> None:
        now = self._voice.language
        known = dict.fromkeys((*LANGUAGES, now))
        self._language.offer({name: name for name in known} | {ANOTHER: "Another language…"})
        self._language.choose(now, now)

    def _pick_language(self, language: str) -> None:
        if language == ANOTHER:
            words = ("Another language", "Language, in English", "Use it")
            language = dialogs.ask_text(self, *words) or ""
        self._show_language()
        if language:
            self.changed.emit({"language": language})

    def _save_speed(self, steps: int) -> None:
        """Saved when the slider is let go, and shown while it moves."""
        self._speed_words.setText(_speed_words(steps))
        if not self._speed.isSliderDown():
            self.changed.emit({"speed": steps / SPEED_STEPS})


def _speed_words(steps: int) -> str:
    return f"{steps / SPEED_STEPS:g} ×"
