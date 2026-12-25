"""The words heard in a recording, read back so that the user can correct them."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

TRANSCRIPT_FILE = "transcript.txt"
WORDS_FILE = "words.json"
AROUND_WORD = re.compile(r"^\W+|\W+$")  # punctuation is not part of the doubt
UNSURE_BELOW = 0.5  # how certain the listener is of a word goes from 0 to 1


@dataclass(frozen=True)
class UnsureWord:
    text: str
    position: int  # where it starts in the whole text


@dataclass(frozen=True)
class HeardText:
    text: str
    unsure: list[UnsureWord]


def read_heard_text(video_dir: Path, recording: Path) -> HeardText | None:
    """None while this recording has not been listened to, or was replaced since."""
    transcript = video_dir / TRANSCRIPT_FILE
    if not transcript.is_file() or transcript.stat().st_mtime < recording.stat().st_mtime:
        return None
    text = transcript.read_text(encoding="utf-8-sig")
    return HeardText(text, _unsure_words(text, video_dir / WORDS_FILE))


def _unsure_words(text: str, words_file: Path) -> list[UnsureWord]:
    """Files from before certainty was kept, or damaged ones, simply point nothing out."""
    try:
        rows = json.loads(words_file.read_text(encoding="utf-8"))
        words = [(row["word"], row.get("certainty", 1.0)) for row in rows]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    unsure, end = [], 0
    for word, certainty in words:
        position = text.find(word, end)
        if position < 0:
            return []  # the words are from another run than the text
        end = position + len(word)
        if certainty < UNSURE_BELOW:
            bare = AROUND_WORD.sub("", word)
            unsure.append(UnsureWord(bare, position + word.index(bare)))
    return unsure
