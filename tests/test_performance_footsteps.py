import numpy as np
import pytest

from characteranimator.performance.footsteps import (
    LEFT,
    RIGHT,
    STANDING_HALF_WIDTH_M,
    plan_ground,
    plan_steps,
)
from characteranimator.performance.plan import Walk

FPS = 30
START = Walk(-0.6, 0.0, 0.0)
CLOSEST_FEET_M = 0.09  # about the width of a shoe
WALKS = {
    "to the left": [START, Walk(1, 0.42, 0.0, 0.1)],
    "to the right and back": [START, Walk(1, -0.4, 0.0), Walk(6, 0.4, 0.0, -0.1)],
    "one step nearer": [START, Walk(1, 0.05, 0.24)],
    "one step back": [START, Walk(1, -0.08, -0.22, 0.15)],
    "back and across": [START, Walk(1, 0.4, 0.3), Walk(6, -0.4, -0.12)],
    "in from far away": [Walk(-0.6, 0.0, -4.9), Walk(-0.6, 0.0, 0.0)],
    "in a hurry": [START, Walk(1, 0.4, 0.0), Walk(1.5, -0.4, 0.2), Walk(2, 0.1, 0.0)],
}


@pytest.fixture(params=WALKS.values(), ids=WALKS.keys())
def walks(request):
    return request.param


def level(place):
    return place[:, [0, 2]]


def test_every_walk_ends_with_both_feet_beside_the_spot(walks):
    ground = plan_ground(walks, 20 * FPS, FPS)
    left, right = (level(ground.feet[foot].place)[-1] for foot in (LEFT, RIGHT))
    goal = np.array([walks[-1].x, walks[-1].z])
    assert (left + right) / 2 == pytest.approx(goal, abs=1e-6)
    assert np.linalg.norm(left - right) == pytest.approx(2 * STANDING_HALF_WIDTH_M)
    assert level(ground.root)[-1] == pytest.approx(goal, abs=0.01)


def test_planted_feet_do_not_slide(walks):
    ground = plan_ground(walks, 20 * FPS, FPS)
    for foot in (LEFT, RIGHT):
        place = ground.feet[foot].place
        planted = (place[1:, 1] == 0) & (place[:-1, 1] == 0)
        moved = np.linalg.norm(np.diff(level(place), axis=0), axis=1)
        # A swing may start or end within a frame, before the foot counts as lifted.
        assert moved[planted].max() < 0.002


def test_one_foot_is_always_on_the_ground(walks):
    feet = plan_ground(walks, 20 * FPS, FPS).feet
    assert not np.any((feet[LEFT].place[:, 1] > 0) & (feet[RIGHT].place[:, 1] > 0))


def test_feet_never_cross_or_touch(walks):
    feet = plan_ground(walks, 20 * FPS, FPS).feet
    gap = level(feet[LEFT].place) - level(feet[RIGHT].place)
    facing = (feet[LEFT].facing + feet[RIGHT].facing) / 2
    sideways = np.cos(facing) * gap[:, 0] - np.sin(facing) * gap[:, 1]
    assert np.linalg.norm(gap, axis=1).min() > CLOSEST_FEET_M
    assert sideways.min() > 0


def test_steps_land_in_order_on_alternating_feet(walks):
    steps = plan_steps(walks)
    times = [step.lands for step in steps[1:]]
    assert times == sorted(times)
    assert {step.foot for step in steps[-2:]} == {LEFT, RIGHT}


def test_a_sideways_walk_turns_the_body_that_way():
    ground = plan_ground([START, Walk(1, 0.42, 0.0)], 6 * FPS, FPS)
    assert ground.facing.max() > 0.5
    assert ground.facing[-1] == pytest.approx(0, abs=0.01)
