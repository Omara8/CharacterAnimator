import json

import numpy as np
import pytest
import soundfile

from characteranimator.config import PROJECT_ROOT, DirectorSettings
from characteranimator.core.stage import StageContext, StageError
from characteranimator.director.build import build_curves
from characteranimator.director.motion import (
    blinks,
    crossfade,
    delayed,
    ease,
    gesture_events,
    pose_changes,
    pose_parameters,
    speech_envelope,
    stressed_words,
    weight_shift,
)
from characteranimator.director.mouth import loudness, mouth_curve, smooth_damp, snap_mouth
from characteranimator.puppet.curves import Curves
from characteranimator.puppet.rig import load_rig
from characteranimator.stages.animation_director import AnimationDirector
from synthetic import make_synthetic_bust, make_synthetic_puppet

FPS = 60
SETTINGS = DirectorSettings()
SAMPLE_RATE = 48000


def words_for(*items):
    """(word, start, end, tag) tuples -> words.json entries."""
    return [{"word": w, "start": s, "end": e, "tag": t} for w, s, e, t in items]


SPEECH = words_for(
    ("Hello", 0.5, 0.9, "base"),
    ("there", 1.0, 1.4, "base"),
    ("friend", 2.0, 2.6, "wave"),
    ("wonderful", 2.7, 3.4, "wave"),
    ("again", 5.0, 5.4, "base"),
)
CUES = [
    {"start": 0.0, "end": 0.5, "value": "X"},
    {"start": 0.5, "end": 0.7, "value": "C"},
    {"start": 0.7, "end": 0.9, "value": "D"},
    {"start": 0.9, "end": 1.0, "value": "X"},
    {"start": 1.0, "end": 1.2, "value": "B"},
    {"start": 1.2, "end": 1.4, "value": "D"},
    {"start": 1.4, "end": 2.0, "value": "X"},
    {"start": 2.0, "end": 2.6, "value": "D"},
    {"start": 2.6, "end": 7.0, "value": "A"},
]


def voice(seconds=7.0):
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return (0.3 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * t))).astype(
        "float32"
    )


@pytest.fixture
def rig(tmp_path):
    return load_rig(make_synthetic_puppet(tmp_path / "puppet"))


@pytest.fixture
def built(rig):
    return build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, SETTINGS)


def test_frame_count_is_exactly_duration_times_fps(built):
    curves, _ = built
    assert curves.n_frames == round(7.0 * FPS)
    assert all(len(values) == curves.n_frames for values in curves.params.values())


def test_the_mouth_only_ever_sits_on_one_of_the_puppets_levels(built):
    curves, _ = built
    allowed = {0.0, 1.0}
    assert set(np.unique(curves.mouth_open).round(4)) <= allowed


def test_no_mouth_picture_flickers_for_less_than_the_minimum_hold(built):
    curves, _ = built
    changes = np.nonzero(np.diff(curves.mouth_open))[0] + 1
    held = np.diff(np.concatenate([[0], changes, [curves.n_frames]]))
    assert held[1:-1].min() >= SETTINGS.mouth_min_hold_frames


def test_mouth_stays_between_closed_and_open(built):
    curves, _ = built
    assert curves.mouth_open.min() >= 0.0
    assert curves.mouth_open.max() <= 1.0


def test_mouth_follows_the_rhubarb_shapes_as_closely_as_the_puppet_allows(built):
    """The synthetic puppet has two mouth states, so compare with the shapes rounded to those,
    read the lead time ahead."""
    curves, _ = built
    times = np.arange(curves.n_frames) / FPS + SETTINGS.mouth_lead_ms / 1000
    starts = np.array([c["start"] for c in CUES])
    index = np.clip(np.searchsorted(starts, times, side="right") - 1, 0, len(CUES) - 1)
    target = np.array([SETTINGS.shape_openness[CUES[i]["value"]] for i in index])
    rounded = np.where(target >= 0.5, 1.0, 0.0)
    assert np.corrcoef(curves.mouth_open, rounded)[0, 1] > 0.8


def test_mouth_is_early_by_the_lead_time():
    voice_loud = np.full(SAMPLE_RATE * 2, 0.3, dtype="float32")
    cues = [{"start": 0.0, "end": 1.0, "value": "X"}, {"start": 1.0, "end": 2.0, "value": "D"}]
    settings = DirectorSettings(mouth_lead_ms=100, mouth_smooth_ms=20, loudness_floor=1.0)
    times, rms = loudness(voice_loud, SAMPLE_RATE)
    curve = mouth_curve(cues, times, rms, 120, FPS, settings)
    first_open = int(np.argmax(curve > 0.5))
    assert first_open / FPS < 1.0


def test_quiet_syllables_open_less():
    quiet = np.concatenate([np.full(SAMPLE_RATE, 0.02), np.full(SAMPLE_RATE, 0.4)]).astype("f4")
    cues = [{"start": 0.0, "end": 2.0, "value": "D"}]
    times, rms = loudness(quiet, SAMPLE_RATE)
    curve = mouth_curve(cues, times, rms, 120, FPS, DirectorSettings())
    assert curve[50] < curve[110]
    assert curve[50] >= 0.7 - 0.05


def test_smooth_damp_does_not_overshoot():
    target = np.concatenate([np.zeros(30), np.ones(60)])
    out = smooth_damp(target, 0.06, 1 / FPS)
    assert out.max() <= 1.0 + 1e-9
    assert out[-1] == pytest.approx(1.0, abs=0.01)


def test_pose_changes_happen_where_the_tag_changes():
    changes = pose_changes(SPEECH, FPS, SETTINGS)
    assert [(c.word, c.pose) for c in changes] == [("friend", "wave"), ("again", "base")]


def test_a_first_word_with_another_tag_is_a_change_from_base():
    words = words_for(("Hi", 0.4, 0.8, "wave"))
    assert pose_changes(words, FPS, SETTINGS)[0].pose == "wave"


def test_gesture_lands_on_the_tagged_word_minus_the_anticipation():
    for change in pose_changes(SPEECH, FPS, SETTINGS):
        early = change.start - change.frame / FPS
        assert 0 <= early <= SETTINGS.anticipation_s + 1 / FPS


def test_pose_parameters_reach_the_target_and_return(rig):
    changes = pose_changes(SPEECH, FPS, SETTINGS)
    tracks = pose_parameters(rig, changes, FPS, 420, SETTINGS)
    shoulder = tracks["arm_L_shoulder"]
    assert shoulder[0] == 0
    assert shoulder[int(4.0 * FPS)] == pytest.approx(30.0)
    assert shoulder[-1] == pytest.approx(0.0)


def test_pose_move_overshoots_a_little_then_settles(rig):
    changes = pose_changes(SPEECH, FPS, SETTINGS)
    shoulder = pose_parameters(rig, changes, FPS, 420, SETTINGS)["arm_L_shoulder"]
    assert 30.0 < shoulder.max() < 36.0


def test_every_parameter_stays_inside_its_range(built, rig):
    curves, _ = built
    for name, values in curves.params.items():
        low, high = rig.parameters[name].range
        assert values.min() >= low - 1e-6 and values.max() <= high + 1e-6


def test_expression_crossfade_takes_six_frames():
    first, second, mix = crossfade(["a", "b"], "a", [(10, "b")], 40, 6)
    assert list(mix[:10]) == [0.0] * 10
    assert mix[10] == pytest.approx(1 / 6) and mix[15] == pytest.approx(1.0)
    assert (first[10:16] == 0).all() and (second[10:16] == 1).all()
    assert (first[16:] == 1).all() and (mix[16:] == 0).all()


def test_a_change_that_interrupts_a_fade_starts_from_the_stronger_side():
    first, second, mix = crossfade(["a", "b", "c"], "a", [(10, "b"), (12, "c")], 40, 6)
    assert (first[12], second[12]) == (0, 2)
    first, second, mix = crossfade(["a", "b", "c"], "a", [(10, "b"), (16, "c")], 40, 6)
    assert (first[16], second[16]) == (1, 2)


def test_the_crossfade_follows_the_pose_change_in_the_curves(built):
    curves, report = built
    frame = report["pose_changes"][0]["frame"]
    assert curves.expression_names[curves.expression_to[frame]] == "alt"
    assert curves.expression_mix[frame + SETTINGS.crossfade_frames - 1] == pytest.approx(1.0)
    assert curves.hand_names[curves.hand_L[1][frame]] == "fist"


def test_hands_the_puppet_does_not_have_are_left_out(built):
    curves, _ = built
    assert curves.hand_R is None


def test_blinks_are_repeatable_and_spaced_two_to_six_seconds():
    changes = []
    a = blinks(changes, 60 * 60, FPS, SETTINGS)
    b = blinks(changes, 60 * 60, FPS, SETTINGS)
    assert np.array_equal(a, b)
    starts = np.nonzero((a[1:] > 0) & (a[:-1] == 0))[0] / FPS
    gaps = np.diff(starts)
    assert gaps.min() >= 1.9 and gaps.max() <= 6.2


def test_a_different_seed_blinks_differently():
    other = DirectorSettings(seed=7)
    assert not np.array_equal(blinks([], 600, FPS, SETTINGS), blinks([], 600, FPS, other))


def test_a_blink_happens_at_every_pose_change(built):
    curves, report = built
    for change in report["pose_changes"]:
        assert curves.blink[change["frame"] : change["frame"] + 8].max() > 0.9


def test_long_words_and_words_before_a_pause_are_stressed():
    assert stressed_words(SPEECH, SETTINGS) == [1, 3]


def test_breathing_moves_the_breath_parameter_within_its_range(built, rig):
    curves, _ = built
    breath = curves.params["breath"]
    assert breath.max() > breath.min()
    assert breath.min() >= rig.parameters["breath"].range[0]


def test_emphasis_nods_the_head_on_a_stressed_word(rig):
    with_nod, _ = build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, SETTINGS)
    without = DirectorSettings(nod_fraction=0.0)
    flat, _ = build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, without)
    difference = with_nod.params["head_y"] - flat.params["head_y"]
    word_window = slice(int(2.7 * FPS), int(2.95 * FPS))
    assert difference[word_window].max() > 0.5
    assert np.abs(difference[: int(0.9 * FPS)]).max() < 0.5


def test_the_cape_stays_inside_its_range(built, rig):
    curves, _ = built
    low, high = rig.parameters["cape_sway"].range
    assert curves.params["cape_sway"].min() >= low
    assert curves.params["cape_sway"].max() <= high


def test_report_lists_every_parameter_with_its_extremes(built):
    _, report = built
    assert set(report["parameters"]) == {
        "head_tilt",
        "head_y",
        "breath",
        "arm_L_shoulder",
        "cape_sway",
    }
    shoulder = report["parameters"]["arm_L_shoulder"]
    assert shoulder["max"] > 30.0
    assert -3.0 < shoulder["min"] <= 0.0
    assert shoulder["max_change_per_frame"] > 0
    assert [c["word"] for c in report["pose_changes"]] == ["friend", "again"]
    assert report["stressed_words"] == ["there", "wonderful"]


def test_curves_are_identical_on_every_run(rig):
    one, _ = build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, SETTINGS)
    two, _ = build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, SETTINGS)
    assert np.array_equal(one.mouth_open, two.mouth_open)
    assert np.array_equal(one.blink, two.blink)
    assert np.array_equal(one.params["head_tilt"], two.params["head_tilt"])


# --- the stage ---------------------------------------------------------------------------


def prepare(tmp_path, script):
    video = tmp_path / "video"
    video.mkdir()
    (video / "script.txt").write_text(script, encoding="utf-8")
    (video / "words.json").write_text(json.dumps(SPEECH), encoding="utf-8")
    (video / "mouth_cues.json").write_text(json.dumps({"mouthCues": CUES}), encoding="utf-8")
    soundfile.write(video / "voice.wav", voice(), SAMPLE_RATE, subtype="PCM_16")
    puppet = make_synthetic_puppet(tmp_path / "puppet")
    return StageContext(
        video_dir=video,
        project_root=PROJECT_ROOT,
        config={},
        tool_paths={},
        puppet_dir=puppet,
        log=lambda _message: None,
    )


def test_stage_writes_curves_and_a_report(tmp_path):
    context = prepare(tmp_path, "Hello there [wave] friend wonderful [base] again")
    result = AnimationDirector().run(context)
    curves = Curves.load(context.video_dir / "curves.npz")
    assert curves.n_frames == 420
    report = json.loads((context.video_dir / "director_report.json").read_text(encoding="utf-8"))
    assert report["frames"] == 420
    assert result.metrics["pose_changes"] == 2


def test_stage_rejects_a_tag_the_puppet_does_not_have(tmp_path):
    context = prepare(tmp_path, "Hello [smirky] there")
    with pytest.raises(StageError, match="unknown pose 'smirky'"):
        AnimationDirector().run(context)


def test_stage_needs_a_puppet(tmp_path):
    context = prepare(tmp_path, "Hello")
    context = StageContext(**{**context.__dict__, "puppet_dir": None})
    with pytest.raises(StageError, match="No puppet"):
        AnimationDirector().run(context)


# --- snapping the mouth to the puppet's levels -------------------------------------------


def test_snap_holds_one_level_until_the_value_is_clearly_past_halfway():
    values = np.array([0.0, 0.4, 0.52, 0.55, 0.65, 0.7, 0.7])
    out = snap_mouth(values, [0.0, 1.0], hysteresis=0.1, min_hold_frames=1)
    assert list(out) == [0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0]


def test_snap_does_not_flicker_when_the_value_hovers_at_the_boundary():
    values = np.array([0.0] + [0.51, 0.49] * 10)
    out = snap_mouth(values, [0.0, 1.0], hysteresis=0.06, min_hold_frames=1)
    assert len(set(out)) == 1


def test_snap_keeps_every_level_for_the_minimum_hold():
    values = np.array([0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0])
    out = snap_mouth(values, [0.0, 1.0], hysteresis=0.0, min_hold_frames=3)
    changes = np.nonzero(np.diff(out))[0] + 1
    assert np.diff(changes).min() >= 3


def test_snap_uses_every_level_of_a_richer_puppet():
    values = np.linspace(0.0, 1.0, 100)
    out = snap_mouth(values, [0.0, 0.33, 0.5, 0.66, 1.0], hysteresis=0.0, min_hold_frames=1)
    assert set(np.unique(out).round(2)) == {0.0, 0.33, 0.5, 0.66, 1.0}


def test_snap_follows_the_value_down_as_well_as_up():
    values = np.array([1.0] * 5 + [0.0] * 5)
    out = snap_mouth(values, [0.0, 1.0], hysteresis=0.06, min_hold_frames=1)
    assert list(out) == [1.0] * 5 + [0.0] * 5


# --- the body is never still ---------------------------------------------------------------

BODY_PARAMETERS = ["head_tilt", "head_y", "arm_L_shoulder", "breath", "cape_sway"]


def body_movement_per_second(curves, seconds):
    total = np.zeros(int(seconds * FPS))
    for name in BODY_PARAMETERS:
        total[1:] += np.abs(np.diff(curves.params[name].astype(float)))[: len(total) - 1]
    return [total[i * FPS : (i + 1) * FPS].sum() for i in range(int(seconds))]


def test_no_second_of_the_video_has_a_still_body(built):
    curves, _ = built
    movement = body_movement_per_second(curves, 7)
    assert min(movement) > 1.0, movement


def test_gestures_alternate_arms_and_keep_their_distance():
    words = words_for(
        ("One", 0.5, 0.9, "base"),
        ("two", 1.0, 1.4, "base"),
        ("wonderful", 3.0, 3.7, "base"),
        ("three", 4.5, 4.9, "base"),
        ("fantastic", 6.5, 7.2, "base"),
    )
    events = gesture_events(words, SETTINGS)
    assert [side for _, side in events] == ["L", "R", "L", "R"][: len(events)]
    times = [time for time, _ in events]
    assert all(b - a >= SETTINGS.gesture_gap_s for a, b in zip(times, times[1:], strict=False))
    assert times[0] == pytest.approx(0.5)


def test_every_gesture_moves_an_arm(built):
    curves, _ = built
    window = curves.params["arm_L_shoulder"][int(0.5 * FPS) : int(1.5 * FPS)]
    assert window.max() - window.min() > 2.0


def test_the_right_arm_trails_the_left_by_the_lag():
    curve = np.array([0.0, 0.0, 1.0, 1.0, 1.0, 1.0])
    assert list(delayed(curve, 2)) == [0.0, 0.0, 0.0, 0.0, 1.0, 1.0]
    assert list(delayed(curve, 0)) == list(curve)


def test_pose_moves_start_gently_and_overshoot_only_slightly():
    progress = np.linspace(0, 1, 400)
    curve = ease(progress)
    assert curve.max() <= 1.04
    assert curve.min() >= -0.04
    assert curve[0] == pytest.approx(0.0)
    assert curve[-1] == pytest.approx(1.0)
    speed = np.abs(np.diff(curve))
    assert speed[:10].max() < 0.5 * speed.max()
    assert speed[-10:].max() < 0.5 * speed.max()


def test_weight_shift_wanders_smoothly_inside_its_range():
    rng = np.random.default_rng(1)
    times = np.arange(60 * 20) / 60
    shift = weight_shift(times, 60, rng, SETTINGS)
    assert np.abs(shift).max() <= 1.0 + 1e-9
    assert np.abs(np.diff(shift)).max() < 0.05
    assert shift.max() - shift.min() > 0.5


def test_speech_envelope_is_zero_in_silence_and_rises_with_the_voice():
    sample_rate = 48000
    quiet = np.zeros(sample_rate)
    loud = np.full(sample_rate, 0.4, dtype="float32")
    times, rms = loudness(np.concatenate([quiet, loud]), sample_rate)
    envelope = speech_envelope(times, rms, 120, FPS)
    assert envelope[:40].max() < 0.05
    assert envelope[80:].min() > 0.9
    assert speech_envelope(times, np.zeros_like(rms), 120, FPS).max() == 0


# --- how much of the body is given life ------------------------------------------------------

STILL_BODY = {"head_motion": 0, "torso_motion": 0, "arm_motion": 0, "cape_motion": 0}


def build_with(rig, **changes):
    settings = SETTINGS.model_copy(update=changes)
    return build_curves(rig, SPEECH, CUES, voice(), SAMPLE_RATE, FPS, settings)[0]


def test_a_part_with_its_motion_at_zero_stays_exactly_where_it_rests(rig):
    plain = words_for(("Hello", 0.5, 0.9, "base"), ("wonderful", 1.0, 1.8, "base"))
    settings = SETTINGS.model_copy(update=STILL_BODY)
    curves, _ = build_curves(rig, plain, CUES, voice(), SAMPLE_RATE, FPS, settings)
    for name in BODY_PARAMETERS:
        rest = rig.parameters[name].default
        assert np.allclose(curves.params[name], rest), name


def test_turning_one_motion_off_leaves_the_others_alive(rig):
    curves = build_with(rig, head_motion=0)
    assert np.ptp(curves.params["head_y"]) == 0
    assert np.ptp(curves.params["breath"]) > 0
    assert np.ptp(curves.params["arm_L_shoulder"]) > 0


def test_a_motion_above_one_exaggerates_it(rig):
    normal = build_with(rig)
    more = build_with(rig, head_motion=2.0)
    assert np.ptp(more.params["head_y"]) > np.ptp(normal.params["head_y"])


def test_a_negative_motion_is_rejected():
    with pytest.raises(ValueError, match="head_motion"):
        DirectorSettings(head_motion=-1)


def test_an_upper_body_puppet_with_only_the_face_moving_has_a_still_body(tmp_path):
    bust = load_rig(make_synthetic_bust(tmp_path / "bust"))
    plain = words_for(("Hello", 0.5, 0.9, "base"), ("wonderful", 1.0, 1.8, "base"))
    settings = SETTINGS.model_copy(update={"head_motion": 0, "torso_motion": 0})
    curves, _ = build_curves(bust, plain, CUES, voice(), SAMPLE_RATE, FPS, settings)
    for name in ("head_tilt", "head_y", "breath"):
        assert np.ptp(curves.params[name]) == 0, name
    assert np.ptp(curves.mouth_open) > 0
    assert curves.blink.max() > 0
