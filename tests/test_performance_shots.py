"""Where the camera stands, how it moves, and where the character looks."""

from itertools import pairwise
from types import MappingProxyType

import numpy as np
import pytest

from characteranimator.config import PerformanceSettings
from characteranimator.performance.blocking import Blocking
from characteranimator.performance.camera import swayed
from characteranimator.performance.footsteps import plan_ground
from characteranimator.performance.looking import GLANCE_GAP_S, camera_looks, screen_looks
from characteranimator.performance.shots import SHORTEST_SHOT_S, CameraCrew, CrewShots
from characteranimator.performance.standpoint import FROM_CHEST, NEAR, WHOLE_BODY, Standpoint
from characteranimator.performance.turning import CHEST_TURN, MOST_CHEST_TURN, TurningBlocking
from spoken import speech_of

TALK = " ".join(["Good evening and welcome to the show. Who keeps stealing my socks?"] * 14)
TORSO = Standpoint(is_whole_body=False)


@pytest.fixture(scope="module")
def speech():
    return speech_of(TALK)


def shots_of(
    speech,
    standpoint=TORSO,
    moves="dynamic",
    seed=3,
    beside_screen=False,
    named=MappingProxyType({}),
):
    crew = CameraCrew(standpoint, moves, seed, beside_screen=beside_screen, named=named)
    return CrewShots(crew, seed, follows=False).shots(speech, [])


def angle_of(shot):
    return float(np.arctan2(shot.eye_from[0], shot.eye_from[2]))


def edges(eye, target, lens):
    """The heights at the bottom and the top of the picture, for a level camera."""
    half = np.linalg.norm(np.subtract(eye, target)) * np.tan(np.radians(lens) / 2)
    return target[1] - half, target[1] + half


@pytest.mark.parametrize("moves", ["still", "gentle"])
def test_without_cuts_there_is_one_shot_from_the_chosen_place(speech, moves):
    (shot,) = shots_of(speech, Standpoint(False, angle=0.6), moves)
    assert angle_of(shot) == pytest.approx(0.6, abs=0.01)
    assert shot.eye_from == shot.eye_to
    assert bool(shot.sway) == (moves == "gentle")


def test_every_cut_goes_to_another_angle_after_long_enough(speech):
    for seed in range(5):
        shots = shots_of(speech, seed=seed)
        assert len(shots) > 3
        assert all(abs(angle_of(a) - angle_of(b)) > 0.3 for a, b in pairwise(shots))
        times = [shot.time for shot in shots] + [speech.duration]
        assert min(b - a for a, b in pairwise(times)) >= SHORTEST_SHOT_S - 0.001


@pytest.mark.parametrize("angle", [0.44, -0.44, 1.2, -1.2])
def test_cameras_beside_a_screen_stay_on_their_side(speech, angle):
    shots = shots_of(speech, Standpoint(False, angle=angle), beside_screen=True)
    assert len({round(angle_of(shot), 1) for shot in shots}) == 2
    assert all(angle_of(shot) * angle > 0.2 * abs(angle) for shot in shots)


def test_a_torso_never_shows_anything_below_the_chest(speech):
    for shot in shots_of(speech):
        assert edges(shot.eye_from, shot.target_from, shot.lens_from)[0] >= FROM_CHEST[0] - 0.01


@pytest.mark.parametrize("is_whole_body", [True, False])
@pytest.mark.parametrize("zoom", [0.6, 1.0, 1.6])
def test_the_head_is_always_in_the_picture(is_whole_body, zoom):
    shot = Standpoint(is_whole_body, zoom=zoom).shot()
    bottom, top = edges(shot.eye_from, shot.target_from, shot.lens_from)
    assert top >= 1.89
    usual = WHOLE_BODY if is_whole_body else FROM_CHEST
    assert top - bottom == pytest.approx((usual[1] - usual[0]) / zoom, abs=0.01)


def test_a_tag_cuts_near_and_the_next_tag_goes_back():
    spoken = speech_of("Hello there my friends. [close] Listen to me now. [calm] That was all.")
    first, near, last = shots_of(spoken, moves="still")
    assert near.time == pytest.approx(spoken.phrases[1].start - 0.12, abs=0.01)
    bottom, _top = edges(near.eye_from, near.target_from, near.lens_from)
    assert bottom == pytest.approx(NEAR[0], abs=0.01)
    assert first.eye_from == last.eye_from


def test_a_named_camera_stays_through_other_tags_until_the_next_name():
    named = {"left": Standpoint(False, angle=0.6), "desk": Standpoint(False, angle=-0.9, zoom=1.4)}
    spoken = speech_of(
        "Hello there my friends. [camera left] [happy] Over here now. [shrug] Who knows that. "
        "[Camera  DESK] And here we are. [camera nowhere] That was all."
    )
    assert [phrase.words[0].tag for phrase in spoken.phrases[1:3]] == ["happy", "shrug"]
    first, left, desk = shots_of(spoken, moves="still", named=named)
    angles = [angle_of(shot) for shot in (first, left, desk)]
    assert angles == pytest.approx([0, 0.6, -0.9], abs=0.01)
    assert left.time == pytest.approx(spoken.phrases[1].start - 0.12, abs=0.01)
    assert desk.eye_from == named["desk"].shot().eye_from


def test_a_named_camera_at_the_first_words_opens_the_video_and_is_never_left():
    named = {"left": Standpoint(False, angle=0.6)}
    shots = shots_of(speech_of(f"[camera left] {TALK}"), named=named)
    assert shots[0].time == 0 and len(shots) > 3
    assert all(angle_of(shot) == pytest.approx(0.6, abs=0.01) for shot in shots)


def test_a_floating_camera_keeps_its_height_and_never_goes_far():
    time = np.linspace(0, 120, 2000)
    gap = np.tile([0.0, 0.3, 3.0], (len(time), 1))
    floating = swayed(gap, time, 1.0)
    assert np.allclose(floating[0], gap[0])
    assert np.abs(floating - gap).max() < 0.25
    assert np.linalg.norm(np.diff(floating, axis=0), axis=1).max() < 0.01  # no jumps


def test_the_chest_turns_to_the_camera_on_air_and_the_feet_stay(speech):
    crew = CameraCrew(TORSO, "dynamic", 3, beside_screen=False)
    blocking = TurningBlocking(Blocking(3, roam=0.0, walk_in=False), crew, is_planted=True)
    ground = plan_ground(blocking.walks(speech), 600, 30)
    assert not np.ptp(ground.root, axis=0).any()
    changes = crew.on_air(speech)
    for phrase, stance in zip(speech.phrases, blocking.stances(speech)[1:], strict=True):
        angle = [change for change in changes if change.time <= phrase.start][-1].standpoint.angle
        goal = np.clip(angle * CHEST_TURN, -MOST_CHEST_TURN, MOST_CHEST_TURN)
        assert abs(stance.twist - goal) < 0.1
        assert stance.hip == 0


def test_at_a_screen_the_glances_into_the_camera_are_short_and_not_too_often(speech):
    looks = screen_looks(speech)
    assert looks[0].at == "camera"
    assert [look.at for look in looks] == ["camera", "screen"] * (len(looks) // 2)
    assert len(looks) >= 4
    for (_, away), (back, _) in pairwise(zip(looks[::2], looks[1::2], strict=True)):
        assert back.time - away.time >= GLANCE_GAP_S - 0.01


def test_tags_turn_the_eyes():
    spoken = speech_of("Good morning. [screen] Look at this now. [camera] And now at me.")
    second, third = (phrase.start for phrase in spoken.phrases[1:])
    assert [(look.at, look.time) for look in camera_looks(spoken)] == [
        ("camera", 0.0),
        ("screen", pytest.approx(second, abs=0.01)),
        ("camera", pytest.approx(third, abs=0.01)),
    ]
    times = [look.time for look in screen_looks(spoken)]
    assert times == sorted(times)
    asked = [look for look in screen_looks(spoken) if look.at == "camera"][-1]
    assert asked.time == pytest.approx(third, abs=0.01)


def test_a_camera_beside_a_screen_is_never_in_front_of_it():
    assert PerformanceSettings(looks_at="screen").bearing == 25
    assert PerformanceSettings(looks_at="screen", camera_angle=-10).bearing == -25
    assert PerformanceSettings(looks_at="screen", camera_angle=50).bearing == 50
    assert PerformanceSettings(camera_angle=-10).bearing == -10


def test_the_microphone_stands_away_from_the_camera():
    assert PerformanceSettings().microphone_side == 0
    assert PerformanceSettings(microphone=True, camera_angle=30).microphone_side == -1
    assert PerformanceSettings(microphone=True, camera_angle=-30).microphone_side == 1
    assert PerformanceSettings(microphone=True).stands_still
