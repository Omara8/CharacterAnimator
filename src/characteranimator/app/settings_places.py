"""Folders the user can move to another place, and when that is allowed."""

from pathlib import Path

from characteranimator import ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.jobs import JobRunner
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import videos_dir


class ChosenFolder:
    """What is in the old folder stays there when another one is chosen."""

    setting: str

    def __init__(self, settings: SettingsStore, jobs: JobRunner, project_root: Path):
        self._settings = settings
        self._jobs = jobs
        self._project_root = project_root

    @property
    def path(self) -> Path:
        raise NotImplementedError

    def refuse_while_busy(self) -> None:
        if self._jobs.current or self._jobs.waiting:
            raise AppError("A video is being made", "Wait until it is done, or stop it first")

    def move_to(self, folder: Path) -> bool:
        """Use another folder. False if it is the same."""
        self.refuse_while_busy()
        if folder.resolve() == self.path:
            return False
        self._settings.change(self.setting, str(folder))
        return True


class VideosFolder(ChosenFolder):
    setting = "videos_folder"

    @property
    def path(self) -> Path:
        return videos_dir(self._settings.load(), self._project_root)


class AiPlace(ChosenFolder):
    """Where the voice engine and the models are."""

    setting = ai_folder.SETTING

    @property
    def path(self) -> Path:
        return self._files.path

    @property
    def has_engine(self) -> bool:
        return self._files.has_engine

    @property
    def _files(self) -> ai_folder.AiFolder:
        return ai_folder.ai_folder(self._settings.load(), self._project_root)
