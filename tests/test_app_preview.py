"""Making a preview runs only what it needs, and an old preview is recognised."""

from threading import Event
from types import SimpleNamespace

import pytest

from characteranimator.app import preview as app_preview
from characteranimator.app.engine import PipelineEngine
from characteranimator.app.job_events import Job, JobRequest, StageProgress, StageStarted
from characteranimator.app.job_hooks import JobHooks
from characteranimator.app.preview import read_preview, steps_before_filming
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageStatusReader
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.videos import VideoLibrary
from characteranimator.core.manifest import load_manifest
from characteranimator.core.registry import Registry
from characteranimator.core.stage import Stage, StageError, StageResult
from characteranimator.pipeline import MANIFESTS
from characteranimator.sound.effects import READY_PRESETS

STEPS = load_manifest(next(iter(MANIFESTS.values())))
FILES = {
    "voice_source": ["voice.wav"],
    "timing_analyzer": ["words.json", "mouth_cues.json"],
    "acting": ["acting_plan.json", "performance.npz"],
}


def writer(names):
    class Write(Stage):
        def run(self, context):
            for name in names:
                (context.video_dir / name).write_text("x", encoding="utf-8")
            return StageResult()

    return Write


class NeverRun(Stage):
    def run(self, _context):
        raise AssertionError("a preview never films")


@pytest.fixture
def world(tmp_path, monkeypatch):
    character = tmp_path / "puppets" / "ada"
    character.mkdir(parents=True)
    (character / "model.glb").write_bytes(b"glTF")
    registry = Registry()
    for step in STEPS.stages:
        names = FILES.get(step.tool)
        registry.register(step.tool, writer(names) if names else NeverRun)
    settings = SettingsStore(tmp_path / "config.yaml")
    settings.change("puppet", "ada")
    contexts = VideoContexts(tmp_path, tmp_path / "puppets", settings)
    status = StageStatusReader(lambda _: STEPS, registry)
    videos = VideoLibrary(tmp_path / "videos", lambda folder: status.read(contexts.build(folder)))
    videos.create("clip")
    videos.save_script("clip", "Hello.")
    engine = PipelineEngine(
        lambda _: STEPS, registry, lambda name: contexts.build(videos.folder(name))
    )

    def draw(context, _size):
        context.progress(1.0)
        (context.video_dir / "preview.mp4").write_bytes(b"film")

    monkeypatch.setattr(app_preview, "render_preview", draw)
    choices = VideoChoices(videos, settings)
    events = []

    def make():
        request = JobRequest("clip", preview=True)
        return engine.run(request, JobHooks(Job(1, request), events.append, Event()))

    return SimpleNamespace(
        videos=videos,
        registry=registry,
        choices=choices,
        events=events,
        make=make,
        preview=lambda: read_preview(videos.get("clip"), choices.settings("clip")),
    )


def test_a_preview_runs_the_early_steps_and_never_films(world):
    assert world.preview().file is None
    assert not world.make().stopped
    started = [event.stage for event in world.events if isinstance(event, StageStarted)]
    assert started == ["voice", "timing", "acting", "preview"]
    assert world.events[-2].stage == "preview" and isinstance(world.events[-2], StageProgress)
    assert world.preview().is_current


@pytest.mark.parametrize(
    "change",
    [
        lambda world: world.videos.save_script("clip", "Goodbye."),
        lambda world: world.choices.change("clip", "performance.background", "green"),
    ],
)
def test_a_change_makes_the_preview_old(world, change):
    world.make()
    change(world)
    assert world.preview().file and not world.preview().is_current
    world.make()
    assert world.preview().is_current


def test_choosing_where_the_video_goes_keeps_the_preview_current(world):
    world.make()
    world.choices.change("clip", "export.mode", "video")
    assert world.preview().is_current


def test_a_voice_preset_is_heard_in_the_preview(world, monkeypatch):
    changed = []
    monkeypatch.setattr(
        app_preview, "change_voice_in", lambda _context, _film, effects: changed.append(effects)
    )
    world.make()
    assert not changed
    world.choices.change("clip", "sound.preset", "giant")
    assert not world.preview().is_current
    world.make()
    assert changed == [READY_PRESETS["giant"].effects]
    assert world.preview().is_current


def test_a_failed_step_ends_the_preview(world):
    def fail(_self, _context):
        raise StageError("no voice")

    world.registry.get("timing_analyzer").run = fail
    assert world.make().outcomes[-1].message == "no voice"
    assert world.preview().file is None


@pytest.mark.parametrize("manifest", MANIFESTS.values(), ids=lambda path: path.stem)
def test_both_kinds_of_character_stop_before_the_drawing(manifest):
    steps = steps_before_filming(load_manifest(manifest)).stages
    assert [step.name for step in steps][:2] == ["voice", "timing"]
    assert len(steps) == 3
    assert not any("avatar.mov" in step.outputs for step in steps)
