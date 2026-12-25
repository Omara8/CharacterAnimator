"""Turns speech into a full plan by asking each specialist for its part."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from characteranimator.performance.choosing import GesturePlanner, Room
from characteranimator.performance.moods import moods_of
from characteranimator.performance.plan import Look, Mood, Plan, PlannedClip, Stance, Walk
from characteranimator.performance.shots import ShotPlanner
from characteranimator.performance.speech import Speech

MOOD_LEAD_S = 0.25  # the face changes just before the words
LONGEST_WALK_S = 2.0  # nobody sets off this shortly before the legs are needed


@dataclass(frozen=True)
class OwnMove:
    """What planning needs to know of an animation in the character's own file."""

    name: str
    seconds: float
    uses_legs: bool


class BodyPlanner(Protocol):
    """Where the character stands, and how it carries itself."""

    def walks(self, speech: Speech) -> list[Walk]: ...

    def stances(self, speech: Speech) -> list[Stance]: ...


class PerformancePlanner:
    def __init__(
        self,
        gestures: GesturePlanner,
        blocking: BodyPlanner,
        shots: ShotPlanner,
        looks: Callable[[Speech], list[Look]] = lambda _speech: [],
    ):
        self._gestures = gestures
        self._blocking = blocking
        self._shots = shots
        self._looks = looks

    def plan(
        self,
        speech: Speech,
        *,
        lead_s: float,
        tail_s: float,
        seed: int,
        own: Sequence[OwnMove] = (),
    ) -> Plan:
        """`own` are the animations of the character's own file that a script may ask for."""
        clips = _asked_for(speech, own)
        moves, relaxes = self._gestures.plan(speech, [taken for _, taken in clips])
        on_the_spot = [taken for move, taken in clips if move.uses_legs]
        walks = _outside(on_the_spot, self._blocking.walks(speech))
        names = {move.name for move in own}
        moods = zip(speech.phrases, moods_of(speech.phrases, names), strict=True)
        return Plan(
            fps=speech.fps,
            duration=speech.duration + tail_s,
            lead_s=lead_s,
            seed=seed,
            moves=moves,
            relaxes=relaxes,
            stances=self._blocking.stances(speech),
            walks=walks,
            moods=[Mood(round(p.start - MOOD_LEAD_S, 3), name) for p, name in moods],
            shots=self._shots.shots(speech, walks),
            looks=self._looks(speech),
            clips=[PlannedClip(move.name, round(taken.start, 3)) for move, taken in clips],
        )


def _asked_for(speech: Speech, own: Sequence[OwnMove]) -> list[tuple[OwnMove, Room]]:
    """Once for each tag, from where it begins; the next one cuts the last one short."""
    named, asked, previous = {move.name: move for move in own}, [], ""
    for phrase in speech.phrases:
        tag = phrase.words[0].tag.lower()
        if tag in named and tag != previous:
            if asked:
                before, room = asked[-1]
                asked[-1] = before, Room(room.start, min(room.end, phrase.start))
            move = named[tag]
            asked.append((move, Room(phrase.start, phrase.start + move.seconds)))
        previous = tag
    return asked


def _outside(taken: list[Room], walks: list[Walk]) -> list[Walk]:
    """The first one only says where the character begins."""
    first, others = walks[:1], walks[1:]
    return first + [
        walk
        for walk in others
        if not any(room.start - LONGEST_WALK_S < walk.time < room.end for room in taken)
    ]
