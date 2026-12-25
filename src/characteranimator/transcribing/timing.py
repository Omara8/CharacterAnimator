"""Word timing: match the script's words to the words heard in the recording."""

import difflib
from dataclasses import dataclass
from itertools import pairwise

from characteranimator.script import ScriptWord
from characteranimator.transcribing.spoken_forms import spoken_forms

MOST_NAMED = 8  # missing words in the message
MAX_UNALIGNED_FRACTION = 0.05
# A corrected transcript differs exactly where the recogniser was wrong, so more may differ.
MAX_CORRECTED_FRACTION = 0.5
MIN_PAIR_SIMILARITY = 0.6
# A written word such as "$250" is said as several. This share of them must be heard.
MIN_FORM_HEARD = 0.5


class AlignmentError(Exception):
    """Too many script words could not be found in the recording."""


@dataclass(frozen=True)
class HeardWord:
    text: str
    start: float
    end: float
    certainty: float = 1.0  # how sure the recogniser is of the text, from 0 to 1


@dataclass(frozen=True)
class TimedWord:
    word: str
    start: float
    end: float
    tag: str
    aligned: bool
    certainty: float = 1.0
    camera: str = ""


def align_words(
    script: list[ScriptWord],
    heard: list[HeardWord],
    audio_duration: float,
    most_unaligned: float = MAX_UNALIGNED_FRACTION,
) -> list[TimedWord]:
    """Give every spoken script word a start and end time.

    The script is the truth for the text. Words that match a heard word take its times. Words the
    recogniser missed get times spread between their neighbours. Words with no letters or digits
    (a lone dash, for example) are left out. If more than the share `most_unaligned` had to be
    guessed, the run stops and names them.
    """
    spoken, forms = [], []
    for word, form in zip(script, spoken_forms([word.text for word in script]), strict=True):
        if form:
            spoken.append(word)
            forms.append(form)
    matched = _match(forms, _say_heard(heard))
    unaligned = [word.text for index, word in enumerate(spoken) if index not in matched]
    if spoken and len(unaligned) / len(spoken) > most_unaligned:
        named = ", ".join(unaligned[:MOST_NAMED])
        more = f" and {len(unaligned) - MOST_NAMED} more" if len(unaligned) > MOST_NAMED else ""
        raise AlignmentError(
            f"{len(unaligned)} of {len(spoken)} script words were not found in the recording "
            f"(more than {most_unaligned:.0%} allowed): {named}{more}"
        )
    times = _fill_gaps(["".join(form) for form in forms], matched, audio_duration)
    return [
        TimedWord(word.text, start, end, word.tag, index in matched, camera=word.camera)
        for index, (word, (start, end)) in enumerate(zip(spoken, times, strict=True))
    ]


def keep_heard_words(heard: list[HeardWord]) -> list[TimedWord]:
    """The heard words as they are, for a recording that has no script."""
    forms = spoken_forms([word.text for word in heard])
    return [
        TimedWord(word.text.strip(), word.start, word.end, "", True, word.certainty)
        for word, form in zip(heard, forms, strict=True)
        if form
    ]


def _say_heard(heard: list[HeardWord]) -> list[HeardWord]:
    """Heard words as they are said, sharing out the time of a word such as "250" by length."""
    said = []
    for word, form in zip(heard, spoken_forms([word.text for word in heard]), strict=True):
        times = _share_out(form, word.start, word.end)
        said += [HeardWord(text, *span) for text, span in zip(form, times, strict=True)]
    return said


def _match(forms: list[list[str]], heard: list[HeardWord]) -> dict[int, tuple[float, float]]:
    """Script word index -> the times of the heard words that match it."""
    owners = [index for index, form in enumerate(forms) for _ in form]
    script_keys = [key for form in forms for key in form]
    heard_keys = [word.text for word in heard]
    found: dict[int, list[tuple[float, float]]] = {}
    matcher = difflib.SequenceMatcher(None, script_keys, heard_keys, autojunk=False)
    for _, s_start, s_end, h_start, h_end in matcher.get_opcodes():
        times = _match_run(script_keys[s_start:s_end], heard[h_start:h_end])
        for owner, span in zip(owners[s_start:s_end], times, strict=True):
            if span:
                found.setdefault(owner, []).append(span)
    return {
        index: (spans[0][0], spans[-1][1])
        for index, spans in found.items()
        if len(spans) >= MIN_FORM_HEARD * len(forms[index])
    }


def _match_run(keys: list[str], heard: list[HeardWord]) -> list[tuple[float, float] | None]:
    """The time of each script word in a run of words, or None where it was not heard."""
    if len(keys) == len(heard):
        return [
            (word.start, word.end) if _similar(key, word.text) else None
            for key, word in zip(keys, heard, strict=True)
        ]
    if keys and "".join(keys) == "".join(word.text for word in heard):
        # Only the spacing differs, as in "second hand" and "secondhand".
        return [*_share_out(keys, heard[0].start, heard[-1].end)]
    return [None] * len(keys)


def _similar(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, a, b).ratio() >= MIN_PAIR_SIMILARITY


def _fill_gaps(
    keys: list[str], matched: dict[int, tuple[float, float]], audio_duration: float
) -> list[tuple[float, float]]:
    """Times for every word: matched ones as heard, the rest spread over the gap by length."""
    times: list[tuple[float, float]] = []
    anchors = [-1, *sorted(matched), len(keys)]
    for before, after in pairwise(anchors):
        left = matched[before][1] if before in matched else 0.0
        right = matched[after][0] if after in matched else audio_duration
        times += _share_out(keys[before + 1 : after], left, max(left, right))
        if after in matched:
            times.append(matched[after])
    return times


def _share_out(keys: list[str], start: float, end: float) -> list[tuple[float, float]]:
    """Split a stretch of time between words, in proportion to their length."""
    total = sum(len(key) for key in keys)
    times = []
    for key in keys:
        finish = start + (end - start) * len(key) / total
        times.append((start, finish))
        start, total = finish, total - len(key)
    return times
