"""A planned performance becomes a video file: see-through, or a finished scene with sound."""

import json
import shutil
import subprocess
from dataclasses import replace

import numpy as np
import pytest
import soundfile

from characteranimator.config import output_settings
from characteranimator.core.stage import StageContext
from characteranimator.figure import filming
from characteranimator.figure.character import load_character
from characteranimator.figure.performance_file import Performance
from characteranimator.preview import render_preview
from characteranimator.stages import figure_filming
from characteranimator.stages.figure_filming import (
    OverlayExporter,
    OverlayFilming,
    SceneFilming,
)
from people import Person, write_person

FPS, FRAMES, LEAD_S = 24, 24, 0.25
PIECE = 8

pytestmark = [
    pytest.mark.usefixtures("gpu"),
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is not on PATH"),
]


@pytest.fixture
def make_context(tmp_path, monkeypatch):
    monkeypatch.setattr(filming, "PIECE_FRAMES", PIECE)
    folder = tmp_path / "ada"
    folder.mkdir()
    model = write_person(folder / "model.glb", Person())
    bones = len(load_character(model).skeleton)
    video = tmp_path / "video"
    video.mkdir()
    Performance(
        fps=FPS,
        bones=np.tile(np.eye(3, 4, dtype="f4"), (FRAMES, bones, 1, 1)),
        shape_names=np.array(["jawOpen"]),
        shape_values=np.linspace(0, 1, FRAMES)[:, None],
        eye=np.tile([0, 0.9, 4.5], (FRAMES, 1)),
        target=np.tile([0, 0.9, 0], (FRAMES, 1)),
        lens=np.full(FRAMES, 30.0),
        root=np.zeros((FRAMES, 3)),
        feet=np.zeros((FRAMES, 2, 3)),
    ).save(video / "performance.npz")
    plan = {"duration": FRAMES / FPS, "fps": FPS, "lead_s": LEAD_S}
    (video / "acting_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    soundfile.write(video / "voice.wav", np.full(8000, 0.5), 16000)

    def build(background, **hooks):
        config = {
            "output": {"width": 320, "height": 180, "fps": FPS},
            "performance": {"background": background},
            "export": {"mode": "file"},
        }
        return StageContext(video, tmp_path, config, {}, folder, log=lambda _text: None, **hooks)

    return build


def _facts(path):
    command = ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)]
    found = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
    return {stream["codec_type"]: stream for stream in found["streams"]}


def test_the_overlay_is_see_through_and_has_every_frame(make_context):
    seen = []
    context = make_context("transparent", progress=seen.append)
    OverlayFilming().run(context)
    video = _facts(context.video_dir / "avatar.mov")["video"]
    assert video["codec_name"] == "prores"
    assert video["pix_fmt"].startswith("yuva444")
    assert int(video["nb_read_frames"]) == FRAMES
    assert seen and max(seen) <= 1
    assert not (context.video_dir / filming.KEPT_FOLDER).exists()


def test_a_corner_box_leaves_the_rest_of_the_overlay_see_through(make_context):
    context = make_context("transparent")
    context.config["performance"] |= {"corner": "bottom right", "corner_size": 0.5}
    OverlayFilming().run(context)
    command = ["ffmpeg", "-v", "error", "-i", str(context.video_dir / "avatar.mov")]
    command += ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
    raw = subprocess.run(command, check=True, capture_output=True).stdout
    alpha = np.frombuffer(raw, np.uint8).reshape(180, 320, 4)[..., 3]
    assert alpha[90:, 160:].max() > 200
    assert alpha[:90].max() == alpha[:, :150].max() == 0


def test_the_scene_has_every_frame_and_the_voice_after_the_lead(make_context, tmp_path):
    context = make_context("green")
    SceneFilming().run(context)
    facts = _facts(context.video_dir / "video.mp4")
    assert int(facts["video"]["nb_read_frames"]) == FRAMES
    assert facts["video"]["pix_fmt"] == "yuv420p"
    sound = tmp_path / "sound.wav"
    source = str(context.video_dir / "video.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-i", source, str(sound)], check=True)
    samples, rate = soundfile.read(sound)
    loud = np.nonzero(np.abs(samples).reshape(len(samples), -1).max(axis=1) > 0.2)[0]
    assert loud[0] / rate == pytest.approx(LEAD_S, abs=0.03)


@pytest.mark.parametrize(("name", "colour"), [("green", (0, 255, 0)), ("blue", (0, 0, 255))])
def test_the_screen_behind_the_character_is_one_plain_colour(make_context, name, colour):
    context = make_context(name)
    SceneFilming().run(context)
    source = str(context.video_dir / "video.mp4")
    command = ["ffmpeg", "-v", "error", "-i", source, "-frames:v", "1"]
    raw = subprocess.run(
        [*command, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True
    ).stdout
    picture = np.frombuffer(raw, "u1").reshape(180, 320, 3).astype(int)
    assert np.abs(picture[:, :20] - colour).max() <= 6
    assert np.abs(picture[90, 160] - colour).max() > 60  # the character stands in the middle


class Stopped(Exception):
    pass


def _stop():
    raise Stopped


def _pictures(path):
    """One fingerprint per frame, of what a player would show."""
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v", "-f", "framemd5", "-"]
    lines = subprocess.run(command, check=True, capture_output=True, text=True).stdout.splitlines()
    return [line.split(",")[-1].strip() for line in lines if not line.startswith("#")]


def _stop_before_the_end(stage, context, monkeypatch):
    """Everything is drawn, then the user stops while the pieces are being joined."""
    with monkeypatch.context() as patch:
        patch.setattr(figure_filming, "run_ffmpeg", lambda *_: _stop())
        with pytest.raises(Stopped):
            stage.run(context)
    return context.video_dir / filming.KEPT_FOLDER


def test_stopping_at_once_leaves_nothing_behind(make_context):
    context = make_context("transparent", check_stop=_stop)
    with pytest.raises(Stopped):
        OverlayFilming().run(context)
    assert not (context.video_dir / "avatar.mov").exists()
    assert not (context.video_dir / filming.KEPT_FOLDER).exists()


@pytest.mark.parametrize(
    ("stage", "background", "result", "suffix"),
    [
        (OverlayFilming, "transparent", "avatar.mov", ".mov"),
        (SceneFilming, "green", "video.mp4", ".mp4"),
    ],
)
def test_going_on_after_a_stop_gives_the_same_video(
    make_context, monkeypatch, stage, background, result, suffix
):
    context = make_context(background)
    stage().run(context)
    whole = _pictures(context.video_dir / result)
    kept = _stop_before_the_end(stage(), context, monkeypatch)
    (kept / f"0001{suffix}").unlink()
    (kept / f"draft-0001{suffix}").write_bytes(b"half a piece")
    metrics = stage().run(context).metrics
    assert metrics["reused_frames"] == FRAMES - PIECE
    assert _pictures(context.video_dir / result) == whole
    assert len(whole) == FRAMES
    assert not kept.exists()


def test_a_stop_while_a_piece_is_written_waits_for_it_and_drops_it(make_context, monkeypatch):
    monkeypatch.setattr(filming, "PIECE_FRAMES", FRAMES)
    monkeypatch.setattr(filming, "REPORT_EVERY_S", 0.01)
    drawn = []

    def stop_after_the_first_pictures():
        if any(drawn):
            raise Stopped

    context = make_context(
        "transparent", progress=drawn.append, check_stop=stop_after_the_first_pictures
    )
    context.config["output"] |= {"width": 1920, "height": 1080}  # slow enough to be stopped
    with pytest.raises(Stopped):
        OverlayFilming().run(context)
    assert not (context.video_dir / filming.KEPT_FOLDER).exists()


def test_a_changed_look_is_filmed_from_the_start(make_context, monkeypatch):
    context = make_context("green")
    _stop_before_the_end(SceneFilming(), context, monkeypatch)
    context.config["performance"]["background"] = "blue"
    assert SceneFilming().run(context).metrics["reused_frames"] == 0


def test_a_microphone_is_filmed_from_the_start(make_context, monkeypatch):
    context = make_context("green")
    _stop_before_the_end(SceneFilming(), context, monkeypatch)
    context.config["performance"]["microphone"] = True
    assert SceneFilming().run(context).metrics["reused_frames"] == 0


def test_changed_movements_are_filmed_from_the_start(make_context, monkeypatch):
    context = make_context("transparent")
    _stop_before_the_end(OverlayFilming(), context, monkeypatch)
    file = context.video_dir / "performance.npz"
    moved = Performance.load(file)
    moved.shape_values[:] = 0.5
    moved.save(file)
    assert OverlayFilming().run(context).metrics["reused_frames"] == 0


def test_each_background_runs_only_its_own_stages(make_context):
    overlay, scene = make_context("transparent"), make_context("green")
    assert OverlayFilming().applies(overlay) and not OverlayFilming().applies(scene)
    assert SceneFilming().applies(scene) and not SceneFilming().applies(overlay)
    assert OverlayExporter().applies(overlay) and not OverlayExporter().applies(scene)


@pytest.fixture
def preview_context(make_context):
    context = make_context("green")
    (context.video_dir / "acting_plan.json").write_text(
        json.dumps(
            {"fps": FPS, "duration": 1.0, "lead_s": LEAD_S, "seed": 1}
            | {k: [] for k in ("moves", "relaxes", "stances", "walks", "moods", "shots")}
        ),
        encoding="utf-8",
    )
    return context


def test_stopping_a_preview_keeps_the_old_one(preview_context):
    folder = preview_context.video_dir
    (folder / "preview.mp4").write_bytes(b"old")
    context = replace(preview_context, check_stop=_stop)
    with pytest.raises(Stopped):
        render_preview(context, output_settings(context.config))
    assert (folder / "preview.mp4").read_bytes() == b"old"
    assert not (folder / "draft-preview.mp4").exists()


def test_the_preview_is_small_and_has_sound(preview_context):
    context = preview_context
    facts = _facts(render_preview(context, output_settings(context.config)))
    assert facts["video"]["height"] == 540
    assert "audio" in facts
