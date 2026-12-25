"""Picks the moments worth acting out: the strongest first, with room to breathe between them."""

from dataclasses import dataclass

from characteranimator.performance.meaning import Moment, find_moments, plain
from characteranimator.performance.moves import Move, move_named
from characteranimator.performance.speech import Phrase, Speech
from characteranimator.performance.vocabulary import Meaning

SPACING_S = 1.4  # between two acted moments
LONGEST_REST_S = 3.4  # talking this long without a move looks frozen
STRESSED_LETTERS = 4
QUIET = 0.8  # phrases below this energy get no filler moves
BEAT_WEIGHT = 0.3
TAGGED_SECOND_S = 0.7  # when the second half of a tagged comparison comes
LOUDNESS_COUNTS = 0.3  # how much a loudly spoken word gains over a quiet one


@dataclass(frozen=True)
class Cue:
    phrase: Phrase
    moment: Moment
    move: Move | None = None  # set when the script asks for this very move

    def is_clear_of(self, others: list["Cue"], spacing: float) -> bool:
        mine = self.moment
        return all(
            mine.time - other.moment.end >= spacing or other.moment.time - mine.end >= spacing
            for other in others
        )


def _tagged(speech: Speech) -> list[Cue]:
    """`[shrug] who knows` asks for a shrug, once, where the tag begins."""
    cues, previous = [], ""
    for phrase in speech.phrases:
        first = phrase.words[0]
        move = move_named(first.tag)
        if move and first.tag != previous:
            second = first.start + TAGGED_SECOND_S if move.needs_second else None
            moment = Moment(Meaning.TAG, first.start, 1.0, first.text, second, move.name)
            cues.append(Cue(phrase, moment, move))
        previous = first.tag
    return cues


def _by_strength(speech: Speech) -> list[Cue]:
    """What the words mean, weightiest first; a stressed word counts for more."""
    scored = []
    for phrase in speech.phrases:
        for moment in find_moments(phrase):
            stress = 1 + LOUDNESS_COUNTS * speech.loudness_during(phrase.word_at(moment.time))
            scored.append((moment.weight * stress, Cue(phrase, moment)))
    return [cue for _, cue in sorted(scored, key=lambda s: (-s[0], s[1].moment.time))]


def _beats(speech: Speech) -> list[Cue]:
    """Stressed words that small beats could land on, loudest first within each phrase."""
    return [
        Cue(phrase, Moment(Meaning.BEAT, w.start, BEAT_WEIGHT, w.text, subject=plain(w.text)))
        for phrase in speech.phrases
        if phrase.energy >= QUIET
        for w in sorted(phrase.words, key=speech.loudness_during, reverse=True)
        if len(plain(w.text)) >= STRESSED_LETTERS
    ]


def pick_cues(speech: Speech) -> list[Cue]:
    """In order of time: what the script asks for, then what the words mean, then beats."""
    picked: list[Cue] = []
    for candidates, spacing in (
        (_tagged(speech), 0.0),
        (_by_strength(speech), SPACING_S),
        (_beats(speech), LONGEST_REST_S / 2),
    ):
        for cue in candidates:
            if cue.is_clear_of(picked, spacing):
                picked.append(cue)
    return sorted(picked, key=lambda cue: cue.moment.time)
