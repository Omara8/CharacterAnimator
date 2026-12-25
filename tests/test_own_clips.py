"""Animations inside a character's own file are played, whatever tool made the file."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from cameras import moving_camera
from characteranimator.figure.character import load_character
from characteranimator.figure.clip_names import list_animations, own_moves
from characteranimator.figure.clips import _Channel
from characteranimator.figure.quaternions import part_way, to_quaternions, to_turns
from characteranimator.live.hearing import SILENCE
from characteranimator.live.performer import LivePerformer
from characteranimator.performance.bake import perform
from characteranimator.performance.blocking import Blocking
from characteranimator.performance.choosing import GesturePlanner
from characteranimator.performance.meaning import Meaning
from characteranimator.performance.own_clips import BLEND_S, moves_the_legs
from characteranimator.performance.plan import Plan, PlannedClip
from characteranimator.performance.planner import OwnMove, PerformancePlanner
from characteranimator.performance.tags import OWN_GROUP, own_tags, unknown_tags
from people import CAST, Animation, Person, write_person
from spoken import FPS, LEAD_S, speech_of

SCRIPT = "Good evening to all of you. [big bow] Thank you so much for coming here. [happy] Goodbye."
STILL = (0.0, 0.0, 0.0, 1.0)


def about(axis, angle):
    return (*np.multiply(axis, np.sin(angle / 2)), np.cos(angle / 2))


def keys(*quaternions):
    return np.array(quaternions, float)


RAISED = about((0.6, 0.0, 0.8), 1.1)
BOW = Animation(
    times=(0.0, 0.5, 1.5, 2.0),
    turns={
        "Hips": keys(STILL, about((1, 0, 0), 0.4), about((1, 0, 0), 0.4), STILL),
        "LeftUpperArm": keys(RAISED, RAISED, RAISED, RAISED),
        "RightLowerLeg": keys(STILL, about((1, 0, 0), 0.5), about((1, 0, 0), 0.5), STILL),
    },
    hips=np.array([[0, 0, 0], [0, -0.2, 0.5], [0, -0.2, 1.5], [0, 0, 2.0]]),
    face={0: (0.0, 1.0, 1.0, 0.0)},
)
NOD = Animation((0.0, 1.0), {"Head": keys(STILL, about((1, 0, 0), 0.6))})
IDLE = Animation(
    (0.0, 1.0, 2.0),
    {
        "Chest": keys(STILL, about((1, 0, 0), 0.1), STILL),
        "LeftUpperLeg": keys(STILL, about((1, 0, 0), 0.3), STILL),
        "tail_0": keys(STILL, about((1, 0, 0), -0.5), STILL),
    },
)
POSE = Animation((0.0, 0.01), {"Head": keys(RAISED, RAISED)})


def person(tmp_path, who=CAST["grown-up"], **animations):
    named = {name.replace("_", " ").title(): one for name, one in animations.items()}
    return load_character(write_person(tmp_path / "one.glb", who, named))


@pytest.mark.parametrize("name", CAST)
def test_a_clip_is_the_same_movement_in_every_kind_of_file(tmp_path, name):
    character = person(tmp_path, CAST[name], big_bow=BOW)
    clip, bones = character.clips.named("Big Bow"), character.skeleton
    middle = clip.at(1.0)
    turned = {bones.names[b]: q for b, q in zip(clip.bones, middle.turns, strict=True)}
    assert turned.keys() == set(BOW.turns)
    for bone, quaternions in BOW.turns.items():
        assert np.allclose(to_turns(turned[bone]), to_turns(quaternions[1]), atol=1e-4)
    assert clip.seconds == pytest.approx(2.0)
    # It bows deeper, but does not leave its spot.
    assert middle.shift[1] < -0.1 and np.allclose(middle.shift[[0, 2]], 0, atol=1e-3)


def test_names_are_made_easy_to_write(tmp_path):
    animations = {"Armature|Big_Bow": BOW, "big bow": NOD, "": NOD, "T-Pose": POSE, "Idle.01": IDLE}
    file = write_person(tmp_path / "a.glb", Person(tail=True), animations)
    assert own_moves(file) == ("big bow", "big bow 2", "animation 3")
    clips = load_character(file).clips
    assert clips.names == own_moves(file) and clips.idle.name == "idle 01"


def test_a_file_without_animations_brings_nothing(tmp_path):
    assert list_animations({}) == []
    assert person(tmp_path).clips.idle is None


def channel(way, times, values, path="rotation"):
    numbers = [np.array(times, float)[:, None], np.array(values, float)]
    return _Channel(
        SimpleNamespace(accessor=numbers.__getitem__),
        {"input": 0, "output": 1, "interpolation": way},
        path,
    )


def test_every_way_to_get_from_key_to_key():
    at = np.array([-1.0, 0.5, 1.0, 9.0])
    straight = channel("LINEAR", [0, 1], [[0, 0, 0], [2, 0, 0]], "translation").at(at)
    assert np.allclose(straight[:, 0], [0, 1, 2, 2])
    jumping = channel("STEP", [0, 1], [[0, 0, 0], [2, 0, 0]], "translation").at(at)
    assert np.allclose(jumping[:, 0], [0, 0, 2, 2])
    flat = [[0, 0, 0]]
    curves = [*flat, [0, 0, 0], *flat, *flat, [2, 0, 0], *flat]
    curved = channel("CUBICSPLINE", [0, 1], curves, "translation").at(np.array([0.0, 0.25, 0.5]))
    assert np.allclose(curved[:, 0], [0, 2 * (3 / 16 - 2 / 64), 1])
    alone = channel("LINEAR", [0], [[0, 0, 0, 1]]).at(at)
    assert np.allclose(alone, [STILL] * 4)


def test_turns_survive_being_written_as_four_numbers():
    random = np.random.default_rng(2)
    some = random.normal(size=(200, 4))
    some[:4] = np.eye(4)  # half turns too
    some /= np.linalg.norm(some, axis=1, keepdims=True)
    assert np.allclose(to_turns(to_quaternions(to_turns(some))), to_turns(some), atol=1e-9)
    half = part_way(np.array(STILL), -np.array(about((0, 1, 0), 1.0)), 0.5)
    assert np.allclose(to_turns(half), to_turns(about((0, 1, 0), 0.5)))


def planned(character, script=SCRIPT):
    speech = speech_of(script)
    own = [
        OwnMove(clip.name, clip.seconds, moves_the_legs(clip, character.skeleton))
        for clip in character.clips.moves
    ]
    planner = PerformancePlanner(
        GesturePlanner(3), Blocking(3, roam=2, walk_in=True), moving_camera(3)
    )
    return speech, planner.plan(speech, lead_s=LEAD_S, tail_s=1.0, seed=3, own=own)


def relative(character, performance, bone):
    """How a bone is turned relative to the one it hangs from, on every frame."""
    index = character.skeleton.index[bone]
    turns = performance.bones[..., :3].astype(float)
    return turns[:, character.skeleton.parent[index]].swapaxes(1, 2) @ turns[:, index]


def test_a_tag_plays_it_in_a_video_and_then_the_app_goes_on(tmp_path):
    character = person(tmp_path, big_bow=BOW)
    speech, plan = planned(character)
    [clip] = plan.clips
    assert clip.name == "big bow"
    said = next(word for word in speech.words if word.tag == "big bow")
    assert clip.time == pytest.approx(said.start, abs=1e-3)
    assert not any(clip.time <= move.time <= clip.time + 2 for move in plan.moves)
    assert not any(clip.time - 1 < walk.time < clip.time + 2 for walk in plan.walks[1:])
    done = perform(plan, speech, [], character)
    without = perform(replace(plan, clips=[]), speech, [], character)
    middle = round((clip.time + 1) * FPS)
    arm = relative(character, done, "LeftUpperArm")
    assert np.allclose(arm[middle], to_turns(RAISED), atol=1e-3)
    outside = np.r_[: int(clip.time * FPS), int((clip.time + 2) * FPS) + 2 : len(done)]
    assert np.allclose(done.bones[outside], without.bones[outside], atol=1e-5)
    jaw = done.shape_values[:, list(done.shape_names).index("jawOpen")]
    assert jaw[middle] == pytest.approx(1.0, abs=1e-3)
    assert np.abs(np.diff(arm, axis=0)).max() < 0.35  # it eases in and out


def test_an_idle_plays_all_the_time_while_the_feet_stand(tmp_path):
    character = person(tmp_path, Person(tail=True), idle=IDLE)
    speech, plan = planned(character)
    done = perform(plan, speech, [], character)
    plain = perform(plan, speech, [], replace(character, clips=type(character.clips)()))
    feet = [character.skeleton.index[f"{side}Foot"] for side in ("Left", "Right")]
    assert np.allclose(done.bones[:, feet], plain.bones[:, feet], atol=1e-5)
    more = relative(character, plain, "Chest").swapaxes(1, 2) @ relative(character, done, "Chest")
    bend = np.arcsin(more[:, 2, 1])
    assert np.allclose(bend[FPS :: 2 * FPS], 0.1, atol=0.01)  # the app's own breath has stopped
    assert np.allclose(bend[:: 2 * FPS], 0.0, atol=0.01)
    tail = character.skeleton.names.index("tail_3")
    swing = (done.bones - plain.bones)[:, tail] @ [*character.skeleton.rest[tail], 1]
    assert np.abs(swing).max() > 0.05


def test_cloth_an_idle_leaves_alone_hangs_as_it_always_does(tmp_path):
    character = person(tmp_path, Person(tail=True), idle=NOD)
    speech, plan = planned(character)
    turning = replace(plan, walks=[replace(plan.walks[0], facing=2.0), *plan.walks[1:]])
    done = perform(turning, speech, [], character)
    plain = perform(turning, speech, [], replace(character, clips=type(character.clips)()))
    tail = [character.skeleton.names.index(f"tail_{i}") for i in range(4)]
    assert np.allclose(done.bones[:, tail], plain.bones[:, tail], atol=1e-4)


def test_a_second_clip_takes_over_from_the_first(tmp_path):
    character = person(tmp_path, big_bow=BOW, nod=NOD)
    speech, plan = planned(character)
    first = plan.clips[0].time
    both = replace(plan, clips=[*plan.clips, PlannedClip("nod", first + 1.0)])
    done = perform(both, speech, [], character)
    arm = relative(character, done, "LeftUpperArm")
    assert np.abs(np.diff(arm, axis=0)).max() < 0.35
    after = round((first + 1.0 + BLEND_S) * FPS) + 1
    without = perform(replace(plan, clips=[]), speech, [], character)
    assert np.allclose(arm[after], relative(character, without, "LeftUpperArm")[after], atol=1e-3)


def test_a_plan_that_asks_for_a_missing_clip_says_so(tmp_path):
    character = person(tmp_path)
    speech, plan = planned(character)
    with pytest.raises(ValueError, match="moonwalk"):
        perform(replace(plan, clips=[PlannedClip("moonwalk", 1.0)]), speech, [], character)


def test_plans_made_before_clips_existed_still_open(tmp_path):
    plan = Plan(fps=30, duration=1.0, lead_s=0.0, seed=1, clips=[PlannedClip("nod", 0.5)])
    file = tmp_path / "plan.json"
    plan.save(file)
    assert Plan.load(file) == plan
    old = file.read_text(encoding="utf-8").replace('"clips"', '"old"')
    file.write_text(old.replace(', "old"', "").split(',\n "old"')[0] + "\n}", encoding="utf-8")
    assert Plan.load(file).clips == []


def test_the_file_wins_over_a_move_with_the_same_name(tmp_path):
    character = person(tmp_path, shrug=BOW)
    _, plan = planned(character, "[shrug] Who knows what happens next, my friends.")
    assert [clip.name for clip in plan.clips] == ["shrug"]
    assert not any(move.reason == str(Meaning.TAG) for move in plan.moves)


def test_its_tags_are_known_to_the_script():
    assert (
        unknown_tags("[Big Bow] Hello. [wobbly] You.", more=own_tags(["big bow"]))[0].name
        == "wobbly"
    )
    [tag] = own_tags(["big bow"])
    assert (tag.name, tag.kind, tag.group) == ("big bow", "move", OWN_GROUP)


def test_live_it_plays_when_asked_and_gives_way(tmp_path):
    character = person(tmp_path, Person(tail=True), big_bow=BOW, idle=IDLE)
    performer = LivePerformer(character, FPS)
    arm = character.skeleton.index["LeftUpperArm"]
    up = character.skeleton.parent[arm]

    def act(seconds):
        frames = [performer.act(SILENCE) for _ in range(round(seconds * FPS))]
        turns = np.array([frame.bones[:, :, :3] for frame in frames])
        assert (
            np.abs(np.diff(turns, axis=0)).max() < 0.55
        )  # the app's own quickest fingers need 0.5
        return turns[-1, up].T @ turns[-1, arm], frames[-1]

    assert performer.own_moves == ("big bow",)
    before, _ = act(1.0)
    performer.play("Big Bow")
    during, frame = act(1.0)
    assert np.allclose(during, to_turns(RAISED), atol=1e-3)
    assert frame.shapes["jawOpen"] == pytest.approx(1.0, abs=1e-3)
    performer.play("thumbs up")
    after, _ = act(3.5)
    assert np.allclose(after, before, atol=0.12)
