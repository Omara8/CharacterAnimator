"""The text of what was heard, laid out so it is easy to correct and use as a script."""

import re

from characteranimator.transcribing.timing import TimedWord

SENTENCE_END = re.compile(r"[.!?…。！？]+[\"'”’)\]]*$")


def transcript_text(words: list[TimedWord]) -> str:
    """One sentence per line."""
    lines: list[list[str]] = [[]]
    for word in words:
        lines[-1].append(word.word)
        if SENTENCE_END.search(word.word):
            lines.append([])
    return "".join(" ".join(line) + "\n" for line in lines if line)
