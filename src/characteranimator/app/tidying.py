"""Removes what earlier runs of the app could not remove themselves."""

from collections.abc import Iterator
from pathlib import Path

from characteranimator.app.data_folder import CHARACTERS_FOLDER
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import videos_dir
from characteranimator.core.checkpoint import CHECKPOINT_FOLDER
from characteranimator.core.temporary import remove_abandoned


def tidy(settings: SettingsStore, project_root: Path) -> None:
    """Finished work, `.trash` and downloads that can go on are never touched."""
    characters = project_root / CHARACTERS_FOLDER
    videos = videos_dir(settings.load(), project_root)
    remove_abandoned([project_root, *_with_folders_in(characters), *_with_folders_in(videos)])


def _with_folders_in(shelf: Path) -> Iterator[Path]:
    if not shelf.is_dir():
        return
    yield shelf
    for item in shelf.iterdir():
        if item.is_dir():
            yield from (item, item / CHECKPOINT_FOLDER)
