import os

import numpy as np
import pytest
import soundfile

from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageState, StageStatusReader
from characteranimator.app.video_context import VideoContexts
from characteranimator.app.videos import VideoLibrary
from characteranimator.core.manifest import Manifest
from characteranimator.core.registry import Registry
from characteranimator.core.runner import Runner
from characteranimator.core.stage import Stage, StageError, StageResult

LATER = 10  # seconds


class Copy(Stage):
    def run(self, context):
        text = (context.video_dir / "script.txt").read_text(encoding="utf-8")
        if text == "bad":
            raise StageError("The script is bad", "Write another")
        (context.video_dir / "a.txt").write_text("constant", encoding="utf-8")
        return StageResult()


class Finish(Stage):
    def applies(self, context):
        return context.config.get("export", {}).get("mode") != "video"

    def run(self, context):
        (context.video_dir / "b.txt").write_text("done", encoding="utf-8")
        return StageResult()


MANIFEST = Manifest.model_validate(
    {
        "sources": ["script.txt", "recording.wav", "puppet/"],
        "stages": [
            {
                "name": "a",
                "tool": "copy",
                "inputs": ["script.txt"],
                "optional_inputs": ["recording.wav"],
                "outputs": ["a.txt"],
            },
            {
                "name": "b",
                "tool": "finish",
                "inputs": ["a.txt", "puppet/"],
                "outputs": ["b.txt"],
                "settings": ["output.fps"],
                "human_approval_default": True,
            },
        ],
    }
)


class World:
    """A project in a temporary folder, with a two-step pipeline."""

    def __init__(self, root):
        self.root = root
        self.model = root / "puppets" / "vex" / "model.glb"
        self.model.parent.mkdir(parents=True)
        self.model.write_bytes(b"glTF")
        self.settings = SettingsStore(root / "config.yaml")
        self.contexts = VideoContexts(root, root / "puppets", self.settings)
        self.registry = Registry()
        self.registry.register("copy", Copy)
        self.registry.register("finish", Finish)
        status = StageStatusReader(lambda _character: MANIFEST, self.registry)
        self.videos = VideoLibrary(
            root / "videos", lambda folder: status.read(self.contexts.build(folder))
        )

    def make(self, name, *, pause=False):
        context = self.contexts.build(self.videos.folder(name))
        Runner(MANIFEST, self.registry, context, pause_for_approval=pause).run()

    def states(self, name):
        return [status.state for status in self.videos.get(name).stages]

    def reasons(self, name):
        return [status.reason for status in self.videos.get(name).stages]


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def made(world):
    world.videos.create("one", "vex")
    world.videos.save_script("one", "hello")
    world.make("one")
    return world


def record(path, seconds=1.0):
    soundfile.write(path, np.zeros(round(8000 * seconds)), 8000)
    return path


@pytest.fixture
def sound(tmp_path):
    return record(tmp_path / "My voice.WAV")


def touch_later(path):
    later = path.stat().st_mtime + LATER
    os.utime(path, (later, later))


def test_new_video_waits(world):
    video = world.videos.create("Boss: part 1", "vex")
    assert video.name == "Boss part 1"
    assert video.details.character == "vex"
    assert (video.has_script, video.recording) == (False, None)
    assert world.states(video.name) == [StageState.WAITING, StageState.WAITING]


def test_video_folders_made_by_hand_are_listed(world):
    (world.root / "videos" / "old one").mkdir(parents=True)
    assert [video.name for video in world.videos.all()] == ["old one"]


def test_finished_video_is_done(made):
    assert made.states("one") == [StageState.DONE, StageState.DONE]


def test_changed_script_makes_every_step_out_of_date(made):
    made.videos.save_script("one", "hello again")
    touch_later(made.videos.folder("one") / "script.txt")
    assert made.states("one") == [StageState.OUT_OF_DATE] * 2
    assert made.reasons("one") == ["script.txt changed", "an earlier step has to run again"]


def test_touched_but_equal_file_is_not_a_change(made):
    touch_later(made.videos.folder("one") / "script.txt")
    assert made.states("one") == [StageState.DONE, StageState.DONE]


def test_added_recording_is_a_change(made, sound):
    made.videos.set_recording("one", sound)
    assert made.reasons("one")[0] == "recording.wav changed"


def test_changed_character_setting_and_missing_result(made):
    touch_later(made.model)
    assert made.reasons("one") == ["", "the character changed"]
    made.settings.change("output.fps", 30)
    assert made.reasons("one") == ["", "its settings changed"]
    (made.videos.folder("one") / "a.txt").unlink()
    assert made.reasons("one")[0] == "its result is missing"


def test_step_that_is_not_needed(made):
    made.videos.set_overrides("one", {"export": {"mode": "video"}})
    assert made.states("one") == [StageState.DONE, StageState.NOT_NEEDED]


def test_failed_and_waiting_for_approval(world):
    world.videos.create("one", "vex")
    world.videos.save_script("one", "bad")
    world.make("one")
    assert world.states("one") == [StageState.FAILED, StageState.WAITING]
    assert world.reasons("one")[0] == "The script is bad"
    world.videos.save_script("one", "good")
    world.make("one", pause=True)
    assert world.states("one") == [StageState.DONE, StageState.NEEDS_APPROVAL]


def test_damaged_progress_does_not_break_the_list(made):
    checkpoint = made.videos.folder("one") / "checkpoints" / "a.json"
    checkpoint.write_text("{", encoding="utf-8")
    assert made.states("one") == [StageState.FAILED, StageState.OUT_OF_DATE]


def test_damaged_details_and_settings_are_explained(made):
    made.settings.path.write_text("output:\n  fps: fast\n", encoding="utf-8")
    assert "whole number" in made.videos.get("one").problem
    (made.videos.folder("one") / "video.json").write_text("{", encoding="utf-8")
    assert "damaged" in made.videos.get("one").problem


def test_copy_has_the_inputs_but_no_results(made, sound):
    made.videos.set_recording("one", sound)
    made.videos.set_overrides("one", {"output": {"fps": 24}})
    copy = made.videos.duplicate("one")
    assert copy.name == "one 2"
    assert copy.details.overrides == {"output": {"fps": 24}}
    assert copy.recording.read_bytes() == sound.read_bytes()
    assert made.videos.script("one 2") == "hello"
    assert made.states("one 2") == [StageState.WAITING, StageState.WAITING]


def test_rename_and_remove(made):
    made.videos.create("two")
    with pytest.raises(AppError, match="already a video"):
        made.videos.rename("one", "two")
    assert made.videos.rename("one", "ONE").name == "ONE"
    gone = made.videos.remove("ONE")
    assert (gone / "script.txt").is_file()
    assert [video.name for video in made.videos.all()] == ["two"]


def test_script_round_trip(world):
    world.videos.create("one")
    assert world.videos.script("one") == ""
    world.videos.save_script("one", "[base] Héllo\nسلام\n")
    assert world.videos.script("one") == "[base] Héllo\nسلام\n"
    world.videos.save_script("one", "  \n")
    assert not world.videos.get("one").has_script


def test_script_in_another_encoding_is_explained(world):
    folder = world.videos.create("one").folder
    (folder / "script.txt").write_bytes("Héllo".encode("cp1252"))
    with pytest.raises(AppError, match="not saved in a way"):
        world.videos.script("one")


def test_replaced_recording_goes_to_the_trash(world, sound, tmp_path):
    folder = world.videos.create("one").folder
    first = world.videos.set_recording("one", sound)
    assert first.name == "recording.wav"
    assert world.videos.set_recording("one", first) == first
    second = record(tmp_path / "take2.mp3")
    content = sound.read_bytes()
    world.videos.set_recording("one", second)
    assert world.videos.get("one").recording == folder / "recording.mp3"
    assert (folder / ".trash" / "recording.wav").read_bytes() == content
    assert (folder / "recording.mp3").read_bytes() == second.read_bytes()


def test_other_files_are_no_recording(world, tmp_path):
    world.videos.create("one")
    with pytest.raises(AppError, match=r"notes\.txt cannot be used"):
        world.videos.set_recording("one", tmp_path / "notes.txt")


def test_a_broken_recording_is_refused_and_the_old_one_stays(world, sound, tmp_path):
    world.videos.create("one")
    first = world.videos.set_recording("one", sound)
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"no sound")
    for file in (broken, record(tmp_path / "empty.wav", 0)):
        with pytest.raises(AppError, match="no sound in"):
            world.videos.set_recording("one", file)
    assert world.videos.get("one").recording == first


def test_own_settings_and_character_win_over_the_general_ones(world):
    world.settings.save({"puppet": "vex", "output": {"fps": 30, "width": 640}})
    folder = world.videos.create("one").folder
    assert world.contexts.build(folder).puppet_dir.name == "vex"
    world.videos.choose_character("one", "owl")
    world.videos.set_overrides("one", {"output": {"fps": 24}})
    context = world.contexts.build(folder)
    assert context.puppet_dir.name == "owl"
    assert context.config["output"] == {"fps": 24, "width": 640}


def test_wrong_or_general_only_overrides_are_refused(world):
    world.videos.create("one")
    with pytest.raises(AppError, match="The frame rate must be a whole number"):
        world.videos.set_overrides("one", {"output": {"fps": "x"}})
    with pytest.raises(AppError, match="'videos_folder' is not a setting"):
        world.videos.set_overrides("one", {"videos_folder": "x"})
