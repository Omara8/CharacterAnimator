"""Looks at a sound file before it joins the voices, so that it can really read scripts."""

from pathlib import Path

from characteranimator.app.errors import AppError
from characteranimator.app.sound_shape import sound_seconds
from characteranimator.app.voice_library import NamedVoice, VoiceLibrary
from characteranimator.voices.generator import LONGEST_SAMPLE_SECONDS

BEST_LENGTH = f"5 to {LONGEST_SAMPLE_SECONDS} seconds"


def check_voice(sound: Path) -> None:
    """Raises AppError when no voice can be copied from the file."""
    seconds = sound_seconds(sound)
    if seconds is None:
        raise AppError(
            f"{sound.name} cannot be read as sound", "Choose a sound file ending in .wav or .mp3"
        )
    if seconds > LONGEST_SAMPLE_SECONDS:
        raise AppError(
            f"{sound.name} is {seconds:.0f} seconds long, which is too long to copy a voice from",
            f"Choose a sound file of {BEST_LENGTH}",
        )


def add_voice(voices: VoiceLibrary, sound: Path, name: str = "") -> NamedVoice:
    """Without a name it takes the file's name."""
    check_voice(sound)
    return voices.add(sound, name)
