"""Settings: whose voice is used, one of the user's voices or one the engine has saved."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from characteranimator.app.default_voice import DefaultVoice, settings_of
from characteranimator.app.new_voice import BEST_LENGTH
from characteranimator.app.voice_library import SOUND_FILES as VOICE_FILES
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.config import VoiceSettings
from characteranimator.voices.engine import Voice, VoiceModel
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.file_picking import choose_file
from characteranimator.window.folding import Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.fields import TextField
from characteranimator.window.material.segmented import Segmented
from characteranimator.window.settings_parts import ValueList, card, setting_line
from characteranimator.window.theme import Tone
from characteranimator.window.voice_adding import ask_new_voice
from characteranimator.window.voice_choice import VoiceChoice
from characteranimator.window.widgets import breakable, button, column, text

SAVED, SAMPLE = "saved", "sample"
SUFFIXES = (".wav", ".mp3", ".m4a", ".flac", ".ogg")
SOUND_FILES = f"Sound ({' '.join(f'*{suffix}' for suffix in SUFFIXES)})"
BEST = f"Best: {BEST_LENGTH} of one person speaking clearly."


class VoiceSourceCard(QWidget):
    changed = Signal(dict)  # the voice settings to save

    def __init__(self, voices: VoiceLibrary):
        super().__init__()
        self._voices = voices
        self._problem = Notice(Tone.WARNING)
        self._voice = VoiceChoice(voices, recordings=False)
        self._voice.picked.connect(self._use_voice)
        self._own_voice = text(
            "This model has its own voice, so there is none to choose.", "muted", wrap=True
        )
        self._source = Segmented({SAVED: "A saved voice", SAMPLE: "One of my voices"})
        self._source.picked.connect(self._show_source)
        self._saved = ValueList({})
        self._saved.picked.connect(self._use_saved)
        self._saved_line = setting_line("Saved voice", "The voices you saved earlier.", self._saved)
        self._sample_name = text("", "path", wrap=True)
        self._sample_words = TextField(
            "The words said in the file", "Leave this empty and the app listens for them"
        )
        self._saved_words: str | None = None
        self._sample_words.line.editingFinished.connect(self._save_words)
        choose = button("Choose a file…", self._browse, drawing=Drawing.UPLOAD)
        self._drop = FileDrop(
            SUFFIXES,
            "Drop a sound file with the voice here",
            BEST,
            button("Browse…", self._browse, Look.TONAL),
        )
        self._drop.dropped.connect(self._take)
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
        self._sample.setLayout(column(self._voice, self._problem, self._drop, self._chosen))
        content = card(
            "Whose voice", "", self._own_voice, self._source, self._saved_line, self._sample
        )
        self.setLayout(column(content))

    def show_choice(
        self,
        voice: VoiceSettings,
        model: VoiceModel | None,
        voices: list[Voice],
        default: DefaultVoice | None = None,
        problem: str = "",
    ) -> None:
        """`voices` are those the engine has saved. `problem` is about the `default` voice."""
        self._show_saved(voice.voice, voices)
        self._show_sample(voice.sample, default)
        if problem:
            self._problem.say(problem, Tone.WARNING)
        else:
            self._problem.leave()
        self._saved_words = voice.sample_text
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

    def _show_sample(self, sample: str | None, default: DefaultVoice | None) -> None:
        """The place of the file is only shown when it is not one of the user's voices."""
        named = self._voices.of_file(sample)
        is_elsewhere = sample is not None and named is None
        if is_elsewhere:
            self._voice.show_sound_file(_file_words(Path(sample)))
        elif default and default.voice:
            self._voice.show_voice(named.id if named else None, default.id, default.note)
        else:
            self._voice.show_voice(named.id if named else None)
        self._sample_name.setText(breakable(sample) if is_elsewhere else "")
        self._sample_name.setVisible(is_elsewhere)

    def use_sample(self, file: Path) -> None:
        """The words of an earlier file do not belong to this one."""
        self.changed.emit({"voice": None, "sample": str(file), "sample_text": None})

    def _use_voice(self, voice_id: str) -> None:
        self.changed.emit(settings_of(self._voices.get(voice_id)))

    def _take(self, file: Path) -> None:
        """Joins the user's voices when it can; other kinds of files are used where they are."""
        if file.suffix.lower() not in VOICE_FILES:
            self.use_sample(file)
        elif voice := ask_new_voice(self, self._voices, file):
            self._use_voice(voice.id)

    def _use_saved(self, voice: str | None) -> None:
        self.changed.emit({"voice": voice, "sample": None, "sample_text": None})

    def _save_words(self) -> None:
        """Leaving the field without a change saves nothing."""
        words = self._sample_words.text().strip() or None
        if words != self._saved_words:
            self.changed.emit({"sample_text": words})

    def _browse(self) -> None:
        if chosen := choose_file(self, "Choose a sound file", SOUND_FILES):
            self._take(chosen)

    def _show_source(self, source: str) -> None:
        self._source.choose(source)
        self._saved_line.setVisible(source == SAVED)
        self._sample.setVisible(source == SAMPLE)

    def _show_saved(self, chosen: str | None, voices: list[Voice]) -> None:
        none_chosen = "Choose a voice" if voices else "None saved yet"
        self._saved.offer({None: none_chosen} | {voice.id: voice.name for voice in voices})
        self._saved.choose(chosen, f"{chosen} (no longer here)")


def _file_words(file: Path) -> str:
    is_gone = file.is_absolute() and not file.is_file()
    return f"{file.stem} (no longer here)" if is_gone else file.name
