"""Settings: what a video starts with when it has no choice of its own."""

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.settings_store import SettingsStore
from characteranimator.window.look_cards import LookCards
from characteranimator.window.settings_parts import SettingsSaver, fill_page
from characteranimator.window.widgets import text


class DefaultsSection(QWidget):
    def __init__(self, settings: SettingsStore, saver: SettingsSaver, characters: CharacterLibrary):
        super().__init__()
        self._settings = settings
        self._saver = saver
        self._characters = characters
        self._look = LookCards(CameraLibrary(settings))
        self._look.character_picked.connect(lambda value: saver.change("puppet", value))
        self._look.changed.connect(self._save)
        about = "A video uses these until you choose something else in the video itself."
        fill_page(self, text(about, "muted", wrap=True), self._look)
        saver.settled.connect(self.refresh)
        self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """The Characters screen may have changed the list or the one in use."""
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        settings = self._settings.effective()
        self._look.show_look(self._characters.all(), settings.puppet, settings)

    def _save(self, changes: dict[str, object]) -> None:
        def save() -> None:
            for key, value in changes.items():
                self._settings.change(key, value)

        self._saver.run(save)
