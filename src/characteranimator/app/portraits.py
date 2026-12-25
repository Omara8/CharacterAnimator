"""Keeps one small picture of each character, drawn once and again when the character changes."""

from collections.abc import Callable
from pathlib import Path

from PIL import Image

from characteranimator.app.characters import Character
from characteranimator.character_kind import MODEL_FILE, RIG_FILE, CharacterKind

PORTRAIT_FILE = "portrait.png"


class Portraits:
    def __init__(self, draw: Callable[[Path], Image.Image]):
        self._draw = draw

    def of(self, character: Character) -> Path:
        """The picture's file. Drawing it the first time takes about a second."""
        portrait = character.folder / PORTRAIT_FILE
        is_model = character.kind is CharacterKind.MODEL
        source = character.folder / (MODEL_FILE if is_model else RIG_FILE)
        if not portrait.is_file() or portrait.stat().st_mtime < source.stat().st_mtime:
            self._draw(character.folder).save(portrait)
        return portrait
