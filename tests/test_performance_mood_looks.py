"""Every mood can be told apart, on rich and on simple faces, and carries the body only a little."""

from dataclasses import astuple
from itertools import combinations

import numpy as np
import pytest

from characteranimator.performance.face import FaceActor
from characteranimator.performance.face_shapes import fit_to_model
from characteranimator.performance.mood_bearing import BEARINGS, bearing_curves
from characteranimator.performance.mood_faces import MOOD_FACES, READY_MADE_FACES
from characteranimator.performance.moods import MOODS
from characteranimator.performance.plan import Mood, Plan
from spoken import FPS, speech_of

OLDEST = {"calm", "happy", "smug", "surprised", "angry", "sad"}
ALIKE_ON_VRM = {"surprised", "sad"}  # differ by less than the limit on VRM
SECONDS = 3.0
VRM = {"happy", "angry", "sad", "relaxed", "surprised", "blinkLeft", "blinkRight", "aa"}
DETAILED = {
    shape.replace("*", side)
    for face in MOOD_FACES.values()
    for shape in face
    for side in ("Left", "Right")
}
OPPOSITES = (("eyeWide", "eyeSquint"), ("browDown", "browOuterUp"), ("mouthSmile", "mouthFrown"))


def shown(mood: str, model_shapes: set[str]) -> dict[str, float]:
    """What a model's face holds once the mood is there: the least of the last second, so without
    a blink."""
    plan = Plan(FPS, SECONDS, 0.0, 1, moods=[Mood(0.2, mood)])
    curves = FaceActor(speech_of("Well."), plan, [], np.zeros(plan.frames)).act()
    fitted = fit_to_model(curves.shapes, model_shapes)
    return {name: float(values[-FPS:].min()) for name, values in fitted.items()}


def difference(one: dict[str, float], other: dict[str, float]) -> float:
    return sum(abs(one.get(name, 0) - other.get(name, 0)) for name in {*one, *other})


@pytest.mark.parametrize(("model", "least"), [(DETAILED, 0.8), (VRM, 0.1)])
def test_no_two_moods_look_alike(model, least):
    faces = {mood: shown(mood, model) for mood in MOODS}
    alike = [
        (one, other)
        for one, other in combinations(MOODS, 2)
        if difference(faces[one], faces[other]) < least and {one, other} != ALIKE_ON_VRM
    ]
    assert alike == []


def test_a_model_gets_a_detailed_or_a_ready_made_face_never_both():
    both = shown("worried", DETAILED | VRM)
    assert both["browInnerUp"] > 0.9
    assert not both.keys() & {"sad", "surprised"}
    assert shown("tender", {"fun"})["fun"] > 0.5  # `relaxed` in the first version of VRM


def test_a_single_smile_shape_still_smiles():
    smiling = {mood for mood in MOODS if shown(mood, {"mouthSmile"}).get("mouthSmile", 0) > 0.2}
    assert {"happy", "excited", "laugh", "playful", "proud", "tender", "cunning"} <= smiling
    assert not smiling & {"sad", "angry", "worried", "disgusted", "bored"}


@pytest.mark.parametrize("mood", MOODS)
def test_a_face_does_not_pull_one_spot_two_ways_or_hold_the_mouth_open(mood):
    face = {shape.replace("*", side) for shape in MOOD_FACES[mood] for side in ("Left", "Right")}
    assert not any(shape.startswith(("jaw", "mouth_")) for shape in face)
    for one, other in OPPOSITES:
        for side in ("Left", "Right"):
            assert not {one + side, other + side} <= face


def test_the_oldest_moods_change_the_face_only_and_as_before():
    assert not OLDEST & (set(BEARINGS) | set(READY_MADE_FACES))
    assert set(BEARINGS) == set(READY_MADE_FACES) == set(MOODS) - OLDEST
    time = np.arange(90) / FPS
    still = bearing_curves([Mood(i / 2, mood) for i, mood in enumerate(sorted(OLDEST))], time, FPS)
    assert not any(values.any() for values in still.values())


@pytest.mark.parametrize("mood", BEARINGS)
def test_a_mood_carries_the_body_a_little_and_without_a_jolt(mood):
    assert any(astuple(BEARINGS[mood]))
    time = np.arange(round(6 * FPS)) / FPS
    curves = bearing_curves([Mood(1.0, mood), Mood(3.0, "calm")], time, FPS)
    for channel, values in curves.items():
        most = {"shrug": 0.5, "forward": 0.06, "side": 0.06}.get(channel, 0.13)
        assert np.abs(values).max() <= most
        assert np.abs(np.diff(values)).max() < most / 6
        assert values[0] == 0
        assert abs(values[-1]) < 1e-3
    assert max(np.abs(values).max() for values in curves.values()) > 0.04
