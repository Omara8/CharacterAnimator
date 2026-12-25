"""Splits a tagged script into the lines a voice model speaks one at a time."""

import re
from dataclasses import dataclass

from characteranimator.script import TAG

PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
# End punctuation, closing quotes and a space, unless a small letter follows, as in
# "well... maybe". Chinese and Japanese put no space after a full stop.
SENTENCE_END = re.compile(r"[.!?…؟।][\"'”’)\]]*\s+(?![a-z])|[。！？]")
ABBREVIATION = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|Jr|Sr|vs|[A-Z])\.$")
# Voice models are unsteady on very short texts, so short sentences are spoken with a neighbour.
SHORT_LETTERS = 20
LONGEST_JOINED_LETTERS = 200


@dataclass(frozen=True)
class Line:
    text: str
    ends_paragraph: bool


def split_script(script: str) -> list[Line]:
    """The spoken lines in order, without tags. Empty when the script has no words."""
    lines: list[Line] = []
    for paragraph in PARAGRAPH_BREAK.split(TAG.sub(" ", script)):
        sentences = _join_short(_sentences(" ".join(paragraph.split())))
        last = len(sentences) - 1
        lines.extend(Line(text, index == last) for index, text in enumerate(sentences))
    return lines


def _sentences(paragraph: str) -> list[str]:
    sentences = []
    start = 0
    for match in SENTENCE_END.finditer(paragraph):
        candidate = paragraph[start : match.end()].strip()
        if not ABBREVIATION.search(candidate):
            sentences.append(candidate)
            start = match.end()
    sentences.append(paragraph[start:].strip())
    return [sentence for sentence in sentences if any(map(str.isalnum, sentence))]


def _join_short(sentences: list[str]) -> list[str]:
    joined: list[str] = []
    for sentence in sentences:
        if joined and _belong_together(joined[-1], sentence):
            joined[-1] += f" {sentence}"
        else:
            joined.append(sentence)
    return joined


def _belong_together(before: str, after: str) -> bool:
    return (
        min(len(before), len(after)) < SHORT_LETTERS
        and len(before) + len(after) <= LONGEST_JOINED_LETTERS
    )
