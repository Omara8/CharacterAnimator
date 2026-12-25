"""Every move that only a tag asks for must be possible for a real body, from start to end."""

import numpy as np
import pytest

from acted import FPS, HELD_S, SIDES, WORD_S, act_out, eggs_of, last_key_s
from characteranimator.figure.character import load_character
from characteranimator.performance.choosing import SIZE_RANGE
from characteranimator.performance.moves import MOVES
from people import Person, write_person

ONLY_BY_TAG = [move for move in MOVES if not move.meanings]
SMALLEST, LARGEST = SIZE_RANGE
FASTEST = 5.0  # metres per second at the wrist
FINGERS_THICK_M = 0.015  # two of them may touch, not sink into each other
FARTHEST_ROLL = {"in": 95, "out": 100}  # of an upper arm, degrees
MOST_WRIST_BEND, MOST_SIDEWAYS_BEND = 65, 45
MOST_STRAIN = 15  # degrees between the pose asked for and the pose reached


@pytest.fixture(scope="module")
def person(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("person") / "model.glb", Person()))


@pytest.mark.parametrize(("size", "mirrored"), [(SMALLEST, False), (LARGEST, True)])
@pytest.mark.parametrize("move", ONLY_BY_TAG, ids=lambda move: move.name)
def test_a_body_can_do_it(person, move, size, mirrored):
    acted = act_out(person, move, size=size, mirrored=mirrored)
    assert acted.depth_in(eggs_of(person, "Spine", "UpperChest", "Head")) <= 0
    assert acted.between_arms > FINGERS_THICK_M
    assert acted.top_speed < FASTEST
    rolls = np.degrees(acted.shoulder_spins())
    assert -FARTHEST_ROLL["in"] < rolls.min()
    assert rolls.max() < FARTHEST_ROLL["out"]
    held = round((WORD_S + last_key_s(move) + HELD_S) * FPS) - 1
    for side in SIDES:
        bend, sideways = np.degrees(acted.wrist_bend(held, side))
        assert bend < MOST_WRIST_BEND
        assert sideways < MOST_SIDEWAYS_BEND
        assert max(np.degrees(acted.wrist_strain(held, side))) < MOST_STRAIN


def test_a_hand_inside_the_body_is_noticed(person):
    acted = act_out(person, ONLY_BY_TAG[0])
    chest = eggs_of(person, "UpperChest")
    acted.places[:, person.skeleton.index["LeftHand"]] = acted.places[
        :, person.skeleton.index["UpperChest"]
    ]
    assert acted.depth_in(chest) > 0.05
