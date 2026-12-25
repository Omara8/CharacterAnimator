"""Reads, checks and saves config.yaml without ever losing what the user wrote in it."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from characteranimator.app.errors import AppError
from characteranimator.app.files import (
    copy_file_safely,
    move,
    read_text,
    unused_path,
    write_text_safely,
)
from characteranimator.app.settings_model import (
    AppSettings,
    problems_in,
    value_at,
    with_defaults,
    with_value,
    without_value,
)


class SettingsStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> dict:
        """The settings exactly as the file has them. No file means no settings."""
        if not self.path.is_file():
            return {}
        try:
            data = yaml.safe_load(read_text(self.path))
        except yaml.YAMLError as error:
            raise self._unreadable(_place(error)) from error
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise self._unreadable("")
        return data

    def problems(self) -> list[str]:
        """Settings with a wrong name or value, one sentence each."""
        return problems_in(self.load())

    def effective(self) -> AppSettings:
        """Every setting with its default filled in."""
        settings = self.load()
        _refuse(problems_in(settings))
        return with_defaults(settings)

    def value(self, key: str) -> Any:
        """One setting by dotted key, for example `output.fps`; its default when not set."""
        return value_at(self.effective().model_dump(), key)

    def change(self, key: str, value: Any) -> None:
        """Set one value. Refused when the value is wrong; the file then stays as it was."""
        self._save_checked(lambda settings: with_value(settings, key, value))

    def reset(self, key: str) -> None:
        """Go back to the default of one value, or of a whole section."""
        self._save_checked(lambda settings: without_value(settings, key))

    def save(self, settings: dict) -> None:
        """Replace all settings at once."""
        self._save_checked(lambda _settings: settings)

    def set_aside(self) -> Path:
        """Rename a file that cannot be read, so the app starts with defaults. Nothing is lost."""
        target = unused_path(self.path.parent, f"{self.path.stem}-old", self.path.suffix)
        move(self.path, target)
        return target

    def _save_checked(self, edit: Callable[[dict], dict]) -> None:
        """Only problems the edit itself brings are refused, so faults can be fixed one by one."""
        before = self.load()
        after = edit(before)
        known = problems_in(before)
        _refuse([problem for problem in problems_in(after) if problem not in known])
        self._keep_hand_written_copy(before)
        write_text_safely(self.path, _as_yaml(after))

    def _keep_hand_written_copy(self, settings: dict) -> None:
        """Saving drops comments and layout, so a file the user typed is kept as `.bak`."""
        if self.path.is_file() and read_text(self.path) != _as_yaml(settings):
            copy_file_safely(self.path, self.path.with_name(f"{self.path.name}.bak"))

    def _unreadable(self, place: str) -> AppError:
        return AppError(
            f"The settings file {self.path} could not be read{place}",
            "Correct it in a text editor, or let the app set it aside and start with defaults",
        )


def _as_yaml(settings: dict) -> str:
    return yaml.safe_dump(settings, sort_keys=False, allow_unicode=True)


def _place(error: yaml.YAMLError) -> str:
    mark = getattr(error, "problem_mark", None)
    return f": there is a mistake near line {mark.line + 1}" if mark else ""


def _refuse(problems: list[str]) -> None:
    if problems:
        raise AppError("; ".join(problems), "Correct this in Settings")
