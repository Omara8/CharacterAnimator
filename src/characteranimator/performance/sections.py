"""Where a new section of the talk begins: a pause that is long for this speaker, or new subject."""

import re

import numpy as np

LONG_PAUSE_S = 0.75  # never a section break below this, however fast they talk
LONGER_THAN_USUAL = 1.6
NEW_SUBJECT = re.compile(
    r"(?:(?:so|and|but|now|okay|alright|well|anyway) )?"
    r"(?:how (?:is|are|do|does|did)|why (?:is|are|do|does|did)|"
    r"let's (?:talk|start|move|look at|get)|moving on|next up|on to|speaking of|"
    r"first(?:ly| of all)|second(?:ly)?|third(?:ly)?|"
    r"finally|in conclusion|to sum up|step \w+|number \w+|the (?:first|second|third|next|last))"
)


def section_starts(texts: list[str], pauses: list[float]) -> list[bool]:
    """One answer per phrase. `pauses[i]` is the silence before phrase `i`; the first is 0."""
    usual = float(np.median(pauses[1:])) if len(pauses) > 1 else 0.0
    long = max(LONG_PAUSE_S, usual * LONGER_THAN_USUAL)
    return [
        index == 0 or pause > long or (pause >= usual and bool(NEW_SUBJECT.match(text.lower())))
        for index, (text, pause) in enumerate(zip(texts, pauses, strict=True))
    ]
