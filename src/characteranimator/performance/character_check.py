"""Is a 3D model complete enough to talk and act? Says what is missing in plain words."""

from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np

from characteranimator.core.finding import Finding
from characteranimator.figure.character import Character, load_character
from characteranimator.figure.glb import ModelError
from characteranimator.figure.skeleton import SIDES
from characteranimator.performance.face_shapes import missing_abilities

MOST_POINTS = 600_000
SHORTEST_LIMB = 0.12  # of the character's height
STRAIGHT_BACK = 0.12  # sideways or forward lean of the rest pose, as a share of the height

Check = Callable[[Character], Iterator[Finding]]


def _talking(character: Character) -> Iterator[Finding]:
    missing = missing_abilities(character.shape_names())
    if "talk" in missing:
        if character.skeleton.has("Jaw"):
            yield Finding(
                "warning",
                "The model has no mouth shapes, so only its jaw will move when it talks",
                "Add mouth shapes for better lip sync (see the 3D character guide)",
            )
        else:
            yield Finding(
                "warning",
                "The model has no mouth shapes and no jaw bone, so its mouth will not move",
                "Add mouth shapes, or a bone called Jaw (see the 3D character guide)",
            )
    if "blink" in missing:
        yield Finding(
            "warning",
            "The model has no blink shapes, so it will never blink",
            "Add the shapes eyeBlinkLeft and eyeBlinkRight",
        )
    if "show feelings" in missing:
        yield Finding(
            "warning",
            "The model has no smile or eyebrow shapes, so its face will show no feelings",
            "Add shapes such as mouthSmileLeft, mouthSmileRight and browInnerUp",
        )


def _hands_and_eyes(character: Character) -> Iterator[Finding]:
    has = character.skeleton.has
    if not all(has(f"{side}Index1") for side in SIDES):
        yield Finding(
            "warning",
            "The hands have no finger bones, so they cannot point, count or make a fist",
            "Rig the fingers with three bones each",
        )
    if not (has("LeftEye") and has("RightEye")):
        yield Finding(
            "warning",
            "The model has no eye bones, so its eyes cannot look around",
            "Add a bone in the middle of each eye",
        )


def _limbs(character: Character) -> Iterator[Finding]:
    size, at = character.proportions, character.skeleton.at
    height = size.landmarks[-1]
    for limb, bones in (
        ("arms", ("UpperArm", "LowerArm", "Hand")),
        ("legs", ("UpperLeg", "LowerLeg", "Foot")),
    ):
        points = np.array([at(f"Left{bone}") for bone in bones])
        if np.linalg.norm(np.diff(points, axis=0), axis=1).sum() < SHORTEST_LIMB * height:
            yield Finding(
                "warning",
                f"The {limb} are very short for the body, so moves will look small",
            )


def _rest_pose(character: Character) -> Iterator[Finding]:
    at = character.skeleton.at
    lean = at("Head") - at("Hips")
    if np.hypot(lean[0], lean[2]) > STRAIGHT_BACK * character.proportions.landmarks[-1]:
        yield Finding(
            "warning",
            "The model is saved in a leaning or moving pose, so it will never stand straight",
            "Export it standing upright, with its arms out to the sides or hanging",
        )


def _weight(character: Character) -> Iterator[Finding]:
    points = sum(len(part.position) for part in character.parts)
    if points > MOST_POINTS:
        yield Finding(
            "warning",
            f"The model is very detailed ({points:,} points), so videos will take longer to make",
        )


CHECKS: tuple[Check, ...] = (_talking, _hands_and_eyes, _limbs, _rest_pose, _weight)


def check_character(path: Path) -> list[Finding]:
    """Every problem found. An empty list means the model can do everything the app does."""
    try:
        character = load_character(path)
    except ModelError as error:
        return [Finding("error", str(error), error.fix)]
    return [finding for check in CHECKS for finding in check(character)]
