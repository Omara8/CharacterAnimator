from collections import Counter

import numpy as np
import pytest

from characteranimator.performance.choosing import SIZE_RANGE
from characteranimator.performance.choreography import SIZE_CENTRE, sized
from characteranimator.performance.hands import HANDS, PLACE
from characteranimator.performance.moves import MIRRORED_CHANNELS, MOVES, RELAXED, move_named
from characteranimator.performance.vocabulary import Meaning

SHOULDER = np.array([0.19, 0.0, 0.0])
ARM_M = 0.577
SIZES = (*SIZE_RANGE, 1.0)


def test_move_names_are_unique_and_found_whatever_the_case():
    assert len({move.name for move in MOVES}) == len(MOVES)
    assert move_named("Shrug").name == "shrug"
    assert move_named("nothing like this") is None


def test_every_pose_exists_and_is_used():
    used = {name for move in MOVES for key in move.hands for name in (key.left, key.right)}
    used |= {name for stance in RELAXED for name in stance}
    assert used - {None} == set(HANDS)


def test_every_move_is_described_in_one_short_line():
    assert [move.name for move in MOVES if not 0 < len(move.about) < 60] == []


def test_every_meaning_has_at_least_three_moves():
    variants = Counter(meaning for move in MOVES for meaning in move.meanings)
    assert [m for m in Meaning if m is not Meaning.TAG and variants[m] < 3] == []


@pytest.mark.parametrize("move", MOVES, ids=lambda move: move.name)
def test_mirroring_swaps_hands_and_turns_and_twice_gives_the_original(move):
    mirrored = move.mirrored()
    assert mirrored.mirrored() == move
    for key, other in zip(move.hands, mirrored.hands, strict=True):
        assert (key.at, key.left, key.right) == (other.at, other.right, other.left)
    for lean, other in zip(move.body, mirrored.body, strict=True):
        assert all(getattr(lean, name) == -getattr(other, name) for name in MIRRORED_CHANNELS)
        assert (lean.forward, lean.shrug, lean.sink) == (other.forward, other.shrug, other.sink)


@pytest.mark.parametrize("name", [n for n, p in HANDS.items() if not p.by_face and n != "rest"])
def test_hands_stay_in_reach_and_out_of_the_body_at_every_size(name):
    pose = HANDS[name]
    for size in SIZES:
        x, y, z = SIZE_CENTRE + (np.array(pose.place) - SIZE_CENTRE) * size
        assert np.linalg.norm([x, y, z] - SHOULDER) < ARM_M
        assert abs(x) >= 0.18 or y >= 0 or z >= 0.18 or z <= -0.15


@pytest.mark.parametrize("name", HANDS)
def test_the_palm_does_not_face_along_the_fingers(name):
    fingers, palm = (np.array(way) for way in (HANDS[name].fingers, HANDS[name].palm))
    cosine = fingers @ palm / np.linalg.norm(fingers) / np.linalg.norm(palm)
    assert abs(cosine) < 0.9


@pytest.mark.parametrize("name", ["please", "clap_shut", "steeple"])
def test_hands_that_touch_stay_together_when_the_voice_is_quiet(name):
    quiet, loud = (sized(HANDS[name], size)[PLACE] for size in SIZE_RANGE)
    assert (quiet == loud).all()
