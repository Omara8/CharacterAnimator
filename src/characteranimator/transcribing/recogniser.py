"""Runs a faster-whisper model over the pieces of a recording."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np

from characteranimator.transcribing.models import SpeechModel
from characteranimator.transcribing.processors import Processor
from characteranimator.transcribing.samples import SAMPLE_RATE
from characteranimator.transcribing.silence import Span
from characteranimator.transcribing.timing import HeardWord

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

LANGUAGE_CHECK_PIECES = 4  # of 30 seconds each
# The filter finds the start of speech up to half a second late, so it needs generous padding.
SILENCE_FILTER = {"min_silence_duration_ms": 1000, "speech_pad_ms": 400}
# Whisper starts a new word with a space. Languages without spaces start one with a letter.
FRAGMENT = re.compile(r"[^\w\s]|\d")


@dataclass(frozen=True)
class Transcript:
    words: list[HeardWord]
    language: str  # a code such as "en"


def open_model(model: SpeechModel, processor: Processor) -> "WhisperModel":
    from faster_whisper import WhisperModel

    return WhisperModel(
        str(model.folder),
        device=processor.device,
        compute_type=processor.compute_type,
        cpu_threads=processor.threads,
        local_files_only=True,
    )


class Recogniser:
    def __init__(self, model: SpeechModel, processor: Processor):
        self._model = open_model(model, processor)

    def transcribe(
        self, samples: np.ndarray, pieces: list[Span], language: str | None
    ) -> Transcript:
        """Hear each piece on its own, all in one language (detected when not given)."""
        language = language or self._detect_language(samples)
        words = [word for piece in pieces for word in self._hear(samples, piece, language)]
        return Transcript(words, language)

    def _detect_language(self, samples: np.ndarray) -> str:
        if not self._model.model.is_multilingual:
            return "en"
        language, _, _ = self._model.detect_language(
            samples, language_detection_segments=LANGUAGE_CHECK_PIECES
        )
        return language

    def _hear(self, samples: np.ndarray, piece: Span, language: str) -> list[HeardWord]:
        # Without the silence filter, or with earlier text fed back in, Whisper invents sentences.
        segments, _ = self._model.transcribe(
            piece.cut(samples, SAMPLE_RATE),
            language=language,
            beam_size=5,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=SILENCE_FILTER,
            condition_on_previous_text=False,
        )
        return [
            replace(
                word,
                text=word.text.strip(),
                start=piece.start + word.start,
                end=piece.start + word.end,
            )
            for word in join_fragments(
                HeardWord(word.word, float(word.start), float(word.end), float(word.probability))
                for segment in segments
                for word in segment.words or []
            )
        ]


def join_fragments(words: Iterable[HeardWord]) -> list[HeardWord]:
    """Put back together what Whisper splits, such as "$312" and ".5", or "25", "-50" and "%"."""
    joined: list[HeardWord] = []
    for word in words:
        if joined and FRAGMENT.match(word.text):
            first = joined[-1]
            certainty = min(first.certainty, word.certainty)
            joined[-1] = HeardWord(first.text + word.text, first.start, word.end, certainty)
        else:
            joined.append(word)
    return joined
