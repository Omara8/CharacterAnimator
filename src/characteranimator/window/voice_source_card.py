"""Settings: whose voice is used, a saved one or one copied from a sound file."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QWidget

from characteranimator.config import VoiceSettings
from characteranimator.voices.engine import Voice, VoiceModel
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.settings_parts import ValueList, card, setting_line
from characteranimator.window.widgets import breakable, button, column, text

SAVED, SAMPLE = "saved", "sample"
SUFFIXES = (".wav", ".mp3", ".m4a", ".flac", ".ogg")
SOUND_FILES = f"Sound ({' '.join(f'*{suffix}' for suffix in SUFFIXES)})"
BEST = "Best: 5 to 20 seconds of one person speaking clearly."


class VoiceSourceCard(QWidget):
    changed = Signal(dict)  # the voice settings to save

    def __init__(self):
        super().__init__()
        self._own_voice = text(
            "This model has its own voice, so there is none to choose.", "muted", wrap=True
        )
        self._source = Segmented({SAVED: "A saved voice", SAMPLE: "Copy a sound file"})
        self._source.picked.connect(self._show_source)
        self._saved = ValueList({})
        self._saved.picked.connect(self._use_saved)
        self._saved_line = setting_line("Saved voice", "The voices you saved earlier.", self._saved)
        self._sample_name = text("", "path", wrap=True)
        self._sample_words = TextField(
            "The words said in the file", "Leave this empty and the app listens for them"
        )
        self._sample_words.line.editingFinished.connect(self._save_words)
        choose = button("Choose a file…", self._browse, drawing=Drawing.UPLOAD)
        self._drop = FileDrop(
            SUFFIXES,
            "Drop a sound file with the voice here",
            BEST,
            button("Browse…", self._browse, Look.TONAL),
        )
        self._drop.dropped.connect(self.use_sample)
        self._chosen = QWidget()
        self._sample = QWidget()
        self._chosen.setLayout(
            column(
                setting_line("Sound file", BEST, choose),
                self._sample_name,
                self._sample_words,
                gap=12,
            )
        )
        self._sample.setLayout(column(self._drop, self._chosen))
        content = card(
            "Whose voice", "", self._own_voice, self._source, self._saved_line, self._sample
        )
        self.setLayout(column(content))

    def show_choice(
        self, voice: VoiceSettings, model: VoiceModel | None, voices: list[Voice]
    ) -> None:
        self._show_saved(voice.voice, voices)
        self._sample_name.setText(breakable(voice.sample or ""))
        self._sample_words.set_text(voice.sample_text or "")
        self._drop.setVisible(voice.sample is None)
        self._chosen.setVisible(voice.sample is not None)
        has_own_voice = model is not None and model.can_copy_voices is False
        # A voice that this model cannot use stays on show, so that it can be taken away.
        choosing = not has_own_voice or bool(voice.voice or voice.sample)
        self._own_voice.setVisible(not choosing)
        may_pick_saved = bool(voices or voice.voice)
        self._source.setVisible(choosing and may_pick_saved)
        if choosing:
            use_sample = voice.sample or not may_pick_saved
            self._show_source(SAMPLE if use_sample else SAVED)
        else:
            self._saved_line.hide()
            self._sample.hide()

    def use_sample(self, file: Path) -> None:
        """The words of an earlier file do not belong to this one."""
        self.changed.emit({"voice": None, "sample": str(file), "sample_text": None})

    def _use_saved(self, voice: str | None) -> None:
        self.changed.emit({"voice": voice, "sample": None, "sample_text": None})

    def _save_words(self) -> None:
        self.changed.emit({"sample_text": self._sample_words.text().strip() or None})

    def _browse(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose a sound file", filter=SOUND_FILES)
        if chosen:
            self.use_sample(Path(chosen))

    def _show_source(self, source: str) -> None:
        self._source.choose(source)
        self._saved_line.setVisible(source == SAVED)
        self._sample.setVisible(source == SAMPLE)

    def _show_saved(self, chosen: str | None, voices: list[Voice]) -> None:
        none_chosen = "Choose a voice" if voices else "None saved yet"
        self._saved.offer({None: none_chosen} | {voice.id: voice.name for voice in voices})
        self._saved.choose(chosen, f"{chosen} (no longer here)")
