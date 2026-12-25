"""What was said, when, and how strongly: words grouped into phrases, with the voice's energy."""

import re
from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np

from characteranimator.performance.sections import section_starts

SENTENCE_END = re.compile(r"[.!?…]+[\"')\]]*$")
ABBREVIATION = re.compile(r"(?i)^\W*(?:mr|mrs|ms|dr|st|vs|jr|sr|e\.g|i\.e)\.$")
PHRASE_PAUSE_S = 0.45
LOUDNESS_WINDOW_S = 0.04
LOUD_PERCENTILE = 93


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float
    tag: str = ""
    camera: str = ""  # the one the script asks for here


@dataclass(frozen=True)
class Phrase:
    words: tuple[Word, ...]
    energy: float  # 1 = this speaker's usual; above is louder and faster
    opens_section: bool

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end

    @property
    def is_question(self) -> bool:
        return "?" in self.words[-1].text

    def word_at(self, time: float) -> Word:
        """The word that starts nearest to `time`."""
        return min(self.words, key=lambda word: abs(word.start - time))


@dataclass(frozen=True)
class Speech:
    phrases: tuple[Phrase, ...]
    duration: float
    loudness: np.ndarray  # 0..1, one value per video frame
    fps: int

    @property
    def words(self) -> tuple[Word, ...]:
        return tuple(word for phrase in self.phrases for word in phrase.words)

    def loudness_during(self, word: Word) -> float:
        first = int(word.start * self.fps)
        last = max(first + 1, int(min(word.end, word.start + 0.8) * self.fps))
        heard = self.loudness[first:last]
        return float(heard.mean()) if len(heard) else 0.0


def loudness_per_frame(samples: np.ndarray, rate: int, fps: int, frames: int) -> np.ndarray:
    window = max(1, int(LOUDNESS_WINDOW_S * rate))
    power = np.convolve(samples.astype(float) ** 2, np.ones(window) / window, "same")
    level = np.sqrt(np.maximum(power, 0))
    top = np.percentile(level, LOUD_PERCENTILE) or 1.0
    at = np.minimum((np.arange(frames) / fps * rate).astype(int), len(level) - 1)
    return np.clip(level[at] / top, 0, 1)


def _ends_sentence(word: Word) -> bool:
    return bool(SENTENCE_END.search(word.text)) and not ABBREVIATION.match(word.text)


def _split(words: list[Word]) -> list[list[Word]]:
    groups: list[list[Word]] = [[]]
    for word, following in zip(words, [*words[1:], None], strict=True):
        groups[-1].append(word)
        if following is None:
            break
        pause = following.start - word.end
        is_tagged = (following.tag, following.camera) != (word.tag, word.camera)
        if _ends_sentence(word) or pause > PHRASE_PAUSE_S or is_tagged:
            groups.append([])
    return groups


def _energies(groups: list[list[Word]], loudness: np.ndarray, fps: int) -> list[float]:
    """How strongly each phrase is spoken compared with the rest: loudness, then pace."""
    loud, pace = [], []
    for group in groups:
        first, last = int(group[0].start * fps), int(group[-1].end * fps) + 1
        loud.append(float(loudness[first:last].mean()) if last > first else 0.0)
        letters = sum(len(word.text) for word in group)
        pace.append(letters / max(group[-1].end - group[0].start, 0.2))
    usual_loud, usual_pace = np.median(loud) or 1.0, np.median(pace) or 1.0
    scores = 0.7 * np.array(loud) / usual_loud + 0.3 * np.array(pace) / usual_pace
    return [float(score) for score in np.clip(scores, 0.6, 1.5)]


def read_speech(
    words: list[Word], samples: np.ndarray, rate: int, fps: int, lead_s: float = 0.0
) -> Speech:
    """Build the speech in video time; `lead_s` is how long the video runs before the voice."""
    duration = len(samples) / rate + lead_s
    quiet = np.zeros(round(lead_s * rate), samples.dtype)
    padded = np.concatenate([quiet, samples])
    loudness = loudness_per_frame(padded, rate, fps, round(duration * fps))
    if not words:
        return Speech((), duration, loudness, fps)
    shifted = [replace(word, start=word.start + lead_s, end=word.end + lead_s) for word in words]
    groups = _split(shifted)
    texts = [" ".join(word.text for word in group) for group in groups]
    pauses = [0.0, *(b[0].start - a[-1].end for a, b in pairwise(groups))]
    parts = zip(
        groups, _energies(groups, loudness, fps), section_starts(texts, pauses), strict=True
    )
    phrases = tuple(Phrase(tuple(group), energy, opens) for group, energy, opens in parts)
    return Speech(phrases, duration, loudness, fps)
