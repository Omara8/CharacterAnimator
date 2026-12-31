"""Finds out who comes on stage when nobody was asked for."""

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.character_kind import CharacterKind


def usual_character(settings: SettingsStore, characters: CharacterLibrary) -> str:
    """The one chosen for Live; the first 3D character when that is a 2D puppet or none."""
    chosen = settings.effective().character_for_live
    if chosen and characters.get(chosen).kind is CharacterKind.MODEL:
        return chosen
    for character in characters.all():
        if character.kind is CharacterKind.MODEL:
            return character.id
    raise AppError("There is no 3D character yet", "Add one on the Characters screen")
