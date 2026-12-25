"""Corrects the recogniser's word times by listening for where the sound really is.

Whisper places every word slightly early. Around a pause it is less exact: the first word after it
may be placed at the beginning of the pause or too late, and the last word before it ends too soon.
"""

import re
from bisect import bisect_left
from dataclasses import replace

from characteranimator.transcribing.silence import SoundLevel, Span
from characteranimator.transcribing.timing import HeardWord

PUNCTUATION_END = re.compile(r"[^\w\s]$")

EARLY_S = 0.1
SHORTEST_PAUSE_S = 0.15  # shorter quiet moments are part of a word, like the "t" in "pretty"
SHORTEST_WORD_S = 0.04
# A word placed this little before a pause is really the word after it: there is no room for it.
LEFTOVER_S = 0.18
LEFTOVER_AFTER_PUNCTUATION_S = 0.35
# The first word after a pause may also be placed too late, by up to this much.
LATE_S = 0.5


def correct_times(words: list[HeardWord], level: SoundLevel) -> list[HeardWord]:
    """The same words, starting and ending with their sound."""
    pauses = level.pauses(SHORTEST_PAUSE_S)
    starts = _pull_back_to_pauses(_starts(words, pauses, level.duration), pauses)
    next_starts = [*starts, level.duration][1:]
    return [
        replace(word, start=start, end=_end(word, start, next_start, pauses))
        for word, start, next_start in zip(words, starts, next_starts, strict=True)
    ]


def _starts(words: list[HeardWord], pauses: list[Span], duration: float) -> list[float]:
    """The end of the pause a word was placed in, or else a little later than it was placed."""
    limits = [*(word.start + EARLY_S for word in words), duration][1:]
    previous_texts = ["", *(word.text for word in words)]
    starts = []
    for word, limit, previous in zip(words, limits, previous_texts, strict=False):
        opens_phrase = PUNCTUATION_END.search(previous) and not PUNCTUATION_END.search(word.text)
        leftover = LEFTOVER_AFTER_PUNCTUATION_S if opens_phrase else LEFTOVER_S
        pause_ends = [
            pause.end
            for pause in pauses
            if pause.start - leftover < word.start < pause.end <= limit
        ]
        starts.append(pause_ends[0] if pause_ends else min(word.start + EARLY_S, limit))
    return starts


def _pull_back_to_pauses(starts: list[float], pauses: list[Span]) -> list[float]:
    """Start the first word after each pause where the sound returns."""
    pulled = list(starts)
    for pause in pauses:
        first = bisect_left(starts, pause.start)
        if first < len(starts) and pause.end < starts[first] <= pause.end + LATE_S:
            pulled[first] = pause.end
    return pulled


def _end(word: HeardWord, start: float, next_start: float, pauses: list[Span]) -> float:
    """Up to the pause before the next word if there is one, and never into the next word."""
    for pause in pauses:
        if start < pause.start and pause.end <= next_start:
            return pause.start
    return min(max(word.end + EARLY_S, start + SHORTEST_WORD_S), next_start)
