import json
import subprocess

import numpy as np
import pytest
from PIL import Image

from characteranimator.config import PROJECT_ROOT, OutputSettings
from characteranimator.core.stage import StageContext
from characteranimator.puppet.curves import Curves, rest_curves
from characteranimator.puppet.geometry import framing
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import Rig, load_rig, mouth_levels
from characteranimator.puppet.skeleton import node_matrices
from characteranimator.stages.puppet_renderer import PuppetRendererStage
from synthetic import make_synthetic_bust, make_synthetic_puppet, minimal_rig_dict

SETTINGS = OutputSettings(width=400, height=300)


@pytest.fixture
def puppet(tmp_path):
    return make_synthetic_puppet(tmp_path / "puppet")


@pytest.fixture
def renderer(gpu, puppet):
    drawn = PuppetRenderer(gpu, puppet, load_rig(puppet), SETTINGS)
    yield drawn
    drawn.release()


def frame_image(data, settings=SETTINGS):
    return np.frombuffer(data, dtype=np.uint8).reshape(settings.height, settings.width, 4)


def state(renderer, pose="base", mouth=0.0, **overrides):
    curves = rest_curves(renderer.rig, pose, 60, 1, np.array([mouth]))
    frame = curves.state(0)
    for key, value in overrides.items():
        if key in frame.params or key in renderer.rig.parameters:
            frame.params[key] = value
        else:
            setattr(frame, key, value)
    return frame


def bbox(image):
    ys, xs = np.nonzero(image[:, :, 3])
    return xs.min(), ys.min(), xs.max(), ys.max()


def test_figure_has_the_configured_constant_height_and_anchor(renderer):
    without_cape = set(renderer.rig.nodes) - {renderer.rig.roles["back_layer"]}
    image = frame_image(renderer.render(state(renderer), only_nodes=without_cape))
    left, top, right, bottom = bbox(image)
    character_height, bottom_margin = framing(renderer.rig, SETTINGS)
    assert (bottom - top + 1) == pytest.approx(character_height * SETTINGS.height, abs=2)
    assert bottom + 1 == pytest.approx((1 - bottom_margin) * SETTINGS.height, abs=2)
    assert (left + right) / 2 == pytest.approx(SETTINGS.anchor_x * SETTINGS.width, abs=2)


def test_background_is_fully_transparent(renderer):
    image = frame_image(renderer.render(state(renderer)))
    assert image[0, 0, 3] == 0
    assert image[-1, -1, 3] == 0
    assert image[0, -1, 3] == 0


def test_output_is_straight_alpha_not_premultiplied(renderer):
    head = {renderer.rig.roles["head"]}
    image = frame_image(renderer.render(state(renderer, head_tilt=5.0), only_nodes=head))
    visible = image[image[:, :, 3] > 0]
    edge = visible[visible[:, 3] < 255]
    assert len(edge) > 0
    assert edge[:, 1].min() >= 176
    assert edge[:, 1].max() <= 184


def test_mouth_open_changes_the_face_and_nothing_else(renderer):
    closed = frame_image(renderer.render(state(renderer, mouth=0.0)))
    wide = frame_image(renderer.render(state(renderer, mouth=1.0)))
    changed = np.any(closed != wide, axis=2)
    assert changed.any()
    ys, _ = np.nonzero(changed)
    scale, (_, offset_y) = renderer._scale, renderer._offset
    mouth_top = (20 + 40) * scale + offset_y
    mouth_bottom = (20 + 55) * scale + offset_y
    assert ys.min() >= mouth_top - 2
    assert ys.max() <= mouth_bottom + 2


def test_the_mouth_snaps_to_the_nearest_state_and_is_never_a_blend(renderer):
    closed = frame_image(renderer.render(state(renderer, mouth=0.0)))
    wide = frame_image(renderer.render(state(renderer, mouth=1.0)))
    assert np.array_equal(frame_image(renderer.render(state(renderer, mouth=0.4))), closed)
    assert np.array_equal(frame_image(renderer.render(state(renderer, mouth=0.6))), wide)
    assert np.array_equal(frame_image(renderer.render(state(renderer, mouth=0.5))), closed)


def test_only_one_head_picture_is_drawn_unless_the_expression_is_changing(renderer):
    steady = renderer.draw_list(state(renderer, mouth=0.9))
    heads = [call for call in steady if renderer.rig.sprites[call.first].node == "head"]
    assert [(call.first, call.second, call.mix) for call in heads] == [
        ("head_open", "head_open", 0.0)
    ]


def test_head_tilt_never_changes_the_body_outline(renderer):
    torso = {renderer.rig.roles["torso"]}
    upright = frame_image(renderer.render(state(renderer), only_nodes=torso))
    tilted = frame_image(renderer.render(state(renderer, head_tilt=9.0), only_nodes=torso))
    assert np.array_equal(upright, tilted)


def test_body_height_stays_constant_while_the_figure_moves(renderer):
    torso = {renderer.rig.roles["torso"]}
    heights = []
    for step in range(10):
        frame = state(
            renderer,
            "wave",
            head_tilt=step - 5,
            arm_L_shoulder=step * 8,
            breath=1 + 0.002 * step,
            cape_sway=step * 3,
        )
        _, top, _, bottom = bbox(frame_image(renderer.render(frame, only_nodes=torso)))
        heights.append(bottom - top + 1)
    assert max(heights) - min(heights) <= 0.03 * max(heights)


def test_nothing_leaves_the_canvas(renderer):
    frame = state(renderer, "wave", arm_L_shoulder=90, head_tilt=10)
    image = frame_image(renderer.render(frame))
    assert image[0, :, 3].max() == 0
    assert image[-1, :, 3].max() == 0
    assert image[:, 0, 3].max() == 0
    assert image[:, -1, 3].max() == 0


def test_arm_rotation_moves_the_hand_about_the_shoulder(renderer):
    rest = node_matrices(renderer.rig, {})["hand_L"]
    raised = node_matrices(renderer.rig, {"arm_L_shoulder": 90})["hand_L"]
    wrist = np.array([50.0, 220.0, 1.0])
    shoulder = np.array([50.0, 105.0, 1.0])
    moved = raised @ wrist
    assert np.allclose(rest @ wrist, wrist)
    assert np.linalg.norm(moved[:2] - shoulder[:2]) == pytest.approx(115.0)
    assert moved[0] < shoulder[0] - 100


def test_expression_crossfade_blends_the_two_heads(renderer):
    scale, (offset_x, offset_y) = renderer._scale, renderer._offset
    x, y = int(100 * scale + offset_x), int(30 * scale + offset_y)
    base = frame_image(renderer.render(state(renderer, expression_to="alt", expression_mix=0.0)))
    alt = frame_image(renderer.render(state(renderer, expression_to="alt", expression_mix=1.0)))
    half = frame_image(renderer.render(state(renderer, expression_to="alt", expression_mix=0.5)))
    assert (base[y, x, 0], alt[y, x, 0]) == (60, 220)
    assert 135 <= half[y, x, 0] <= 145


def test_sway_bends_the_cape_more_at_the_bottom_than_the_top(renderer):
    straight = frame_image(renderer.render(state(renderer, cape_sway=0.0)))
    swayed = frame_image(renderer.render(state(renderer, cape_sway=30.0)))
    cape_red = (swayed[:, :, 0] > 150) & (swayed[:, :, 2] < 80)
    cape_red0 = (straight[:, :, 0] > 150) & (straight[:, :, 2] < 80)
    rows = np.nonzero(cape_red.any(axis=1))[0]
    top_shift = np.nonzero(cape_red[rows[2]])[0].mean() - np.nonzero(cape_red0[rows[2]])[0].mean()
    bottom_shift = (
        np.nonzero(cape_red[rows[-3]])[0].mean() - np.nonzero(cape_red0[rows[-3]])[0].mean()
    )
    assert bottom_shift > top_shift + 5


def test_blink_patch_appears_only_when_blinking(renderer):
    open_eyes = frame_image(renderer.render(state(renderer)))
    shut = frame_image(renderer.render(state(renderer, blink=1.0)))
    assert np.any(open_eyes != shut)


def test_parameters_are_clamped_to_their_range(renderer):
    over = node_matrices(renderer.rig, {"arm_L_shoulder": 500})
    limit = node_matrices(renderer.rig, {"arm_L_shoulder": 90})
    assert np.allclose(over["arm_upper_L"], limit["arm_upper_L"])


# --- rig rules ---------------------------------------------------------------------------


def test_minimal_puppet_is_valid():
    Rig.model_validate(minimal_rig_dict())


def test_rig_needs_a_closed_head_and_an_open_state():
    data = minimal_rig_dict()
    data["expressions"]["base"]["heads"] = {"closed": "head_closed"}
    with pytest.raises(ValueError, match="open mouth state"):
        Rig.model_validate(data)


def test_rig_rejects_a_missing_role():
    data = minimal_rig_dict()
    del data["roles"]["torso"]
    with pytest.raises(ValueError, match="'torso'"):
        Rig.model_validate(data)


def test_rig_rejects_a_pose_with_an_unknown_expression():
    data = minimal_rig_dict()
    data["poses"]["base"]["expression"] = "ghost"
    with pytest.raises(ValueError, match="unknown expression"):
        Rig.model_validate(data)


def test_rig_rejects_a_parameter_default_outside_its_range():
    data = minimal_rig_dict()
    data["parameters"] = {"x": {"node": "head", "type": "rotate", "range": [0, 1], "default": 5}}
    with pytest.raises(ValueError, match="outside its range"):
        Rig.model_validate(data)


def test_rig_rejects_sway_on_a_node_without_a_mesh():
    data = minimal_rig_dict()
    data["parameters"] = {"s": {"node": "torso", "type": "sway", "range": [-1, 1]}}
    with pytest.raises(ValueError, match="needs a mesh"):
        Rig.model_validate(data)


def test_rig_rejects_a_sprite_on_an_unknown_node():
    data = minimal_rig_dict()
    data["sprites"]["torso"]["node"] = "nowhere"
    with pytest.raises(ValueError, match="not a node"):
        Rig.model_validate(data)


def test_a_scale_cannot_be_flipped():
    data = minimal_rig_dict()
    data["parameters"] = {
        "s": {"node": "torso", "type": "scale_y", "range": [0.9, 1.1], "default": 1, "flip": True}
    }
    with pytest.raises(ValueError, match="cannot be flipped"):
        Rig.model_validate(data)


def test_a_flipped_parameter_turns_the_other_way(renderer):
    base = renderer.rig.model_dump()
    base["parameters"]["arm_L_shoulder"]["flip"] = True
    flipped = Rig.model_validate(base)
    same = node_matrices(renderer.rig, {"arm_L_shoulder": 30})["arm_upper_L"]
    other = node_matrices(flipped, {"arm_L_shoulder": 30})["arm_upper_L"]
    mirrored = node_matrices(renderer.rig, {"arm_L_shoulder": -30})["arm_upper_L"]
    assert not np.allclose(same, other)
    assert np.allclose(other, mirrored)


def test_rig_rejects_unknown_fields():
    data = minimal_rig_dict()
    data["colour"] = "red"
    with pytest.raises(ValueError, match="colour"):
        Rig.model_validate(data)


def test_mouth_levels_follow_the_documented_defaults():
    assert [v for _, v in mouth_levels(["closed", "open"], {})] == [0.0, 1.0]
    assert [v for _, v in mouth_levels(["closed", "medium", "wide"], {})] == [0.0, 0.5, 1.0]
    four = [v for _, v in mouth_levels(["closed", "small", "medium", "wide"], {})]
    assert four == pytest.approx([0.0, 0.33, 0.66, 1.0], abs=0.01)


def test_mouth_levels_can_be_overridden_by_name():
    levels = mouth_levels(["closed", "medium", "wide"], {"medium": 0.3})
    assert levels == [("closed", 0.0), ("medium", 0.3), ("wide", 1.0)]


# --- the stage, end to end ---------------------------------------------------------------


def test_stage_writes_a_transparent_60fps_prores_4444_video(tmp_path, puppet, gpu):
    video = tmp_path / "video"
    video.mkdir()
    rig = load_rig(puppet)
    frames = 30
    mouth = np.abs(np.sin(np.linspace(0, 6, frames)))
    rest_curves(rig, "base", 60, frames, mouth).save(video / "curves.npz")
    context = StageContext(
        video_dir=video,
        project_root=PROJECT_ROOT,
        config={"output": {"width": 400, "height": 300}},
        tool_paths={},
        puppet_dir=puppet,
        log=lambda _message: None,
    )
    try:
        result = PuppetRendererStage().run(context)
    finally:
        gpu.__enter__()  # the stage made and freed its own context; make the shared one current
    assert result.metrics["frames"] == frames
    probe = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-count_frames",
                "-show_entries",
                "stream=codec_name,profile,pix_fmt,r_frame_rate,nb_read_frames,width,height",
                "-of",
                "json",
                str(video / "avatar.mov"),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )["streams"][0]
    assert probe["codec_name"] == "prores"
    assert probe["profile"] == "4444"
    assert probe["pix_fmt"].startswith("yuva444p")
    assert probe["r_frame_rate"] == "60/1"
    assert int(probe["nb_read_frames"]) == frames
    assert (probe["width"], probe["height"]) == (400, 300)
    decoded = tmp_path / "frame.png"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(video / "avatar.mov"),
            "-frames:v",
            "1",
            "-pix_fmt",
            "rgba",
            str(decoded),
        ],
        check=True,
    )
    image = np.asarray(Image.open(decoded).convert("RGBA"))
    assert image[0, 0, 3] == 0
    assert image[-1, -1, 3] == 0
    assert image[:, :, 3].max() == 255


def test_curves_round_trip(tmp_path, puppet):
    rig = load_rig(puppet)
    original = rest_curves(rig, "wave", 60, 5, np.linspace(0, 1, 5))
    original.save(tmp_path / "c.npz")
    loaded = Curves.load(tmp_path / "c.npz")
    assert loaded.n_frames == 5
    assert loaded.state(3) == original.state(3)
    assert loaded.state(0).hand_L == ("fist", "fist", 0.0)


def test_preview_is_a_small_h264_file_with_the_voice(tmp_path, puppet, gpu):
    import soundfile

    from characteranimator.preview import preview_settings, render_preview

    video = tmp_path / "video"
    video.mkdir()
    frames = 60
    rest_curves(load_rig(puppet), "base", 60, frames, np.zeros(frames)).save(video / "curves.npz")
    soundfile.write(video / "voice.wav", np.zeros(48000, "float32"), 48000)
    context = StageContext(
        video_dir=video,
        project_root=PROJECT_ROOT,
        config={},
        tool_paths={},
        puppet_dir=puppet,
        log=lambda _message: None,
    )
    settings = OutputSettings(width=1920, height=1080)
    try:
        output = render_preview(context, settings)
    finally:
        gpu.__enter__()
    probe = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,width,height",
                "-of",
                "json",
                str(output),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )["streams"]
    codecs = {stream["codec_name"] for stream in probe}
    assert codecs == {"h264", "aac"}
    video_stream = next(s for s in probe if s["codec_name"] == "h264")
    assert (video_stream["width"], video_stream["height"]) == (960, 540)
    assert preview_settings(OutputSettings(width=1280, height=720)).width == 960


# --- a layer can be drawn darker ----------------------------------------------------------


def test_a_tinted_layer_is_drawn_darker_and_nothing_else_changes(gpu, puppet):
    rig = load_rig(puppet).model_dump()
    rig["sprites"]["cape"]["tint"] = 0.5
    (puppet / "rig.json").write_text(json.dumps(rig, default=list), encoding="utf-8")
    dim = PuppetRenderer(gpu, puppet, load_rig(puppet), SETTINGS)
    try:
        dark = frame_image(dim.render(state(dim)))
    finally:
        dim.release()
    plain_rig = load_rig(puppet).model_dump()
    plain_rig["sprites"]["cape"]["tint"] = 1.0
    (puppet / "rig.json").write_text(json.dumps(plain_rig, default=list), encoding="utf-8")
    bright = PuppetRenderer(gpu, puppet, load_rig(puppet), SETTINGS)
    try:
        light = frame_image(bright.render(state(bright)))
    finally:
        bright.release()
    scale, (offset_x, offset_y) = bright._scale, bright._offset
    x, y = int(150 * scale + offset_x), int(150 * scale + offset_y)  # a strip only the cape reaches
    assert light[y, x, 0] == 200
    assert dark[y, x, 0] == 100
    assert dark[y, x, 3] == light[y, x, 3] == 255
    torso_x, torso_y = int(100 * scale + offset_x), int(200 * scale + offset_y)
    assert np.array_equal(dark[torso_y, torso_x], light[torso_y, torso_x])


def test_a_tint_outside_zero_to_one_is_rejected():
    data = minimal_rig_dict()
    data["sprites"]["torso"]["tint"] = 1.5
    with pytest.raises(ValueError, match="tint"):
        Rig.model_validate(data)


# --- an upper-body puppet (cut off at the bottom) ---------------------------------------------


def drawn_box(gpu, folder, settings):
    renderer = PuppetRenderer(gpu, folder, load_rig(folder), settings)
    try:
        return bbox(frame_image(renderer.render(state(renderer)), settings))
    finally:
        renderer.release()


def test_an_upper_body_puppet_fills_the_frame_height_and_sits_on_its_bottom_edge(gpu, tmp_path):
    bust = make_synthetic_bust(tmp_path / "bust")
    _, top, _, bottom = drawn_box(gpu, bust, SETTINGS)
    assert top == 0 and bottom == SETTINGS.height - 1


def test_the_framing_can_be_set_for_any_body(gpu, tmp_path):
    bust = make_synthetic_bust(tmp_path / "bust")
    small = OutputSettings(width=400, height=300, character_height=0.5, bottom_margin=0.1)
    _, top, _, bottom = drawn_box(gpu, bust, small)
    assert bottom - top + 1 == pytest.approx(150, abs=2)
    assert bottom + 1 == pytest.approx(270, abs=2)


def test_a_puppet_without_arms_or_cape_renders_and_blinks_and_talks(gpu, tmp_path):
    bust = make_synthetic_bust(tmp_path / "bust")
    renderer = PuppetRenderer(gpu, bust, load_rig(bust), SETTINGS)
    try:
        closed = frame_image(renderer.render(state(renderer, mouth=0.0)))
        opened = frame_image(renderer.render(state(renderer, mouth=1.0)))
    finally:
        renderer.release()
    assert not np.array_equal(closed, opened)
