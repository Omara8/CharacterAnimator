"""Hears a few seconds of speech at a time, quickly enough to follow someone who is talking."""

from collections.abc import Callable
from typing import TYPE_CHECKING

import numpy as np

from characteranimator.ai_folder import AiFolder
from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError
from characteranimator.transcribing.models import SpeechModel, choose_model
from characteranimator.transcribing.processors import choose_processor
from characteranimator.transcribing.recogniser import open_model
from characteranimator.transcribing.samples import SAMPLE_RATE

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

LANGUAGE = "en"  # the rules that give words a meaning are English
# In noise Whisper writes "Thank you", but then doubts by more than this that anyone spoke.
MOST_DOUBT = 0.7
LONGEST_ANSWER = 60  # word pieces; a few seconds of speech never have more


class QuickEar:
    def __init__(self, settings: Callable[[], SpeechSettings], folder: Callable[[], AiFolder]):
        self._settings = settings
        self._folder = folder
        self._model: WhisperModel | None = None
        self._chosen: SpeechModel | None = None  # what `_model` was opened from

    def wake(self) -> None:
        """Raises StageError without a speech model, or a graphics card that can run it."""
        settings, folder = self._settings(), self._folder()
        model = choose_model(settings, folder.path)
        if self._model and model == self._chosen:
            self._model.model.load_model()
            return
        processor = choose_processor(settings.device, folder.card_libraries)
        if not processor.is_card:
            raise StageError(f"The processor alone is too slow for this. {processor.reason}")
        self._model, self._chosen = open_model(model, processor), model

    def hear(self, rate: int, samples: np.ndarray) -> str:
        segments, _ = self._model.transcribe(
            at_model_rate(rate, samples),
            language=LANGUAGE,
            beam_size=1,
            temperature=0,
            without_timestamps=True,
            condition_on_previous_text=False,
            max_new_tokens=LONGEST_ANSWER,
        )
        return " ".join(
            segment.text.strip() for segment in segments if segment.no_speech_prob <= MOST_DOUBT
        )

    def sleep(self) -> None:
        """Gives back the graphics memory. Waking up again is quicker than the first time."""
        if self._model:
            self._model.model.unload_model()


def at_model_rate(rate: int, samples: np.ndarray) -> np.ndarray:
    """The same sound with `SAMPLE_RATE` samples a second, without what that is too few for."""
    length = round(len(samples) * SAMPLE_RATE / rate)
    waves = np.fft.rfft(samples)[: length // 2 + 1]
    return (np.fft.irfft(waves, length) * length / len(samples)).astype(np.float32)
