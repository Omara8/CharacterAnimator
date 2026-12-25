"""Which speech model hears the words, and on what. It only ever uses models already here."""

from dataclasses import dataclass
from pathlib import Path

from characteranimator.ai_folder import AiFolder, ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError
from characteranimator.transcribing.models import SpeechModel, choose_model, find_models
from characteranimator.transcribing.processors import choose_processor

SETTING = "speech.model"


@dataclass(frozen=True)
class SpeechOverview:
    models: list[SpeechModel]  # every one that can be chosen
    in_use: SpeechModel | None
    problem: str  # why none is in use
    hardware: str  # what hears the words now, and why


class SpeechChoice:
    def __init__(self, settings: SettingsStore, project_root: Path):
        self._settings = settings
        self._project_root = project_root

    def look(self) -> SpeechOverview:
        """Slow: it reads the models on the disk and asks the graphics card."""
        speech = self._settings.effective().speech
        models, in_use, problem = find_models(self._folder.path), None, ""
        try:
            in_use = choose_model(speech, self._folder.path)
        except StageError as error:
            problem = f"{error}. {error.fix}."
        if in_use and in_use.folder not in [model.folder for model in models]:
            models.append(in_use)
        processor = choose_processor(speech.device, self._folder.card_libraries)
        place = "Graphics card" if processor.is_card else "Processor"
        return SpeechOverview(models, in_use, problem, f"{place}. {processor.reason}")

    @property
    def _folder(self) -> AiFolder:
        return ai_folder(self._settings.load(), self._project_root)

    @property
    def is_automatic(self) -> bool:
        return not self._settings.effective().speech.model

    def use_best(self) -> None:
        self._settings.reset(SETTING)

    def use_folder(self, folder: Path) -> None:
        """Refused when the folder holds no speech model, or one for the wrong language."""
        language = self._settings.effective().speech.language
        try:
            choose_model(SpeechSettings(model=str(folder), language=language), folder)
        except StageError as error:
            raise AppError(
                str(error), "Choose a folder with every file of a faster-whisper model in it"
            ) from error
        self._settings.change(SETTING, str(folder))
