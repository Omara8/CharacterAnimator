"""The body carries out a plan within what bodies can do, on every kind of character."""

import json

import numpy as np
import pytest
import soundfile

from cameras import moving_camera
from characteranimator.core.stage import StageContext
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import Performance
from characteranimator.performance.bake import perform
from characteranimator.performance.blocking import Blocking
from characteranimator.performance.choosing import GesturePlanner
from characteranimator.performance.choreography import _kept_apart
from characteranimator.performance.face_shapes import can_talk, fit_to_model
from characteranimator.performance.planner import PerformancePlanner
from characteranimator.performance.speech import Word, read_speech
from characteranimator.stages.acting import Acting
from people import CAST, write_person

FPS = 30
RATE = 16000
TEXT = "Hello everyone. Prices went up by fifty percent! Do you think that is fair? I do not."
CUES = [
    {"start": round(i * 0.12, 2), "end": round(i * 0.12 + 0.12, 2), "value": "XABCDEFGH"[i % 9]}
    for i in range(70)
]


def _words():
    return [Word(text, 0.4 + i * 0.42, 0.75 + i * 0.42, "") for i, text in enumerate(TEXT.split())]


def _voice(seconds):
    time = np.arange(int(seconds * RATE)) / RATE
    return (0.3 * np.sin(2 * np.pi * 180 * time) * (np.sin(2 * np.pi * 1.2 * time) > 0)).astype(
        "f4"
    )


@pytest.fixture(scope="module")
def performances(tmp_path_factory):
    folder = tmp_path_factory.mktemp("cast")
    speech = read_speech(_words(), _voice(8.4), RATE, FPS, 2.0)
    planner = PerformancePlanner(
        GesturePlanner(3), Blocking(3, roam=1, walk_in=True), moving_camera(3)
    )
    plan = planner.plan(speech, lead_s=2.0, tail_s=0.5, seed=3)
    result = {}
    for name, who in CAST.items():
        character = load_character(write_person(folder / f"{name}.glb", who))
        result[name] = character, perform(plan, speech, CUES, character)
    return result


def _joints(character, performance):
    rest = np.hstack([character.skeleton.rest, np.ones((len(character.skeleton), 1))])
    return np.einsum("fbij,bj->fbi", performance.bones.astype(float), rest)


@pytest.mark.parametrize("name", CAST)
def test_limbs_keep_their_length_and_nothing_breaks(performances, name):
    character, performance = performances[name]
    places, index = _joints(character, performance), character.skeleton.index
    assert np.isfinite(performance.bones).all()
    for side in ("Left", "Right"):
        for start, end in (
            ("UpperArm", "LowerArm"),
            ("LowerArm", "Hand"),
            ("UpperLeg", "LowerLeg"),
        ):
            a, b = index[side + start], index[side + end]
            now = np.linalg.norm(places[:, a] - places[:, b], axis=1)
            rest = np.linalg.norm(character.skeleton.rest[a] - character.skeleton.rest[b])
            assert np.allclose(now, rest, atol=1e-3)


@pytest.mark.parametrize("name", CAST)
def test_feet_stay_on_the_ground_and_do_not_slide(performances, name):
    character, performance = performances[name]
    index = character.skeleton.index["LeftFoot"]
    foot = _joints(character, performance)[:, index]
    ankle = character.skeleton.rest[index][1]
    assert foot[:, 1].min() > ankle - 0.02
    standing = performance.feet[:, 0, 1] == 0
    still = standing[1:] & standing[:-1]
    planted = np.linalg.norm(np.diff(performance.feet[:, 0], axis=0), axis=1)[still]
    assert planted.max() < 1e-6


@pytest.mark.parametrize("name", CAST)
def test_no_limb_jumps_from_one_frame_to_the_next(performances, name):
    character, performance = performances[name]
    places = _joints(character, performance)
    hand = places[:, character.skeleton.index["RightHand"]]
    speed = np.linalg.norm(np.diff(hand, axis=0), axis=1) * FPS
    assert speed.max() < 6  # metres per second


def test_the_mouth_moves_with_whatever_the_model_has(performances):
    expected = {"grown-up": "jawOpen", "cartoon": "aa", "centimetres": "viseme_aa"}
    for name, shape in expected.items():
        _, performance = performances[name]
        column = list(performance.shape_names).index(shape)
        assert np.ptp(performance.shape_values[:, column]) > 0.1
    character, performance = performances["wide"]
    jaw, head = (character.skeleton.index[bone] for bone in ("Jaw", "Head"))
    turned = np.abs(performance.bones[:, jaw, :, :3] - performance.bones[:, head, :, :3])
    assert turned.max() > 0.05


def test_loose_parts_swing(performances):
    character, performance = performances["wide"]
    tail, hips = character.skeleton.chains[0][-1], character.skeleton.index["Hips"]
    difference = np.abs(performance.bones[:, tail, :, :3] - performance.bones[:, hips, :, :3])
    assert difference.max() > 0.02


def test_shapes_the_model_lacks_are_left_out():
    curves = {"mouth_D": np.ones(2), "cheekPuff": np.ones(2)}
    assert fit_to_model(curves, {"vrc.v_aa"}).keys() == {"vrc.v_aa"}
    assert fit_to_model(curves, {"mouth_D"}).keys() == {"mouth_D"}
    assert fit_to_model(curves, {"hat"}) == {}
    assert not can_talk({"eyeBlink_L"})


def test_the_stage_writes_a_plan_and_a_performance_as_long_as_the_voice(tmp_path):
    character = tmp_path / "puppets" / "ada"
    character.mkdir(parents=True)
    write_person(character / "model.glb", CAST["grown-up"])
    video = tmp_path / "video"
    video.mkdir()
    words = [{"word": w.text, "start": w.start, "end": w.end, "tag": ""} for w in _words()]
    (video / "words.json").write_text(json.dumps(words), encoding="utf-8")
    (video / "mouth_cues.json").write_text(json.dumps({"mouthCues": CUES}), encoding="utf-8")
    soundfile.write(video / "voice.wav", _voice(8.4), RATE)
    config = {"output": {"fps": FPS}, "performance": {"looks_at": "screen", "camera_angle": 40}}
    Acting().run(StageContext(video, tmp_path, config, {}, character, log=lambda _text: None))
    performance = Performance.load(video / "performance.npz")
    assert len(performance) == round(8.4 * FPS)
    assert (video / "acting_plan.json").is_file()


def test_hands_that_cross_pass_over_and_under():
    path = np.linspace(-0.3, 0.3, 200)
    hands = {side: np.zeros((200, 18)) for side in (1, -1)}
    for hand in hands.values():
        hand[:, 0], hand[:, 1], hand[:, 2] = path, -0.3, 0.3
    apart = _kept_apart(hands)
    left, right = (apart[side][:, :3] for side in (1, -1))
    gap = np.linalg.norm(left - right * [-1, 1, 1], axis=1)
    assert gap.min() > 0.1
    assert np.abs(np.diff(left[:, 1])).max() < 0.01  # and nothing jumps


def test_the_stage_goes_to_the_cameras_a_script_names(tmp_path):
    video, character = tmp_path / "video", tmp_path / "character"
    video.mkdir()
    character.mkdir()
    write_person(character / "model.glb", CAST["plain"])
    named = ["", "", "left", "left", "left", "left", "left", "left", *["desk"] * 9]
    words = [
        {"word": word.text, "start": word.start, "end": word.end, "tag": "", "camera": camera}
        for word, camera in zip(_words(), named, strict=True)
    ]
    (video / "words.json").write_text(json.dumps(words), encoding="utf-8")
    (video / "mouth_cues.json").write_text(json.dumps({"mouthCues": CUES}), encoding="utf-8")
    (video / "script.txt").write_text("[camera desk] Hello [camera moon] there", encoding="utf-8")
    soundfile.write(video / "voice.wav", _voice(8.4), RATE)
    config = {"output": {"fps": FPS}, "cameras": {"desk": {"camera_angle": -60}}}
    context = StageContext(video, tmp_path, config, {}, character, log=lambda _text: None)
    result = Acting().run(context)
    assert len(result.warnings) == 1 and "[camera moon]" in result.warnings[0]
    shots = json.loads((video / "acting_plan.json").read_text(encoding="utf-8"))["shots"]
    angles = [np.degrees(np.arctan2(shot["eye_from"][0], shot["eye_from"][2])) for shot in shots]
    assert angles == pytest.approx([0, 35, -60], abs=0.5)
