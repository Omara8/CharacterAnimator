"""Asks for a sound file and a name, and adds them to the voices."""

from pathlib import Path

from PySide6.QtWidgets import QWidget

from characteranimator.app.errors import AppError
from characteranimator.app.new_voice import add_voice, check_voice
from characteranimator.app.voice_library import SOUND_FILES, NamedVoice, VoiceLibrary
from characteranimator.window.file_picking import choose_file
from characteranimator.window.material import dialogs
from characteranimator.window.widgets import error_words

KINDS = f"Sound ({' '.join(f'*{suffix}' for suffix in SOUND_FILES)})"


def ask_new_voice(
    parent: QWidget, voices: VoiceLibrary, sound: Path | None = None
) -> NamedVoice | None:
    """Without a `sound` it asks for the file first. None when cancelled or not possible."""
    sound = sound or choose_file(parent, "Choose a sound file with the voice", KINDS)
    if sound is None:
        return None
    try:
        check_voice(sound)
        name = dialogs.ask_text(parent, "Add a voice", "Name", "Add", sound.stem)
        return add_voice(voices, sound, name) if name else None
    except AppError as error:
        dialogs.tell(parent, "This voice was not added", error_words(error))
        return None
