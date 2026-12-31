"""The Voices screen: sound files with a name, whose voice can read scripts."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from characteranimator.app.deleted_voices import DeletedVoices
from characteranimator.app.errors import AppError
from characteranimator.app.new_voice import BEST_LENGTH, add_voice
from characteranimator.app.sound_shape import SoundShape, shape_of
from characteranimator.app.voice_library import SOUND_FILES, NamedVoice, VoiceLibrary
from characteranimator.app.voice_use import VoicePlaces, VoiceUse
from characteranimator.window.background import Background
from characteranimator.window.default_voice_choice import default_words
from characteranimator.window.drop_veil import DropVeil
from characteranimator.window.file_drop import FileDrop
from characteranimator.window.icons import Drawing
from characteranimator.window.material import dialogs
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.fields import SearchField
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.restore_dialog import RestoreDialog
from characteranimator.window.sound_player import SoundPlayer
from characteranimator.window.theme import Tone
from characteranimator.window.voice_adding import ask_new_voice
from characteranimator.window.voice_line import VoiceLine
from characteranimator.window.widgets import button, column, error_words, row, text

MARGIN = 24
WIDEST_SEARCH = 360
ADVICE = (
    f"{BEST_LENGTH} of one person talking, without music, is best. Your voices never leave this PC."
)
ABOUT = (
    "A voice reads your scripts. To change how a voice sounds, use a preset from Voice modulation."
)
PUT_BACK = "You can put it back later with the Deleted button."


class VoicesPage(QWidget):
    def __init__(
        self,
        voices: VoiceLibrary,
        deleted: DeletedVoices,
        voice_use: VoiceUse,
        background: Background,
    ):
        super().__init__()
        self.setProperty("role", "page")
        self._voices = voices
        self._deleted = deleted
        self._use = voice_use
        self._background = background
        self._lines: dict[str, VoiceLine] = {}
        self._player = SoundPlayer(self)
        self._player.changed.connect(self._show_playing)
        self._player.moved.connect(self._show_played)
        self._error = Banner("", Tone.BAD)
        self._error.hide()
        self._search = SearchField("Search your voices")
        self._search.setMaximumWidth(WIDEST_SEARCH)
        self._search.changed.connect(lambda _words: self._filter())
        self._none_found = text("No voice has that in its name", "muted")
        self._none_found.hide()
        self._list = column(gap=12)
        drop = FileDrop(
            SOUND_FILES, "Drop .wav files here", ADVICE, button("Browse…", self._add, Look.TEXT)
        )
        drop.dropped.connect(lambda file: self.add_files([file]))
        content = column(self._none_found, gap=12)
        content.addLayout(self._list)
        content.addWidget(drop)
        content.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, 16, MARGIN - 8, 16)
        layout.setSpacing(12)
        layout.addLayout(self._top())
        layout.addWidget(self._error)
        layout.addWidget(ScrollArea(content), 1)
        layout.addWidget(text(ABOUT, "faint", wrap=True))
        veil = DropVeil(self, "Drop the files to add these voices", _sounds_in)
        veil.dropped.connect(self.add_files)
        self._snackbar = Snackbar(self)

    @property
    def lines(self) -> dict[str, VoiceLine]:
        """By the id of the voice."""
        return self._lines

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._try(self.refresh)

    def refresh(self) -> None:
        """Lines of voices that are still there stay as they are."""
        voices = self._voices.all()
        usual = self._use.usual
        for gone in self._lines.keys() - {voice.id for voice in voices}:
            line = self._lines.pop(gone)
            line.hide()  # it is only thrown away a moment later
            line.deleteLater()
        for place, voice in enumerate(voices):
            line = self._lines.get(voice.id) or self._new_line(voice)
            if self._list.indexOf(line) != place:
                self._list.insertWidget(place, line)
            owners = self._use.characters_with(voice.id)
            whose = default_words(owners) or ("The usual voice" if voice.id == usual else "")
            line.show_voice(voice, whose, owners[0] if owners else None)
        self._show_playing()
        self._filter()

    def add_files(self, files: list[Path]) -> None:
        """One is given a name at once; several go by their file names."""
        if len(files) == 1:
            self._add(files[0])
            return
        problems = []
        for file in files:
            try:
                add_voice(self._voices, file)
            except AppError as error:
                problems.append(error_words(error))
        if added := len(files) - len(problems):
            self._show_change("1 voice was added" if added == 1 else f"{added} voices were added")
        if problems:
            self._show_error(" ".join(problems))

    def _top(self) -> QHBoxLayout:
        deleted = button("Deleted", self._show_deleted, Look.TEXT, Drawing.TRASH)
        add = button("Add a voice", self._add, Look.FILLED, Drawing.PLUS)
        top = row(self._search, None, deleted, add, gap=8)
        top.setStretch(0, 1)
        top.setContentsMargins(0, 0, 8, 0)
        return top

    def _add(self, file: Path | None = None) -> None:
        if voice := ask_new_voice(self, self._voices, file):
            self._show_change(f"{voice.name} was added")

    def _show_change(self, words: str) -> None:
        self._try(self.refresh)
        self._snackbar.say(words)

    def _new_line(self, voice: NamedVoice) -> VoiceLine:
        line = self._lines[voice.id] = VoiceLine(voice)
        line.play_wanted.connect(lambda: self._play(line.voice))
        line.rename_wanted.connect(lambda: self._rename(line.voice))
        line.remove_wanted.connect(lambda: self._remove(line.voice))

        def show(shape: SoundShape | None) -> None:
            if self._lines.get(voice.id) is line:
                line.show_shape(shape)

        self._background.run(lambda: shape_of(voice.file), show, lambda _error: show(None))
        return line

    def _filter(self) -> None:
        wanted = self._search.text().strip().casefold()
        found = {id for id, line in self._lines.items() if wanted in line.voice.name.casefold()}
        for id, line in self._lines.items():
            line.setVisible(id in found)
        self._search.setEnabled(bool(self._lines))
        self._none_found.setVisible(bool(self._lines) and not found)

    def _play(self, voice: NamedVoice) -> None:
        self._error.hide()
        try:
            self._player.toggle(voice.file)
        except OSError:
            self._show_error(f"{voice.name} cannot be played, because its file cannot be read.")

    def _show_playing(self) -> None:
        for line in self._lines.values():
            line.show_playing(self._player.is_playing(line.voice.file))
            if line.voice.file != self._player.file:
                line.picture.show_played(0)

    def _show_played(self, share: float) -> None:
        for line in self._lines.values():
            if line.voice.file == self._player.file:
                line.picture.show_played(share)

    def _rename(self, voice: NamedVoice) -> None:
        name = dialogs.ask_text(self, "Rename", "New name", "Rename", voice.name)
        if name is not None:
            self._try(lambda: self._voices.rename(voice.id, name), self.refresh)

    def _remove(self, voice: NamedVoice) -> None:
        """Says first where it is used."""
        self._try(lambda: self._ask_and_remove(voice))

    def _ask_and_remove(self, voice: NamedVoice) -> None:
        words = "\n\n".join([*_places_words(self._use.places(voice.id)), PUT_BACK])
        if not dialogs.ask(self, f"Remove {voice.name}?", words, "Remove", danger=True):
            return
        if self._player.file == voice.file:
            self._player.stop()
        removed = self._use.remove(voice.id)
        self.refresh()
        self._snackbar.say(
            f"{voice.name} was removed",
            "Undo",
            lambda: self._try(lambda: self._deleted.restore(removed.name), self.refresh),
        )

    def _show_deleted(self) -> None:
        dialog = RestoreDialog("Deleted voices", self._deleted.all, self._deleted.restore, self)
        dialog.exec()
        dialog.deleteLater()
        self._try(self.refresh)

    def _try(self, *steps: Callable[[], object]) -> None:
        """One after the other, until one is not possible."""
        self._error.hide()
        try:
            for step in steps:
                step()
        except AppError as error:
            self._show_error(error_words(error))

    def _show_error(self, words: str) -> None:
        self._error.show_words(words, Tone.BAD)
        self._error.show()


def _sounds_in(paths: list[Path]) -> list[Path]:
    return [path for path in paths if path.suffix.lower() in SOUND_FILES]


def _places_words(places: VoicePlaces) -> list[str]:
    lines = []
    if places.characters:
        lines.append(
            f"It is the default voice of {', '.join(places.characters)}. "
            "Without it, their videos use the usual voice from Settings."
        )
    if places.videos:
        lines.append(f"Videos that use it: {', '.join(places.videos)}.")
    if places.is_usual:
        lines.append(
            "It is the usual voice in Settings, for everyone without a voice of their own."
        )
    return lines
