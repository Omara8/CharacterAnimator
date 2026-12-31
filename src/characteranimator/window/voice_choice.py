"""Picks a voice in the place where one is needed. A new one can be added right there."""

from pathlib import Path

from PySide6.QtCore import QRect, Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.voice_library import NamedVoice, VoiceLibrary
from characteranimator.window.file_picking import choose_file
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.voice_adding import ask_new_voice
from characteranimator.window.voice_menu import MenuEntry, VoiceMenu
from characteranimator.window.widgets import column, error_words

NONE_CHOSEN = "Not chosen yet"


class VoiceBox(Dropdown):
    """Looks like a drop-down list, and asks for the list of voices instead of its own."""

    opened = Signal()

    def __init__(self, label: str):
        super().__init__(label)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def field(self) -> QRect:
        """Where its box is on the screen."""
        box = self._outline.box().toRect()
        return QRect(self.mapToGlobal(box.topLeft()), box.size())

    def show_words(self, words: str) -> None:
        if words != self.currentText():
            self.clear()
            self.addItem(words)

    def showPopup(self) -> None:
        self.opened.emit()


class VoicePicker(QWidget):
    """A box with the name of a voice. The voices are read again each time its list opens, and the
    name each time it comes into sight, so that it is right after a change in another place."""

    voice_added = Signal(str)  # its id; it is also picked

    def __init__(self, voices: VoiceLibrary, label: str):
        super().__init__()
        self._voices = voices
        self._box = VoiceBox(label)
        self._box.opened.connect(self._open)
        self.setLayout(column(self._box))

    @property
    def words(self) -> str:
        """What the box shows."""
        return self._box.currentText()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        self._box.show_words(self._words())

    def _words(self) -> str:
        raise NotImplementedError

    def _menu(self, voices: list[NamedVoice]) -> VoiceMenu:
        raise NotImplementedError

    def _pick(self, voice_id: str) -> None:
        raise NotImplementedError

    def _name_of(self, voice_id: str | None) -> str:
        if voice_id is None:
            return NONE_CHOSEN
        try:
            return self._voices.get(voice_id).name
        except AppError:
            return f"{Path(voice_id).stem} (no longer here)"

    def _entry(self, voice: NamedVoice, note: str, is_chosen: bool) -> MenuEntry:
        return MenuEntry(
            voice.name,
            lambda: self._pick(voice.id),
            note,
            sound=voice.file,
            is_chosen=is_chosen,
        )

    def _adding(self) -> MenuEntry:
        return MenuEntry("Add a new voice…", self._add, drawing=Drawing.PLUS)

    def _open(self) -> None:
        try:
            voices = self._voices.all()
        except AppError as error:
            dialogs.tell(self, "Your voices could not be read", error_words(error))
            return
        self._menu(voices).open_at(self._box.field)

    def _add(self) -> None:
        if voice := ask_new_voice(self, self._voices):
            self.voice_added.emit(voice.id)
            self._pick(voice.id)


class VoiceChoice(VoicePicker):
    """The voice of a video or a layer: one that reads the script, or a finished recording."""

    picked = Signal(str)  # the id of a voice
    recording_picked = Signal(object)  # the Path of a sound file

    def __init__(self, voices: VoiceLibrary, label: str = "Voice", recordings: bool = True):
        """`recordings` also offers to use a finished recording."""
        super().__init__(voices, label)
        self._recordings = recordings
        self._voice: str | None = None
        self._default: str | None = None
        self._default_note = ""
        self._file = ""
        self._is_recording = False
        self.refresh()

    def show_voice(
        self, voice_id: str | None, default_id: str | None = None, default_note: str = ""
    ) -> None:
        """None shows the default voice as picked. `default_note` says whose default it is."""
        self._voice, self._default, self._default_note = voice_id, default_id, default_note
        self._file, self._is_recording = "", False
        self.refresh()

    def show_recording(self, name: str) -> None:
        """A finished recording is used instead of a voice."""
        self._file, self._is_recording = name, True
        self.refresh()

    def show_sound_file(self, name: str) -> None:
        """The voice is copied from a sound file that is not among the voices."""
        self._file, self._is_recording = name, False
        self.refresh()

    def _words(self) -> str:
        return self._file or self._name_of(self._voice or self._default)

    def _menu(self, voices: list[NamedVoice]) -> VoiceMenu:
        now = None if self._file else self._voice or self._default
        lines = [
            self._entry(
                voice, self._default_note if voice.id == self._default else "", voice.id == now
            )
            for voice in voices
        ]
        recording = MenuEntry(
            "Use a finished recording (.wav)…",
            self._browse_recording,
            "Spoken already, so no script is needed",
            Drawing.UPLOAD,
            is_chosen=self._is_recording,
        )
        others = [recording, self._adding()] if self._recordings else [self._adding()]
        return VoiceMenu(self, "Your voices", lines, others)

    def _pick(self, voice_id: str) -> None:
        self.show_voice(voice_id, self._default, self._default_note)
        self.picked.emit(voice_id)

    def _browse_recording(self) -> None:
        if chosen := choose_file(self, "Choose a recording", "Sound (*.wav *.mp3)"):
            self.recording_picked.emit(chosen)
