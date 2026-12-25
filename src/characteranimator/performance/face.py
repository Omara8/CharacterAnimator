"""Works the face: mouth shapes from the sound, a mood per phrase, brows, blinks and glances."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

import numpy as np

from characteranimator.figure.maths import blur, follow
from characteranimator.performance.emphasis import pulse
from characteranimator.performance.face_shapes import DETAILED, READY_MADE
from characteranimator.performance.mood_faces import MOOD_FACES, READY_MADE_FACES
from characteranimator.performance.moods import MOODS
from characteranimator.performance.plan import Plan
from characteranimator.performance.speech import Speech

SILENT = "X"
# How far each mouth shape is opened at full voice.
MOUTH_SIZE = {
    "A": 1.0,
    "B": 0.62,
    "C": 0.85,
    "D": 0.9,
    "E": 0.95,
    "F": 0.9,
    "G": 0.85,
    "H": 0.85,
}
CLOSED_SHAPES = "AG"  # lips or teeth touch: these must be seen even when they are brief
VOICED_SHAPES = "BCDEH"
MOUTH_LEAD_S = 0.045
CLOSED_BLUR_S, OPEN_BLUR_S = 0.020, 0.030
CLOSED_BOOST = 1.35
MOOD_FADE_S = 0.28
BLINK_CLOSE_S, BLINK_OPEN_S = 0.075, 0.17
BLINK_GAP_S = (2.0, 4.6)
GLANCE_CHANCE = 0.4
EYE_JUMP_S = 0.022
LIDS = ("eyeSquint", "eyeWide", "eyeBlink")  # a blink closes the lids from wherever they are


@dataclass(frozen=True)
class FaceCurves:
    shapes: dict[str, np.ndarray]
    gaze: np.ndarray  # yaw and pitch away from the camera, radians
    opened: np.ndarray  # how open the mouth is, 0 to 1


def both_sides(name: str) -> tuple[str, ...]:
    """A name that ends in * stands for its left and its right shape."""
    return (f"{name[:-1]}Left", f"{name[:-1]}Right") if name.endswith("*") else (name,)


def moves_the_lids(name: str) -> bool:
    return any(lid in name for lid in LIDS)


def openness[Values: (float, np.ndarray)](mouth: Mapping[str, Values]) -> Values:
    """How open the mouth is, from how much of each mouth letter it shows."""
    return mouth["D"] + 0.5 * (mouth["C"] + mouth["E"] + mouth["H"]) + 0.15 * mouth["B"]


def mood_shapes[Values: (float, np.ndarray)](
    mood: str, strength: Values, opened: Values, brow: Values
) -> Iterator[tuple[str, Values]]:
    """What a mood adds to each shape. An open mouth leaves less room for a smile."""
    ready_made = READY_MADE_FACES.get(mood, {})
    kind = DETAILED if ready_made else ""
    for shape, amount in MOOD_FACES[mood].items():
        room = 1 - 0.4 * opened if shape.startswith("mouth") else 1
        yield kind + shape, strength * amount * room
    for shape, amount in ready_made.items():
        yield READY_MADE + shape, strength * amount
    if "browDown*" in MOOD_FACES[mood]:
        yield "browDown*", brow * strength * 0.25
    else:
        yield "browInnerUp", brow * strength * 0.30
        yield "browOuterUp*", brow * strength * 0.28


class FaceActor:
    def __init__(self, speech: Speech, plan: Plan, cues: list[dict], brow: np.ndarray):
        self._plan, self._cues, self._brow, self._speech = plan, cues, brow, speech
        self._fps, self._frames = plan.fps, plan.frames
        self._time = np.arange(plan.frames) / plan.fps
        self._random = np.random.default_rng(plan.seed + 4)
        self._shapes: dict[str, np.ndarray] = {}

    def act(self) -> FaceCurves:
        opened = self._mouth()
        self._moods(opened)
        gaze, blink_times = self._gaze()
        blink = self._blinks(blink_times)
        for name in filter(moves_the_lids, self._shapes):
            self._shapes[name] = self._shapes[name] * (1 - blink)
        self._add("eyeBlink*", blink)
        return FaceCurves(self._shapes, gaze, np.clip(opened, 0, 1))

    def _add(self, name: str, values: np.ndarray) -> None:
        for one in both_sides(name):
            self._shapes[one] = self._shapes.get(one, 0) + values

    def _mouth(self) -> np.ndarray:
        """Blend the detected shapes into each other. Returns how open the mouth is."""
        starts = np.array([cue["start"] for cue in self._cues]) + self._plan.lead_s
        current = np.searchsorted(starts, self._time + MOUTH_LEAD_S, "right") - 1
        letters = np.array([SILENT, *(cue["value"] for cue in self._cues)])[current + 1]
        weights = {
            letter: blur(
                (letters == letter).astype(float),
                CLOSED_BLUR_S if letter in CLOSED_SHAPES else OPEN_BLUR_S,
                self._fps,
            )
            * (CLOSED_BOOST if letter in CLOSED_SHAPES else 1.0)
            for letter in (SILENT, *MOUTH_SIZE)
        }
        total = np.maximum(sum(weights.values()), 1e-6)
        loudness = np.zeros(self._frames)
        heard = min(len(self._speech.loudness), self._frames)
        loudness[:heard] = self._speech.loudness[:heard]
        voice = 0.72 + 0.33 * blur(loudness, 0.04, self._fps)
        mouth = {
            letter: weights[letter] / total * size * (voice if letter in VOICED_SHAPES else 1)
            for letter, size in MOUTH_SIZE.items()
        }
        for letter, values in mouth.items():
            self._add(f"mouth_{letter}", values)
        return openness(mouth)

    def _moods(self, opened: np.ndarray) -> None:
        times = [mood.time for mood in self._plan.moods]
        for name in MOODS:
            on = np.zeros(self._frames)
            for mood, until in zip(self._plan.moods, [*times[1:], np.inf], strict=True):
                if mood.name == name:
                    on[(self._time >= mood.time) & (self._time < until)] = 1
            strength = follow(on, MOOD_FADE_S, self._fps)
            for shape, values in mood_shapes(name, strength, opened, self._brow):
                self._add(shape, values)

    def _gaze(self) -> tuple[np.ndarray, list[float]]:
        """Hold the viewer, glance away at some phrase starts, with tiny jumps in between."""
        draw = self._random.uniform
        gaze, blinks = np.zeros((self._frames, 2)), []
        for phrase in self._speech.phrases[1:]:
            if self._random.random() < GLANCE_CHANCE:
                start = phrase.start - draw(0.35, 0.6)
                during = (self._time >= start) & (self._time < start + draw(0.5, 0.95))
                gaze[during] = self._random.choice([-1, 1]) * draw(0.16, 0.3), draw(-0.05, 0.12)
                blinks.append(start - 0.02)
        start = 0.0
        while start < self._time[-1]:
            end = start + draw(0.5, 1.7)
            during = (self._time >= start) & (self._time < end)
            gaze[during] += draw(-0.022, 0.022), draw(-0.014, 0.014)
            start = end
        return follow(gaze, EYE_JUMP_S, self._fps), blinks

    def _blinks(self, times: list[float]) -> np.ndarray:
        at = 1.4
        while at < self._time[-1]:
            if all(abs(at - other) > 1.1 for other in times):
                times.append(at)
            at += self._random.uniform(*BLINK_GAP_S)
        blink = np.zeros(self._frames)
        for time in times:
            blink = np.maximum(blink, pulse(self._time, time, BLINK_CLOSE_S, BLINK_OPEN_S))
        return blink
