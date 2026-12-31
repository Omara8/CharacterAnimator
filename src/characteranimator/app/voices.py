"""The voices a user can choose from, and one spoken sentence to try them."""

import logging
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from characteranimator.ai_folder import AiFolder, ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.config import VoiceSettings, tool_paths
from characteranimator.core.temporary import temporary_file
from characteranimator.core.tools import ToolPathError, locate
from characteranimator.transcribing.heard_sample import words_in_sample
from characteranimator.voices.conversion import SoundConverter
from characteranimator.voices.engine import (
    Voice,
    VoiceEngine,
    VoiceModel,
    VoiceProgramNotRunning,
)
from characteranimator.voices.generator import VoiceGenerator
from characteranimator.voices.mastering import LoudnessMaster

logger = logging.getLogger(__name__)

TEST_SENTENCE = "Hello, this is how I will sound in your next video."
# Trying a few voices should start the engine only once.
LINGER_SECONDS = 60
TEST_FILE = "voice-test.wav"


@dataclass(frozen=True)
class VoiceOffer:
    """What can be chosen now. `problem` says why nothing can, when the engine cannot start."""

    models: list[VoiceModel]
    voices: list[Voice]
    problem: str = ""


class VoiceService:
    def __init__(self, engine: VoiceEngine, settings: SettingsStore, project_root: Path):
        self.library = VoiceLibrary(project_root)
        self._engine = engine
        self._settings = settings
        self._project_root = project_root

    def offer(self) -> VoiceOffer:
        """Only models that can speak now, without a download."""
        try:
            with self._awake():
                models = [model for model in self._engine.list_models() if model.available]
                return VoiceOffer(models, self._engine.list_voices())
        except VoiceProgramNotRunning as error:
            return VoiceOffer([], [], f"{error}. {error.fix}.")

    def test(self, voice: VoiceSettings) -> Path:
        """Speak one sentence, in the way a video would, and give the sound file."""
        ffmpeg = self._ffmpeg()
        converter = SoundConverter(ffmpeg)
        master = LoudnessMaster(ffmpeg, converter)
        generator = VoiceGenerator(
            self._engine, converter, master, lambda file: self._hear(ffmpeg, file), logger.info
        )
        target = temporary_file(TEST_FILE)
        with self._awake():
            generator.generate(TEST_SENTENCE, voice, self._project_root, target)
        return target

    def _awake(self) -> AbstractContextManager[None]:
        return self._engine.awake(self._folder, logger.info, linger=LINGER_SECONDS)

    @property
    def _folder(self) -> AiFolder:
        return ai_folder(self._settings.load(), self._project_root)

    def _hear(self, ffmpeg: Path, sample: Path) -> str:
        speech = self._settings.effective().speech
        return words_in_sample(ffmpeg, sample, speech, self._folder, logger.info)

    def _ffmpeg(self) -> Path:
        chosen = tool_paths(self._settings.load()).get("ffmpeg")
        try:
            found = locate("ffmpeg", chosen, self._project_root)
        except ToolPathError as error:
            raise AppError(str(error), "Correct its place in Health Check") from error
        if found is None:
            raise AppError("FFmpeg was not found", "Open Health Check to set it up")
        return found.path
