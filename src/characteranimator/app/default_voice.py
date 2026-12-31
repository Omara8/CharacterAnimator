"""Gives a video without a voice of its own the default voice of its character."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from characteranimator.app.credits import CREDITS_FILE, Credits
from characteranimator.app.data_folder import CHARACTERS_FOLDER
from characteranimator.app.errors import AppError
from characteranimator.app.json_file import read_json
from characteranimator.app.settings_model import merged
from characteranimator.app.voice_library import NamedVoice, VoiceLibrary

NO_VOICE = {"voice": None, "sample": None, "sample_text": None}  # settings that name nobody


@dataclass(frozen=True)
class DefaultVoice:
    character: str  # the name people see
    id: str
    voice: NamedVoice | None  # None when its file is gone

    @property
    def note(self) -> str:
        """Whose voice it is, for a list of voices."""
        return f"{self.character}'s default voice"


class DefaultVoices:
    def __init__(self, project_root: Path):
        self._characters = project_root / CHARACTERS_FOLDER
        self._voices = VoiceLibrary(project_root)

    def of(self, character: str | None) -> DefaultVoice | None:
        """None when no default was chosen for the character, or its details are damaged."""
        if not character:
            return None
        try:
            credits = read_json(self._characters / character / CREDITS_FILE, Credits)
        except AppError:
            return None
        if not credits.voice:
            return None
        return DefaultVoice(credits.name or character, credits.voice, self._find(credits.voice))

    def fill_in(self, general: dict, own: dict, character: str | None) -> dict:
        """The settings of a video: its `own` over the `general` ones, and who speaks in it.

        That is the voice in `own`, else the default voice of its character when its file is
        there, else the general one.
        """
        config, voice = merged(general, own), own.get("voice") or {}
        if names_a_voice(voice):
            return config
        default = self.of(character)
        if default and default.voice:
            return merged(config, {"voice": settings_of(default.voice)})
        if "voice" in voice or "sample" in voice:  # set to none, to go by the default voice
            usual = general.get("voice") or {}
            return merged(config, {"voice": {name: usual.get(name) for name in NO_VOICE}})
        return config

    def _find(self, voice_id: str) -> NamedVoice | None:
        try:
            return self._voices.get(voice_id)
        except AppError:
            return None


def names_a_voice(voice: dict[str, Any]) -> bool:
    """Whether these voice settings say who speaks, and not only how."""
    return bool(voice.get("voice") or voice.get("sample"))


def settings_of(voice: NamedVoice) -> dict[str, Any]:
    """The voice settings that let a voice of the library read the script."""
    return {"voice": None, "sample": str(voice.file), "sample_text": voice.text}
