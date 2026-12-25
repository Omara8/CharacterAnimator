"""Which of the downloaded models the app uses, and using another one."""

from contextlib import suppress
from pathlib import Path

from characteranimator.ai_folder import ai_folder
from characteranimator.app.settings_speech import SpeechChoice
from characteranimator.app.settings_store import SettingsStore
from characteranimator.core.stage import StageError
from characteranimator.transcribing.models import choose_model
from characteranimator.voices.speaking_models import MODELS, speaking_models

SPEAKING = {model.id for model in MODELS}
LISTENING = {"faster-whisper-small", "faster-whisper-large-v3"}


class ModelsInUse:
    def __init__(self, settings: SettingsStore, project_root: Path):
        self._settings = settings
        self._project_root = project_root
        self._speech = SpeechChoice(settings, project_root)

    def now(self) -> set[str]:
        """The id of the model that speaks, and of the one that listens."""
        folder = ai_folder(self._settings.load(), self._project_root)
        settings = self._settings.effective()
        usual = next((each.id for each in speaking_models(folder) if each.is_default), None)
        in_use = {settings.voice.model or usual}
        with suppress(StageError):
            in_use.add(choose_model(settings.speech, folder.path).folder.name)
        return in_use & (SPEAKING | LISTENING)

    def use(self, item_id: str) -> None:
        if item_id in SPEAKING:
            self._settings.change("voice.model", item_id)
        else:
            folder = ai_folder(self._settings.load(), self._project_root)
            self._speech.use_folder(folder.model(item_id))
