"""A live character: what it hears, how it moves, and that it keeps going."""

import numpy as np
import pytest

from characteranimator.config import LiveViewSettings
from characteranimator.figure.character import load_character
from characteranimator.figure.maths import ease, follow
from characteranimator.live.gestures import Gestures
from characteranimator.live.hearing import SILENCE, Ear, Heard
from characteranimator.live.listener import PATIENCE, Listener
from characteranimator.live.moves import MovePlayer
from characteranimator.live.pace import FPS, Pace
from characteranimator.live.performer import LivePerformer
from characteranimator.live.spring import Spring
from characteranimator.performance.footsteps import LEFT, RIGHT
from characteranimator.performance.hands import HANDS
from characteranimator.performance.moods import MOODS
from characteranimator.performance.moves import MOVES
from people import Person, write_person

RATE = 16000
TALKING = Heard(0.8, {"D": 1.0}, False)


@pytest.fixture(scope="module")
def character(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("live") / "person.glb", Person()))


def tone(hertz: float, loud: float = 0.3, seconds: float = 1.0) -> np.ndarray:
    return loud * np.sin(2 * np.pi * hertz * np.arange(int(RATE * seconds)) / RATE)


def listen(sound: np.ndarray) -> list[Heard]:
    ear = Ear(RATE, FPS)
    return [ear.listen(piece) for piece in np.array_split(sound, len(sound) * FPS // RATE)]


def strongest(heard: Heard) -> str:
    return max(heard.mouth, key=heard.mouth.get)


@pytest.mark.parametrize(("stages", "offline"), [(1, follow), (2, ease)])
def test_a_spring_moves_exactly_like_the_one_for_videos(stages, offline):
    goals = np.repeat(np.random.default_rng(1).normal(size=(4, 3)), 12, axis=0)
    spring = Spring(0.1, FPS, goals[0], stages)
    assert np.allclose([spring.step(goal) for goal in goals], offline(goals, 0.1, FPS))


def test_the_mouth_is_shut_in_a_quiet_room():
    noise = np.random.default_rng(0).normal(0, 0.0004, RATE)
    assert {strongest(heard) for heard in listen(noise)} == {"X"}


def test_different_sounds_give_different_mouths():
    hiss = np.random.default_rng(0).normal(0, 0.1, RATE)
    hiss = np.diff(np.diff(hiss, prepend=0), prepend=0)
    assert strongest(listen(hiss)[-1]) == "B"
    assert strongest(listen(tone(300))[-1]) == "E"
    assert strongest(listen(tone(2000))[-1]) == "C"


def test_the_shares_of_a_mouth_add_up_to_one():
    for heard in listen(tone(300) + tone(1500, 0.1)):
        assert sum(heard.mouth.values()) == pytest.approx(1)


def test_a_soft_speaker_opens_the_mouth_as_far_as_a_loud_one():
    loud, soft = (listen(tone(400, size, 3))[-1].level for size in (0.5, 0.05))
    assert soft == pytest.approx(loud, abs=0.05)


@pytest.mark.parametrize(
    ("before", "leak"), [([], 0.005), ([tone(300, 0.1, 3), tone(300, 0.0, 60)], 0.01)]
)
def test_what_leaks_from_headphones_is_not_taken_for_a_voice(before, leak):
    heard = listen(np.concatenate([*before, tone(300, leak, 20)]))
    assert {strongest(one) for one in heard[-19 * FPS :]} == {"X"}


def test_a_loud_noise_does_not_hide_a_soft_voice_for_long():
    heard = listen(np.concatenate([tone(300, 0.6, 0.5), tone(300, 0.04, 5)]))
    assert strongest(heard[-1]) != "X"


def test_after_a_shout_it_gets_used_to_the_usual_voice_again():
    heard = listen(np.concatenate([tone(300, 0.6, 1), tone(300, 0.15, 25)]))
    assert heard[FPS + 3].level < 0.3 < 0.5 < heard[-1].level


def test_a_word_that_stands_out_is_stressed_once():
    sound = np.concatenate([tone(300, 0.05), tone(300, 0.4)])
    assert sum(heard.is_stressed for heard in listen(sound)) == 1


def test_a_move_begins_at_once_and_the_hands_go_down_again():
    player = MovePlayer()
    player.start("thumbs up", 2.0)
    _, is_gesture = player.hand(RIGHT, 2.0)
    assert is_gesture
    assert player.is_busy(2.1)
    pose, is_gesture = player.hand(RIGHT, 20.0)
    assert not is_gesture and np.array_equal(pose, HANDS["rest"].numbers())
    assert not player.is_busy(20.0)


def test_a_new_move_takes_over_both_hands():
    player = MovePlayer()
    player.start("arms crossed", 0.0)
    assert player.hand(LEFT, 0.5)[1]
    player.start("thumbs up", 0.5)
    assert not player.hand(LEFT, 0.5)[1]
    assert not player.hand(LEFT, 1.5)[1]


def test_a_stressed_word_never_interrupts_what_was_asked_for():
    player = MovePlayer()
    gestures, started, begin = Gestures(player, np.random.default_rng(1)), [], player.start

    def start(name: str, *how, **more) -> None:
        started.append(name)
        begin(name, *how, **more)

    player.start = start
    gestures.play("wave", 2.0)
    gestures.beat(0.8, 2.2)
    assert started == ["wave"]
    gestures.beat(0.8, 20.0)
    assert len(started) == 2


def test_unknown_wishes_are_refused(character):
    performer = LivePerformer(character, FPS)
    with pytest.raises(ValueError, match="moonwalk"):
        performer.play("moonwalk")
    with pytest.raises(ValueError, match="hangry"):
        performer.set_mood("hangry")


def test_the_mouth_follows_the_voice_and_shuts_after_it(character):
    performer = LivePerformer(character, FPS)
    talking = [performer.act(TALKING) for _ in range(15)][-1].shapes
    silent = [performer.act(SILENCE) for _ in range(15)][-1].shapes
    moved = {name for name in talking if talking[name] - silent[name] > 0.3}
    assert moved


def test_every_move_and_mood_can_be_done_live(character):
    performer = LivePerformer(character, FPS)
    before = performer.act(SILENCE)
    for number, move in enumerate(MOVES):
        performer.play(move.name)
        performer.set_mood(MOODS[number % len(MOODS)])
        for _ in range(3):
            frame = performer.act(TALKING)
            assert np.isfinite(frame.bones).all()
            assert np.abs(frame.bones - before.bones).max() < 1.0  # nothing leaps
            before = frame


def angles(performer: LivePerformer, seconds: float, heard: Heard = SILENCE) -> np.ndarray:
    """How far round the camera is on every frame."""
    frames = [performer.act(heard) for _ in range(round(seconds * FPS))]
    gaps = np.array([frame.eye - frame.target for frame in frames])
    return np.arctan2(gaps[:, 0], gaps[:, 2])


def test_the_camera_is_at_once_where_it_belongs_and_later_glides(character):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings(camera_angle=40))
    assert np.allclose(angles(performer, 1), np.radians(40))
    performer.show_view(LiveViewSettings(camera_angle=-40, body="full"))
    gone = angles(performer, 5)
    assert gone[0] > 0.6 and gone[-1] == pytest.approx(np.radians(-40), abs=0.01)
    assert np.abs(np.diff(gone)).max() < 0.1


def test_a_whole_body_is_shown_from_the_ground_up(character):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings(body="full"))
    frame = performer.act(SILENCE)
    half = np.linalg.norm(frame.eye - frame.target) * np.tan(np.radians(frame.lens) / 2)
    assert frame.target[1] - half < 0
    assert frame.target[1] + half > character.proportions.landmarks[-1]


def test_shoulders_up_shows_the_whole_head_and_little_else(character):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings(body="shoulders"))
    frame = performer.act(SILENCE)
    half = np.linalg.norm(frame.eye - frame.target) * np.tan(np.radians(frame.lens) / 2)
    crown, height = frame.target[1] + half, character.proportions.landmarks[-1]
    assert crown > height
    assert 0.6 * height < frame.target[1] - half < 0.8 * height


def test_a_dynamic_camera_moves_without_a_leap_and_stays_beside_the_screen(character):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings(camera_moves="dynamic", looks_at="screen"))
    seen = angles(performer, 45)
    assert np.ptp(seen) > 0.1
    assert seen.min() > 0.3
    assert np.abs(np.diff(seen)).max() < 0.02


@pytest.mark.parametrize("angle", [50, -50])
def test_the_head_turns_to_the_camera_or_stays_at_the_screen(character, angle):
    noses = {}
    for looks_at in ("camera", "screen"):
        performer = LivePerformer(character, FPS)
        performer.show_view(LiveViewSettings(camera_angle=angle, looks_at=looks_at))
        frames = [performer.act(SILENCE) for _ in range(FPS * 2)]
        noses[looks_at] = frames[-1].bones[character.skeleton.index["Head"], 0, 2]
    assert noses["camera"] * np.sign(angle) > 0.5
    assert abs(noses["screen"]) < 0.2


def test_someone_at_a_screen_glances_into_the_camera_now_and_then(character):
    performer = LivePerformer(character, FPS)
    performer.show_view(LiveViewSettings(camera_angle=50, looks_at="screen"))
    aims = []
    for _ in range(FPS * 30):
        performer.act(SILENCE)
        aims.append(performer._now.head_aim[0])
    assert max(aims) > 0.6
    assert 0.02 < np.mean(np.array(aims) > 0.4) < 0.4


def test_a_short_pause_between_two_lumps_of_sound_is_not_silence():
    listener = Listener(FPS)
    listener.take(RATE, tone(300, seconds=0.1))
    assert strongest(listener.heard()) == "E"
    assert [strongest(listener.heard()) for _ in range(PATIENCE + 1)] == ["E"] * PATIENCE + ["X"]


def test_another_sound_with_another_rate_is_understood_too():
    listener = Listener(FPS)
    listener.take(RATE, tone(300))
    listener.heard()
    listener.take(RATE, tone(300))
    listener.take(RATE * 2, np.repeat(tone(300), 2))
    assert strongest(listener.heard()) == "E"


def test_the_pace_makes_up_for_a_timer_that_is_a_little_late():
    pace, now = Pace(0.0), 0.0
    for _ in range(FPS * 3):
        now += pace.wait_after_picture(now) + 0.002
    assert now == pytest.approx(3, abs=0.01)
    assert pace.pictures_per_second == pytest.approx(FPS, abs=1)


def test_after_a_hitch_the_pace_does_not_hurry():
    pace = Pace(0.0)
    pace.wait_after_picture(0.0)
    assert pace.wait_after_picture(5.0) == 0
    assert pace.wait_after_picture(5.0) == pytest.approx(1 / FPS)
    assert pace.pictures_per_second == 2
