"""Settings: which voice model speaks, and what its licence allows."""

from collections import Counter

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.config import VoiceSettings
from characteranimator.voices.engine import VoiceModel
from characteranimator.voices.licences import CommercialUse, licence_for
from characteranimator.window.material.chips import Banner
from characteranimator.window.settings_parts import ValueList, card, setting_line
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, text

LICENCE_TONES = {
    CommercialUse.YES: Tone.GOOD,
    CommercialUse.NO: Tone.WARNING,
    CommercialUse.UNKNOWN: Tone.QUIET,
}
OWN_CHOICE = "The voice engine's own choice"


class VoiceModelCard(QWidget):
    changed = Signal(dict)  # the voice settings to save

    def __init__(self):
        super().__init__()
        self._model = ValueList({})
        self._model.picked.connect(lambda model: self.changed.emit({"model": model}))
        self._details = text("", "muted", wrap=True)
        self._licence = Banner("", Tone.QUIET)
        content = card(
            "Voice made from a script",
            "Only needed when a video has no recording. The voice is made on this PC. More "
            "models can be downloaded in Settings, under Models.",
            setting_line("Voice model", "", self._model),
            self._details,
            self._licence,
        )
        self.setLayout(column(content))

    def show_choice(self, voice: VoiceSettings, models: list[VoiceModel]) -> VoiceModel | None:
        """Marks the model in use, and gives it when it is installed."""
        in_use = _in_use(voice, models)
        self._model.offer({None: OWN_CHOICE} | _short_names(models))
        self._model.choose(voice.model, f"{voice.model} (not installed)")
        self._details.setVisible(in_use is not None)
        if in_use is None:
            words = (
                "This voice model is not on this PC. Choose another one, or download it in the "
                "Models part of the settings."
            )
            self._licence.show_words(words, Tone.BAD)
        else:
            licence = licence_for(in_use.id)
            self._details.setText(f"Now: {in_use.name}")
            self._licence.show_words(licence.statement, LICENCE_TONES[licence.commercial_use])
        return in_use


def _in_use(voice: VoiceSettings, models: list[VoiceModel]) -> VoiceModel | None:
    return next(
        (each for each in models if (each.id == voice.model if voice.model else each.is_default)),
        None,
    )


def _short_names(models: list[VoiceModel]) -> dict[str, str]:
    """Without the details in brackets, unless two models would then have the same name."""
    short = {model.id: model.name.partition(" (")[0] for model in models}
    used = Counter(short.values())
    return {
        model.id: short[model.id] if used[short[model.id]] == 1 else model.name for model in models
    }
