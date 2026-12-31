"""Picks the default voice of a character, or none."""

from collections.abc import Callable

from PySide6.QtCore import Signal

from characteranimator.app.characters import Character
from characteranimator.app.voice_library import NamedVoice, VoiceLibrary
from characteranimator.window.icons import Drawing
from characteranimator.window.voice_choice import VoicePicker
from characteranimator.window.voice_menu import MenuEntry, VoiceMenu


def default_words(characters: list[Character]) -> str:
    """Whose default voice it is; empty when it is nobody's."""
    return f"Default of {', '.join(each.name for each in characters)}" if characters else ""


class DefaultVoiceChoice(VoicePicker):
    picked = Signal(object)  # the id of a voice, or None

    def __init__(
        self,
        character: Character,
        voices: VoiceLibrary,
        characters_with: Callable[[str], list[Character]],
    ):
        """`characters_with` gives those whose default voice is the one with that id."""
        super().__init__(voices, "Default voice")
        self._characters_with = characters_with
        self.show_character(character)

    def show_character(self, character: Character) -> None:
        self._character = character
        self.refresh()

    def _words(self) -> str:
        return self._name_of(self._character.credits.voice)

    def _menu(self, voices: list[NamedVoice]) -> VoiceMenu:
        now = self._character.credits.voice
        nobody = MenuEntry(
            "No default voice",
            lambda: self.picked.emit(None),
            drawing=Drawing.DASH_RING,
            is_chosen=now is None,
        )
        return VoiceMenu(
            self,
            f"{self._character.name}'s default voice",
            [self._entry(voice, self._note_of(voice), voice.id == now) for voice in voices],
            [nobody, self._adding()],
        )

    def _note_of(self, voice: NamedVoice) -> str:
        if voice.id == self._character.credits.voice:
            return "Picked by itself in new videos"
        return default_words(self._characters_with(voice.id))

    def _pick(self, voice_id: str) -> None:
        self.picked.emit(voice_id)
