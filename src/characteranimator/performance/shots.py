"""How the camera of a video moves: not at all, gently, or with cuts to other angles."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import pairwise
from types import MappingProxyType
from typing import Literal, Protocol

import numpy as np

from characteranimator.performance.directions import CLOSE, WIDE
from characteranimator.performance.meaning import find_moments
from characteranimator.performance.plan import Shot, Walk
from characteranimator.performance.speech import Phrase, Speech
from characteranimator.performance.standpoint import (
    FROM_CHEST,
    FROM_KNEES,
    NEAR,
    WHOLE_BODY,
    Standpoint,
)

SHORTEST_SHOT_S = 4.0
CUT_EARLY_S = 0.12  # the picture changes just before the words
MATTERS = 0.9  # a moment of this weight brings the camera near
OTHER_ANGLE = 0.58  # radians between two cameras
WIDEST_ANGLE = 1.25
SWAY = {"still": 0.0, "gentle": 1.0, "dynamic": 0.4}

Moves = Literal["still", "gentle", "dynamic"]


class ShotPlanner(Protocol):
    def shots(self, speech: Speech, walks: list[Walk]) -> list[Shot]: ...


@dataclass(frozen=True)
class OnAir:
    """From `time` on, the picture of the camera at this standpoint is shown."""

    time: float
    standpoint: Standpoint
    phrase: Phrase | None = None  # the one it begins with
    asked: str = ""  # CLOSE or WIDE when the script asks for it
    is_named: bool = False  # the script names this camera here


class CameraCrew:
    """Knows for a whole video which camera is on air. The same seed gives the same cuts."""

    def __init__(
        self,
        standpoint: Standpoint,
        moves: Moves,
        seed: int,
        *,
        beside_screen: bool,
        named: Mapping[str, Standpoint] = MappingProxyType({}),
    ):
        """`named` are the cameras a script can ask for. `beside_screen` keeps every other camera
        on the same side of someone who looks ahead."""
        self.standpoint, self.moves, self._seed = standpoint, moves, seed
        self._named = named
        self._others = [
            replace(standpoint, angle=angle) for angle in _angles(standpoint.angle, beside_screen)
        ]

    def on_air(self, speech: Speech) -> list[OnAir]:
        """Opens on the chosen place, then goes to another one as phrases begin. A camera that the
        script names stays on air until it names the next one."""
        random = np.random.default_rng(self._seed + 8)
        named = self._named_at(speech.phrases[0]) if speech.phrases else None
        changes = [OnAir(0.0, named or self.standpoint)]
        for phrase in speech.phrases:
            time = max(round(phrase.start - CUT_EARLY_S, 3), 0.0)
            asked, last, before = _asked_for(phrase), changes[-1], named
            named = self._named_at(phrase) or before
            if named and named != before:
                changes.append(OnAir(time, named, phrase, asked, is_named=True))
            elif asked != last.asked:
                changes.append(OnAir(time, last.standpoint, phrase, asked))
            elif not asked and self._may_cut(last.time, time, speech.duration):
                others = [named] if named else [o for o in self._others if o != last.standpoint]
                changes.append(OnAir(time, others[random.integers(len(others))], phrase))
        return _without_unseen(changes)

    def _named_at(self, phrase: Phrase) -> Standpoint | None:
        return self._named.get(phrase.words[0].camera)

    def _may_cut(self, last: float, time: float, end: float) -> bool:
        is_long_enough = min(time - last, end - time) >= SHORTEST_SHOT_S
        return self.moves == "dynamic" and is_long_enough


def _without_unseen(changes: list[OnAir]) -> list[OnAir]:
    """Drops each one that the next replaces at the same moment."""
    return [one for one, after in pairwise(changes) if after.time > one.time] + changes[-1:]


def _asked_for(phrase: Phrase) -> str:
    tag = phrase.words[0].tag.lower()
    return tag if tag in (CLOSE, WIDE) else ""


def _angles(angle: float, beside_screen: bool) -> list[float]:
    if beside_screen:
        side = -1 if angle < 0 else 1
        further = abs(angle) + OTHER_ANGLE
        other = further if further <= WIDEST_ANGLE else abs(angle) - OTHER_ANGLE
        return [angle, side * other]
    around = (angle, angle - OTHER_ANGLE, angle + OTHER_ANGLE)
    return [one for one in around if abs(one) <= WIDEST_ANGLE]


class CrewShots:
    """What each camera shows while it is on air."""

    def __init__(self, crew: CameraCrew, seed: int, *, follows: bool):
        """`follows` lets the camera go along with someone who walks about."""
        self._crew, self._seed, self._follows = crew, seed, follows

    def shots(self, speech: Speech, walks: list[Walk]) -> list[Shot]:
        standpoint, moves = self._crew.standpoint, self._crew.moves
        random = np.random.default_rng(self._seed + 3)
        shots, part = [], standpoint.usual_part
        for on_air in self._crew.on_air(speech):
            if on_air.phrase:
                part = self._part(on_air, walks, part, random)
            shots.append(
                on_air.standpoint.shot(
                    on_air.time,
                    part=part,
                    moves_in=moves == "dynamic",
                    follows=self._follows and moves != "still",
                    sway=SWAY[moves],
                )
            )
        return shots

    def _part(
        self,
        on_air: OnAir,
        walks: list[Walk],
        last: tuple[float, float],
        random: np.random.Generator,
    ) -> tuple[float, float]:
        """All of someone who walks, near when it matters, and otherwise a change."""
        is_whole, phrase = self._crew.standpoint.is_whole_body, on_air.phrase
        wide, near = (WHOLE_BODY, FROM_CHEST) if is_whole else (FROM_CHEST, NEAR)
        if on_air.asked:
            return near if on_air.asked == CLOSE else wide
        if on_air.is_named or self._crew.moves != "dynamic":
            return wide
        if any(phrase.start - 0.2 <= walk.time <= phrase.end - 1.0 for walk in walks[1:]):
            return wide
        if last != near and any(moment.weight >= MATTERS for moment in find_moments(phrase)):
            return near
        parts = (WHOLE_BODY, FROM_KNEES) if is_whole else (FROM_CHEST, FROM_CHEST, NEAR)
        choices = [part for part in parts if part != last] or [wide]
        return choices[random.integers(len(choices))]
