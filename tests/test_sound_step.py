"""The sound step: a new preset only runs it and the hand-over, and old videos stay as they are."""

import json
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

from characteranimator.app.stage_status import StageState, StageStatusReader
from characteranimator.app.video_summary import VoicePlace, voice_place
from characteranimator.core.encoder import new_sound_arguments, silent_arguments
from characteranimator.core.manifest import load_manifest
from characteranimator.core.registry import Registry
from characteranimator.core.runner import FAILED, NOT_APPLICABLE, RAN, UP_TO_DATE, Runner
from characteranimator.core.sound_track import has_sound_track
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.pipeline import MANIFESTS
from characteranimator.sound.effects import READY_PRESETS
from characteranimator.stages import finished_sound as step
from characteranimator.stages.common import finished_sound, forget_finished_sound
from characteranimator.stages.exporter import Exporter
from characteranimator.stages.finished_sound import FinishedSound

RATE, LEAD_S = 16000, 0.5
FILMS = {"overlay_filming": "avatar.mov", "puppet_renderer": "avatar.mov"}
KINDS = {"3d": ("model.glb", "character_3d.yaml"), "2d": ("rig.json", "puppet_2d.yaml")}


def film_file(sound=""):
    """As much of a video file as the app looks at, with a word for the sound that is in it."""
    contents = b"vide" + (b"soun" + sound.encode() if sound else b"")
    return b"".join(
        (len(body) + 8).to_bytes(4) + name + body
        for name, body in ((b"ftyp", b"qt  "), (b"mdat", b"pictures"), (b"moov", contents))
    )


def fake_ffmpeg(_program, arguments, _purpose):
    """Writes down which sound went in."""
    inputs = [arguments[at + 1] for at, word in enumerate(arguments) if word == "-i"]
    sound = fingerprint(inputs[1]) if len(inputs) > 1 else ""
    with open(arguments[-1], "wb") as target:
        target.write(film_file(sound))


def fingerprint(sound):
    samples, _ = soundfile.read(sound)
    return f"{np.abs(samples).sum():.3f}"


class Speak(Stage):
    def run(self, context):
        text = (context.video_dir / "script.txt").read_text(encoding="utf-8")
        times = np.arange(RATE // 2) / RATE
        tone = 0.3 * np.sin(2 * np.pi * (100 + len(text)) * times)
        soundfile.write(context.video_dir / "voice.wav", tone, RATE, subtype="PCM_16")
        return StageResult()


class Film(Stage):
    name = "avatar.mov"
    has_voice = False

    def applies(self, context):
        background = context.config.get("performance", {}).get("background", "transparent")
        return self.name == "avatar.mov" or background != "transparent"

    def run(self, context):
        forget_finished_sound(context.video_dir)
        voice = fingerprint(context.video_dir / "voice.wav") if self.has_voice else ""
        (context.video_dir / self.name).write_bytes(film_file(voice))
        return StageResult()


class Scene(Film):
    name = "video.mp4"
    has_voice = True


def writer(names):
    class Write(Stage):
        def run(self, context):
            for name in names:
                plan = {"duration": 0.5, "fps": 10, "lead_s": LEAD_S}
                (context.video_dir / name).write_text(json.dumps(plan), encoding="utf-8")
            return StageResult()

    return Write


@pytest.fixture(params=KINDS)
def world(request, tmp_path, monkeypatch):
    return make_world(request.param, tmp_path, monkeypatch)


def make_world(kind, tmp_path, monkeypatch):
    monkeypatch.setattr(step, "run_ffmpeg", fake_ffmpeg)
    monkeypatch.setattr(step, "find_tool", lambda _context, name: name)
    monkeypatch.setattr(FinishedSound, "requirements", ())
    marker, manifest_file = KINDS[kind]
    character = tmp_path / "ada"
    character.mkdir()
    (character / marker).write_text("{}", encoding="utf-8")
    video = tmp_path / "video"
    video.mkdir()
    (video / "script.txt").write_text("hello", encoding="utf-8")
    manifest = load_manifest(next(f for f in MANIFESTS.values() if f.name == manifest_file))
    registry = Registry()
    ready = {"voice_source": Speak, "finished_sound": FinishedSound, "scene_filming": Scene}
    ready |= dict.fromkeys(FILMS, Film)
    for stage in manifest.stages:
        registry.register(stage.tool, ready.get(stage.tool) or writer(stage.outputs))
    config = {}
    context = StageContext(video, tmp_path, config, {}, character, log=lambda _text: None)

    def make(**wishes):
        report = Runner(manifest, registry, context, pause_for_approval=False).run(**wishes)
        return {outcome.stage: outcome.action for outcome in report.outcomes}

    def choose(preset):
        config["voice_effects"] = READY_PRESETS[preset].effects.model_dump() if preset else None

    return SimpleNamespace(
        video=video,
        config=config,
        make=make,
        choose=choose,
        status=lambda: {
            status.stage: status.state
            for status in StageStatusReader(lambda _: manifest, registry).read(context)
        },
    )


def ran(actions):
    return [stage for stage, action in actions.items() if action == RAN]


def test_a_video_without_a_preset_never_needs_the_step(world):
    assert world.make()["sound"] == NOT_APPLICABLE
    again = world.make()
    assert set(again.values()) <= {UP_TO_DATE, NOT_APPLICABLE}
    assert world.status()["sound"] is StageState.NOT_NEEDED
    assert not (world.video / "sound.wav").exists()


@pytest.mark.parametrize("manifest", MANIFESTS.values(), ids=lambda path: path.stem)
def test_what_the_other_steps_read_is_as_in_videos_that_are_finished(manifest):
    steps = {stage.name: stage for stage in load_manifest(manifest).stages}
    assert steps["export"].inputs == ["avatar.mov", "voice.wav"]
    assert not steps["export"].optional_inputs
    assert not any("sound" in setting for setting in steps["export"].settings)
    assert list(steps)[-2:] == ["sound", "export"]


def test_each_preset_and_none_give_their_own_sound_without_filming(world):
    world.make()
    voice = (world.video / "voice.wav").read_bytes()
    heard = []
    for preset in ("giant", "robot", None):
        world.choose(preset)
        assert world.status()["sound"] in (StageState.WAITING, StageState.OUT_OF_DATE)
        assert ran(world.make()) == ["sound", "export"]
        assert ran(world.make()) == []
        assert world.status()["export"] is StageState.DONE
        heard.append(finished_sound(world.video).read_bytes())
    assert heard[2] == voice == (world.video / "voice.wav").read_bytes()
    assert len(set(heard)) == 3


def test_a_new_film_gets_the_changed_sound_again(world):
    world.choose("giant")
    world.make()
    (world.video / "avatar.mov").unlink()
    assert ran(world.make())[-2:] == ["sound", "export"]
    assert (world.video / "sound.wav").is_file()


def test_new_words_are_changed_too(world):
    world.choose("giant")
    world.make()
    before = finished_sound(world.video).read_bytes()
    (world.video / "script.txt").write_text("something else", encoding="utf-8")
    world.make()
    assert finished_sound(world.video).read_bytes() != before


def test_sound_goes_into_a_see_through_video_and_out_again(world):
    film = world.video / "avatar.mov"
    world.make()
    assert not has_sound_track(film)
    world.config["sound"] = {"inside": True}
    assert ran(world.make()) == ["sound", "export"]
    assert has_sound_track(film) and voice_place(film) is VoicePlace.INSIDE
    world.config["sound"] = {"inside": False}
    assert ran(world.make()) == ["sound", "export"]
    assert not has_sound_track(film)
    assert VoicePlace.BESIDE.file_for(film) == world.video / "sound.wav"


def test_a_finished_scene_changes_its_sound_and_gets_the_voice_back(tmp_path, monkeypatch):
    world = make_world("3d", tmp_path, monkeypatch)
    world.config["performance"] = {"background": "green"}
    world.make()
    scene = world.video / "video.mp4"
    untouched = scene.read_bytes()
    world.choose("monster")
    assert ran(world.make())[0] == "sound"
    assert scene.read_bytes() != untouched
    world.choose(None)
    world.make()
    assert scene.read_bytes() == untouched


def test_going_back_works_after_the_other_kind_of_film_was_made(tmp_path, monkeypatch):
    world = make_world("3d", tmp_path, monkeypatch)
    world.config["performance"] = {"background": "green"}
    world.make()
    untouched = (world.video / "video.mp4").read_bytes()
    world.choose("monster")
    world.make()
    world.config["performance"] = {"background": "transparent"}
    world.choose(None)
    world.make()
    (world.video / "sound.wav").unlink()  # as after filming the see-through one once more
    world.config["performance"] = {"background": "green"}
    world.make()
    assert (world.video / "video.mp4").read_bytes() == untouched


def test_a_failure_leaves_the_film_whole_and_is_tried_again(world, monkeypatch):
    world.make()
    film = world.video / "avatar.mov"
    before = film.read_bytes()
    world.config["sound"] = {"inside": True}

    def fail(_program, arguments, _purpose):
        with open(arguments[-1], "wb") as target:
            target.write(b"half")
        raise StageError("no room left")

    with monkeypatch.context() as patch:
        patch.setattr(step, "run_ffmpeg", fail)
        assert world.make()["sound"] == FAILED
    assert film.read_bytes() == before
    assert not list(world.video.glob("draft-*"))
    assert ran(world.make()) == ["sound", "export"]


def test_what_is_handed_over_has_the_changed_sound(tmp_path):
    for name in ("voice.wav", "sound.wav"):
        soundfile.write(tmp_path / name, np.zeros(RATE), RATE)
        config = {"export": {"mode": "file"}}
        Exporter().run(StageContext(tmp_path, tmp_path, config, {}, log=lambda _text: None))
        assert f"/{name}" in (tmp_path / "timeline.fcpxml").read_text(encoding="utf-8")


def test_the_pictures_are_copied_and_the_voice_starts_after_the_lead(tmp_path):
    film, sound = tmp_path / "video.mp4", tmp_path / "sound.wav"
    scene = new_sound_arguments(film, sound, 2.5, LEAD_S, tmp_path / "draft.mp4")
    assert scene[scene.index("-c:v") + 1] == "copy"
    assert "adelay=500:all=1" in scene[scene.index("-af") + 1]
    assert scene[scene.index("-t") + 1] == "2.500000"
    movie = new_sound_arguments(film, sound, 2.5, 0, tmp_path / "draft.mov")
    assert movie[movie.index("-c:a") + 1] == "pcm_s16le"
    assert "-an" in silent_arguments(film, tmp_path / "draft.mov")


def test_a_sound_track_is_found_in_the_table_of_contents(tmp_path):
    file = tmp_path / "film.mov"
    cases = {
        b"": False,
        b"not a film at all": False,
        film_file(): False,
        film_file("voice"): True,
        film_file("voice")[:-9]: False,
        b"\0\0\0\1mdat" + (20).to_bytes(8) + b"soun" + film_file(): False,
        b"\0\0\0\1mdat" + (20).to_bytes(8) + b"free" + film_file("voice"): True,
    }
    for content, expected in cases.items():
        file.write_bytes(content)
        assert has_sound_track(file) is expected, content
