"""Turns separately spoken lines into one even, naturally paced track."""

from dataclasses import dataclass

import numpy as np

from characteranimator.voices.engine import Speech, VoiceError

FRAME_SECONDS = 0.02
# Quieter than this fraction of the loudest moment counts as silence (-40 dB).
SILENCE_FRACTION = 0.01
KEPT_EDGE_SECONDS = 0.04
FADE_SECONDS = 0.01
LINE_LEVEL = 0.1

START_PAUSE_SECONDS = 0.15
SENTENCE_PAUSE_SECONDS = 0.3
PARAGRAPH_PAUSE_SECONDS = 0.75


@dataclass(frozen=True)
class SpokenLine:
    speech: Speech
    ends_paragraph: bool


def join_lines(lines: list[SpokenLine]) -> Speech:
    """Trim, level and join lines that share one sample rate, with a pause after each."""
    sample_rate = lines[0].speech.sample_rate
    pieces = [_silence(START_PAUSE_SECONDS, sample_rate)]
    for line in lines:
        pause = PARAGRAPH_PAUSE_SECONDS if line.ends_paragraph else SENTENCE_PAUSE_SECONDS
        pieces += [tidy_line(line.speech), _silence(pause, sample_rate)]
    return Speech(np.concatenate(pieces), sample_rate)


def tidy_line(speech: Speech) -> np.ndarray:
    """The line without silence at its ends, brought to the common level, with soft edges."""
    loudness = _frame_loudness(speech)
    voiced = np.flatnonzero(loudness > loudness.max(initial=0) * SILENCE_FRACTION)
    if not voiced.size:
        raise VoiceError(
            "The voice model returned silence for one of the sentences",
            "Try again, or choose another voice model",
        )
    frame = _frame_length(speech.sample_rate)
    edge = round(KEPT_EDGE_SECONDS * speech.sample_rate)
    start = max(0, voiced[0] * frame - edge)
    trimmed = speech.samples[start : (voiced[-1] + 1) * frame + edge]
    level = np.sqrt(np.mean(loudness[voiced] ** 2))
    return _soften_edges(trimmed * (LINE_LEVEL / level), speech.sample_rate)


def _frame_length(sample_rate: int) -> int:
    return round(FRAME_SECONDS * sample_rate)


def _frame_loudness(speech: Speech) -> np.ndarray:
    frame = _frame_length(speech.sample_rate)
    padded = np.pad(speech.samples, (0, -len(speech.samples) % frame))
    return np.sqrt(np.mean(padded.reshape(-1, frame) ** 2, axis=1))


def _soften_edges(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    length = min(round(FADE_SECONDS * sample_rate), len(samples) // 2)
    ramp = np.linspace(0, 1, length)
    envelope = np.concatenate([ramp, np.ones(len(samples) - 2 * length), ramp[::-1]])
    return samples * envelope


def _silence(seconds: float, sample_rate: int) -> np.ndarray:
    return np.zeros(round(seconds * sample_rate))
