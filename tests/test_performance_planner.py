from dataclasses import replace
from itertools import pairwise

import pytest

from cameras import moving_camera
from characteranimator.performance.blocking import RELOCATE_S, STILL_S, Blocking
from characteranimator.performance.choosing import GesturePlanner
from characteranimator.performance.looking import screen_looks
from characteranimator.performance.plan import Plan
from characteranimator.performance.planner import PerformancePlanner
from characteranimator.performance.shots import SHORTEST_SHOT_S
from spoken import LEAD_S, speech_of

STORY = "\n".join(
    [
        "Two hundred years ago a young sailor walked out of a tavern. He never came back.",
        "Nobody knew what happened. The whole town listened for news, and there was silence.",
        "So how did it end? Suddenly a letter arrived. Everyone thought it was wrong.",
        "She sold the house, bought a tiny boat, and travelled across the ocean.",
        "Finally they met on a beach. It was the best day of the year.",
    ]
    * 3
)


@pytest.fixture(scope="module")
def speech():
    return speech_of(STORY)


def plan_of(speech, seed):
    planner = PerformancePlanner(
        GesturePlanner(seed),
        Blocking(seed, roam=1.0, walk_in=False),
        moving_camera(seed),
        screen_looks,
    )
    return planner.plan(speech, lead_s=LEAD_S, tail_s=1.0, seed=seed)


def test_the_same_seed_gives_the_same_plan_and_another_seed_another(speech):
    assert plan_of(speech, 3) == plan_of(speech, 3)
    other = plan_of(speech, 4)
    assert [m.name for m in other.moves] != [m.name for m in plan_of(speech, 3).moves]
    assert other.walks != plan_of(speech, 3).walks


def test_a_plan_survives_being_saved_and_loaded(speech, tmp_path):
    plan = plan_of(speech, 3)
    plan.save(tmp_path / "plan.json")
    loaded = Plan.load(tmp_path / "plan.json")
    # JSON has lists where the shots have tuples.
    shots = [
        replace(
            shot,
            **{
                name: tuple(getattr(shot, name))
                for name in ("eye_from", "eye_to", "target_from", "target_to")
            },
        )
        for shot in loaded.shots
    ]
    assert replace(loaded, shots=shots) == plan


def test_every_phrase_has_a_mood_and_a_stance(speech):
    plan = plan_of(speech, 3)
    assert len(plan.moods) == len(speech.phrases)
    assert len(plan.stances) == len(speech.phrases) + 1


def test_no_shot_is_shorter_than_the_minimum(speech):
    for seed in range(5):
        plan = plan_of(speech, seed)
        times = [shot.time for shot in plan.shots] + [speech.duration]
        assert min(b - a for a, b in pairwise(times)) >= SHORTEST_SHOT_S - 0.001


def test_the_character_takes_its_time_between_walks(speech):
    for seed in range(5):
        walks = Blocking(seed, roam=1.0, walk_in=False).walks(speech)[1:]
        assert walks
        assert all(b.time - a.time >= STILL_S - 0.001 for a, b in pairwise(walks))


def test_big_crossings_wait_for_a_new_section(speech):
    walks = Blocking(1, roam=1.0, walk_in=False).walks(speech)
    sections = [phrase.start for phrase in speech.phrases if phrase.opens_section]
    crossings = [b.time for a, b in pairwise(walks) if abs(b.x - a.x) > 0.35]
    assert crossings
    assert all(any(abs(time - start) < 0.2 for start in sections) for time in crossings)
    gaps = [b - a for a, b in pairwise(crossings)]
    assert all(gap >= RELOCATE_S - 0.001 for gap in gaps)


def test_no_roaming_means_standing_on_the_spot(speech):
    (only,) = Blocking(1, roam=0.0, walk_in=False).walks(speech)
    assert (only.x, only.z) == (0.0, 0.0)


def test_walking_in_ends_in_the_middle(speech):
    start, middle = Blocking(1, roam=0.0, walk_in=True).walks(speech)
    assert start.z < -3
    assert (middle.x, middle.z) == (0.0, 0.0)
