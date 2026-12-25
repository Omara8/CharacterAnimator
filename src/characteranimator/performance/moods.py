"""Which mood each phrase is in: the script's tag when there is one, otherwise a careful guess."""

import re
from collections.abc import Collection, Sequence

from characteranimator.performance.directions import DIRECTIONS
from characteranimator.performance.moves import move_named
from characteranimator.performance.speech import Phrase

CALM = "calm"
MOODS = (
    *(CALM, "happy", "smug", "surprised", "angry", "sad"),  # the ones guessed from words
    *("excited", "laugh", "playful", "hopeful", "tender", "proud", "serious", "cunning"),
    *("skeptical", "suspicious", "confused", "shocked", "worried", "embarrassed", "cringe"),
    *("disappointed", "tired", "bored", "disgusted"),
)
# Tag -> the mood that shows it.
TAG_MOODS = {
    "neutral": CALM,
    **{mood: mood for mood in MOODS},
}
# The first line that matches decides, so the clearest feelings come first.
_CLUES = (
    ("sad", r"felt (?:terrible|awful|bad|horrible)|exhausted|alone|heartbroken"),
    ("angry", r"wrong|worst|terribl\w+|horribl\w+|awful|hate[ds]?|ruin\w*|mismanage\w*|ridiculous"),
    ("angry", r"disasters?|unacceptable|furious|angry|sick of|scams?|lied"),
    ("sad", r"sad(?:ly)?|unfortunately|disappoint\w*|sorry|miss(?:ed)? out|died|dead|lost|cried"),
    ("sad", r"heartbreaking|lonely|regret\w*|gave up|worse"),
    ("happy", r"love[ds]?|great|amazing|brilliant|fantastic|perfect(?:ly)?|excited|finally"),
    ("happy", r"beautiful|awesome|delicious|favou?rite|welcome|thank(?:s| you)|happy|congrat\w+"),
    ("smug", r"honestly|of course|obviously|generous|favou?rable|told you|guess what|easy|secret"),
    (
        "surprised",
        r"what an?|suddenly|wow|unbelievable|believe it|imagine|every single|turns out|shock\w*",
    ),
)
CLUES = tuple((mood, re.compile(rf"\b(?:{pattern})\b")) for mood, pattern in _CLUES)
_TURNED_AROUND = re.compile(r"\b(?:not|never|no|\w+n't)(?: \w+)? $")


def _guess(phrase: Phrase) -> str:
    text = " ".join(word.text.lower().replace("’", "'") for word in phrase.words)
    for mood, clue in CLUES:
        if any(not _TURNED_AROUND.search(text[: found.start()]) for found in clue.finditer(text)):
            return mood
    return "surprised" if phrase.is_question else CALM


def moods_of(phrases: Sequence[Phrase], own_moves: Collection[str] = ()) -> list[str]:
    """One mood per phrase. A tag that names a move, an animation of the character's own file or a
    direction leaves the tagged mood before it in force."""
    moods, tagged = [], None
    for phrase in phrases:
        tag = phrase.words[0].tag.lower()
        keeps_mood = tag in own_moves or tag in DIRECTIONS or move_named(tag)
        if tag in TAG_MOODS or not keeps_mood:
            tagged = TAG_MOODS.get(tag)
        moods.append(tagged or _guess(phrase))
    return moods
