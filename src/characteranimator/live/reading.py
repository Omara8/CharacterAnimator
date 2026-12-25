"""Finds what is new in a stretch of speech that is read again and again while it grows."""

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace

from characteranimator.performance.meaning import Moment, find_moments
from characteranimator.performance.speech import Phrase, Word

BETWEEN_SENTENCES = re.compile(r"(?<=[.!?…])\s+")
SENTENCE_END = (".", "!", "?", "…")
SAME_AGAIN_S = 2.0  # around a cut the same word can be read in both stretches


class Reader:
    def __init__(self):
        self._known: Counter[tuple[str, str]] = Counter()
        self._last_noticed: dict[tuple[str, str], float] = {}

    def read(self, text: str, now: float, *, is_whole: bool) -> tuple[Moment, ...]:
        """`is_whole` when the text will not come again. Until then its last word can change."""
        moments = _moments(text.lower().strip(), is_whole=is_whole)
        new, seen = [], Counter()
        for moment in moments:
            key = (moment.meaning.value, moment.subject)
            seen[key] += 1
            if seen[key] <= self._known[key]:
                continue
            was_known = self._known[key] > 0
            self._known[key] = seen[key]
            if was_known or now - self._last_noticed.get(key, -SAME_AGAIN_S) >= SAME_AGAIN_S:
                new.append(moment)
            self._last_noticed[key] = now
        if is_whole:
            self._known.clear()
        return tuple(new)


def _moments(text: str, *, is_whole: bool) -> Iterator[Moment]:
    """There are no times for the words, so a comparison is acted out as one thing."""
    sentences = [sentence.split() for sentence in BETWEEN_SENTENCES.split(text.strip())]
    if not is_whole and sentences[-1]:
        sentences[-1] = _settled(sentences[-1])
    for words in sentences:
        if words:
            spoken = tuple(Word(word, float(at), at + 1.0) for at, word in enumerate(words))
            for moment in find_moments(Phrase(spoken, energy=1.0, opens_section=False)):
                yield replace(moment, second=None)


def _settled(words: list[str]) -> list[str]:
    """What stays the same when the sentence goes on. It may still turn out to be no question."""
    if not words[-1].endswith(SENTENCE_END):
        return words[:-1]
    return [*words[:-1], words[-1].rstrip("?")]
