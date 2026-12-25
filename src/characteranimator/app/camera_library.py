"""The camera places the user saved under a name, for every video and for live."""

import re

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import READY_CAMERAS, CameraPlace

LONGEST_NAME = 24
NAME = re.compile(rf"\w[\w -]{{0,{LONGEST_NAME - 1}}}")


class CameraLibrary:
    def __init__(self, settings: SettingsStore):
        self._settings = settings

    @property
    def saved(self) -> dict[str, CameraPlace]:
        return self._settings.effective().cameras

    @property
    def all(self) -> dict[str, CameraPlace]:
        """The ready ones first."""
        return READY_CAMERAS | self.saved

    def save(self, name: str, place: CameraPlace) -> None:
        """A saved place with the same name is replaced."""
        name = " ".join(name.lower().split())
        if name in READY_CAMERAS:
            raise AppError(f"'{name}' is always there", "Choose another name")
        if not NAME.fullmatch(name):
            raise AppError(
                f"'{name}' cannot be a name",
                f"Use up to {LONGEST_NAME} letters, numbers, spaces and dashes",
            )
        self._settings.change(f"cameras.{name}", place.model_dump())

    def remove(self, name: str) -> None:
        self._settings.reset(f"cameras.{name}")
