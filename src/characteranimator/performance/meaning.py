"""Reads what a phrase is about, so the body can act it out. Rules only: offline, no AI model.

The rules are English. In another language none of them match and the acting follows the voice.
"""

import re
from dataclasses import dataclass

from characteranimator.performance.speech import Phrase, Word
from characteranimator.performance.vocabulary import (
    NEGATIONS,
    RULES,
    SAYINGS,
    UNTOUCHED_BY_NEGATION,
    Meaning,
)

QUESTION_WEIGHT = 0.9
NEGATION_REACHES = 2  # words after a "not" that it turns around
SHORTEST_COMPARISON_S = 0.4  # "70-80%" is one word: its second half comes this much later
CLAUSE_END = (",", ";", ":")

_COMPILED = tuple((rule, re.compile(rf"\b(?:{rule.pattern})\b")) for rule in RULES)
_SAYINGS = re.compile(rf"\b(?:{'|'.join(SAYINGS)})\b")
_NEGATION = re.compile(rf"(?:{NEGATIONS})")


@dataclass(frozen=True)
class Moment:
    """Something worth acting out, at the word where the body should arrive."""

    meaning: Meaning
    time: float
    weight: float
    word: str
    second: float | None = None  # when the other half of a comparison is said
    subject: str = ""  # what was said, so the same thing is not acted out the same way twice

    @property
    def end(self) -> float:
        return self.time if self.second is None else self.second


@dataclass(frozen=True)
class _Found:
    moment: Moment
    first: int  # the characters it covers
    last: int

    def overlaps(self, other: "_Found") -> bool:
        return self.first < other.last and other.first < self.last


def plain(word: str) -> str:
    """A word as the rules read it: lower case, `$250` as `250 dollars`, `50%` as `50 percent`."""
    text = word.lower().replace("’", "'").replace("%", " percent")
    text = re.sub(r"\$([\d.,]*\d)", r"\1 dollars", text)
    text = re.sub(r"[^\w\s'.-]|(?<!\d)\.|\.(?!\d)", "", text)
    return re.sub(r"^['-]+(?!\d)", "", text).rstrip(" -'")


class _Text:
    """A phrase as one searchable string that remembers which word every character is from."""

    def __init__(self, words: tuple[Word, ...]):
        self.words = words
        self.plain = [plain(word.text) for word in words]
        joined = "".join(f"{text} " for text in self.plain)
        self._owner = [i for i, text in enumerate(self.plain) for _ in range(len(text) + 1)]
        self.searchable = _SAYINGS.sub(lambda saying: "_" * len(saying.group()), joined)

    def index_at(self, character: int) -> int:
        return self._owner[character]

    def is_negated(self, index: int) -> bool:
        for before in range(index - 1, max(index - 1 - NEGATION_REACHES, -1), -1):
            if self.words[before].text.endswith(CLAUSE_END):
                return False
            if _NEGATION.fullmatch(self.plain[before]):
                return True
        return False


def _all_matches(text: _Text) -> list[_Found]:
    found = []
    for rule, pattern in _COMPILED:
        for match in pattern.finditer(text.searchable):
            groups = match.groupdict()
            index = text.index_at(match.start("hit") if "hit" in groups else match.start())
            if rule.meaning not in UNTOUCHED_BY_NEGATION and text.is_negated(index):
                continue
            word, second = text.words[index], None
            if "second" in groups:
                said = text.words[text.index_at(match.start("second"))].start
                second = max(said, word.start + SHORTEST_COMPARISON_S)
            moment = Moment(rule.meaning, word.start, rule.weight, word.text, second, match.group())
            found.append(_Found(moment, match.start(), match.end()))
    return found


def _strongest(found: list[_Found]) -> list[Moment]:
    """Where several rules claim the same words, the weightiest and then the longest wins."""
    kept: list[_Found] = []
    for one in sorted(found, key=lambda f: (-f.moment.weight, f.first - f.last)):
        if not any(one.overlaps(other) for other in kept):
            kept.append(one)
    return [one.moment for one in kept]


def find_moments(phrase: Phrase) -> list[Moment]:
    moments = _strongest(_all_matches(_Text(phrase.words)))
    if phrase.is_question:
        at = phrase.words[len(phrase.words) // 3]
        moments.append(
            Moment(Meaning.QUESTION, at.start, QUESTION_WEIGHT, at.text, subject=plain(at.text))
        )
    return sorted(moments, key=lambda moment: moment.time)
