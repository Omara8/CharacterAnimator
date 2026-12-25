"""From a recording to words and times, choosing the model and the processor on the way."""

from collections.abc import Callable
from dataclasses import replace

import numpy as np

from characteranimator.ai_folder import AiFolder
from characteranimator.config import SpeechSettings
from characteranimator.transcribing.models import choose_model
from characteranimator.transcribing.processors import Processor, choose_processor, main_processor
from characteranimator.transcribing.recogniser import Recogniser, Transcript
from characteranimator.transcribing.samples import SAMPLE_RATE
from characteranimator.transcribing.silence import measure_level, split_at_silences
from characteranimator.transcribing.word_times import correct_times

LONGEST_PIECE_S = 20.0  # shorter than the 30 seconds Whisper listens to at a time


def transcribe(
    samples: np.ndarray,
    settings: SpeechSettings,
    folder: AiFolder,
    log: Callable[[str], None],
) -> Transcript:
    """The words heard in `samples` (at `SAMPLE_RATE`) with their times."""
    model = choose_model(settings, folder.path)
    level = measure_level(samples, SAMPLE_RATE)
    pieces = split_at_silences(level, LONGEST_PIECE_S)

    def listen(processor: Processor) -> Transcript:
        where = "graphics card" if processor.is_card else "processor"
        log(f"timing: listening with {model.name} on the {where}. {processor.reason}")
        return Recogniser(model, processor).transcribe(samples, pieces, settings.language)

    transcript = _with_fallback(listen, choose_processor(settings.device, folder.card_libraries))
    return replace(transcript, words=correct_times(transcript.words, level))


def _with_fallback(listen: Callable[[Processor], Transcript], processor: Processor) -> Transcript:
    """If the graphics card fails (out of memory, say), start again on the processor."""
    if not processor.is_card:
        return listen(processor)
    try:
        return listen(processor)
    except RuntimeError as error:
        fallback = main_processor(f"The graphics card could not do it: {error}.")
    return listen(fallback)
