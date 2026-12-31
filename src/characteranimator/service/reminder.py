"""The list of hotkeys as a process of its own, which goes when the one that hears the keys ends."""

import os
import threading

from PySide6.QtWidgets import QApplication

from characteranimator.app.hotkeys import known_now, reminder_of
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import CONFIG_FILE, PROJECT_ROOT
from characteranimator.service.keys_door import KeysLine
from characteranimator.service.reminder_window import ReminderWindow


def show_reminder() -> None:
    """Returns only when it cannot be shown."""
    settings = SettingsStore(CONFIG_FILE)
    hotkeys = settings.effective().hotkeys
    names_someone = any(one.action == "character" and one.value for one in hotkeys.in_use)
    known = known_now(settings, _character_names() if names_someone else {})
    application = QApplication(["CharacterAnimator"])
    window = ReminderWindow(reminder_of(hotkeys, known), hotkeys.reminder)
    window.show_at_the_side()
    threading.Thread(target=_end_with_the_keys, daemon=True).start()
    application.exec()


def _character_names() -> dict[str, str]:
    """Loaded only when needed, so that the list comes up quickly."""
    from characteranimator.app.characters import CharacterLibrary
    from characteranimator.app.data_folder import CHARACTERS_FOLDER

    characters = CharacterLibrary(PROJECT_ROOT / CHARACTERS_FOLDER, checks={})
    return {one.id: one.name for one in characters.all()}


def _end_with_the_keys() -> None:
    KeysLine().stay()
    os._exit(0)  # the other thread is busy with the window
