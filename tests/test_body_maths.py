"""The quick rotations of the body agree with the textbook ones and with each other."""

import numpy as np
import pytest

from characteranimator.figure.maths import (
    Hinges,
    about,
    angle_of,
    between,
    between_each,
    euler,
    part_of,
    unit,
)

WAYS = np.random.default_rng(0).normal(size=(20, 2, 3))


def test_euler_turns_by_yaw_then_pitch_then_roll():
    x, y, z = np.eye(3)
    assert np.allclose(euler(0.3, -0.7, 1.1), about(y, -0.7) @ about(x, 0.3) @ about(z, 1.1))


def test_between_turns_one_direction_into_the_other():
    for start, end in WAYS:
        turn = between(start, end)
        assert np.allclose(turn @ unit(start), unit(end))
        assert np.allclose(turn @ turn.T, np.eye(3))


def test_many_turns_at_once_are_the_same_as_one_by_one():
    starts, ends = WAYS[:, 0], WAYS[:, 1]
    one_by_one = [between(start, end) for start, end in zip(starts, ends, strict=True)]
    assert np.allclose(between_each(starts, ends), one_by_one)
    angles = np.array([np.linspace(-2, 2, len(starts)), np.linspace(0, 1, len(starts))])
    expected = [[about(a, angle) for a, angle in zip(starts, row, strict=True)] for row in angles]
    assert np.allclose(Hinges(starts).turns(angles), expected)


def test_no_axis_means_no_turn():
    assert np.array_equal(about(np.zeros(3), 0.5), np.eye(3))


def test_a_part_of_a_turn():
    assert angle_of(part_of(about(WAYS[0, 0], 1.2), 0.25)) == pytest.approx(0.3)
