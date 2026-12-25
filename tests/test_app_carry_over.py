"""Bringing an earlier copy of the app into this one."""

import shutil

import pytest

from characteranimator import places
from characteranimator.app.carry_over import CarryOver
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import videos_dir
from characteranimator.core.tools import EXECUTABLE_SUFFIX


def put(file, content="x"):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")
    return file


def contents(folder):
    return {
        path.relative_to(folder): path.read_bytes() if path.is_file() else None
        for path in folder.rglob("*")
    }


@pytest.fixture(autouse=True)
def nothing_on_path(monkeypatch):
    monkeypatch.setenv("PATH", "")


@pytest.fixture
def old(tmp_path):
    folder = tmp_path / "old"
    put(folder / "puppets" / "ada" / "model.glb")
    put(folder / "puppets" / "ada" / "character.json", '{"name": "Ada L", "author": "Kim"}')
    put(folder / "puppets" / "bob" / "rig.json", "{}")
    put(folder / "puppets" / "bob" / "parts" / "head.png")
    put(folder / "puppets" / ".trash" / "gone" / "model.glb")
    put(folder / "puppets" / "notes" / "readme.txt")
    return folder


@pytest.fixture
def root(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def here(root):
    return SettingsStore(root / "config.yaml")


def settings_of(old, text):
    put(old / "config.yaml", text)


def test_characters_are_copied_and_the_old_folder_stays_the_same(old, root):
    settings_of(old, "puppet: ada\n")
    before = contents(old)
    summary = CarryOver(root).bring(old)
    assert summary.characters == ("Ada L", "bob")
    assert contents(old) == before
    for name in ("ada", "bob"):
        assert contents(root / "puppets" / name) == contents(old / "puppets" / name)
    assert sorted(path.name for path in (root / "puppets").iterdir()) == ["ada", "bob"]


def test_looking_changes_nothing(old, root):
    settings_of(old, "output:\n  fps: 30\n")
    summary = CarryOver(root).look(old)
    assert summary.characters == ("Ada L", "bob")
    assert summary.settings == ("output.fps",)
    assert not root.exists()


def test_a_character_here_is_never_replaced(old, root):
    mine = put(root / "puppets" / "ada" / "model.glb", "mine")
    summary = CarryOver(root).bring(old)
    assert mine.read_text(encoding="utf-8") == "mine"
    assert summary.characters == ("bob",)
    assert summary.characters_here == ("Ada L",)


def test_relative_paths_start_at_the_old_folder(old, root, here):
    program = put(old / "tools" / "ffmpeg.exe")
    sample = put(old / "sounds" / "voice.wav")
    talk = put(old / "sounds" / "talk.wav")
    (old.parent / "films").mkdir()
    (old / "models" / "small").mkdir(parents=True)
    settings_of(
        old,
        "videos_folder: ../films\n"
        "ai_folder: models\n"
        "live_recording: sounds/talk.wav\n"
        "voice:\n  sample: sounds/voice.wav\n  sample_text: hello\n"
        "speech:\n  model: models/small\n"
        "tools:\n  ffmpeg: tools/ffmpeg.exe\n",
    )
    summary = CarryOver(root).bring(old)
    assert here.load() == {
        "videos_folder": str(old.parent / "films"),
        "ai_folder": str(old / "models"),
        "live_recording": str(talk),
        "voice": {"sample": str(sample), "sample_text": "hello"},
        "speech": {"model": str(old / "models" / "small")},
        "tools": {"ffmpeg": str(program)},
    }
    assert summary.videos_folder == old.parent / "films"
    assert summary.ai_folder == old / "models"
    assert summary.programs == ("ffmpeg",)
    assert summary.left_out == ()


def test_the_usual_places_of_the_old_copy_are_named(old, root, here):
    (old / "videos" / "first").mkdir(parents=True)
    (old / "AI Models" / "engine").mkdir(parents=True)
    rhubarb = put(old / "bin" / "rhubarb" / f"rhubarb{EXECUTABLE_SUFFIX}")
    CarryOver(root).bring(old)
    assert here.load() == {
        "videos_folder": str(old / "videos"),
        "ai_folder": str(old / "AI Models"),
        "tools": {"rhubarb": str(rhubarb)},
    }
    assert not (root / "AI Models").exists()


def test_a_packaged_program_finds_the_old_videos(old, root, here, tmp_path, monkeypatch):
    monkeypatch.setattr(places, "IS_PACKAGED", True)
    monkeypatch.setattr("characteranimator.config.system_videos_folder", lambda: tmp_path / "Films")
    (old / "videos" / "first").mkdir(parents=True)
    CarryOver(root).bring(old)
    assert videos_dir(here.load(), root) == old / "videos"


def test_the_name_of_a_speech_model_stays_a_name(old, root, here):
    settings_of(old, "speech:\n  model: large-v3\n")
    CarryOver(root).bring(old)
    assert here.value("speech.model") == "large-v3"


def test_settings_here_win(old, root, here):
    here.save({"output": {"fps": 24}, "export": None})
    settings_of(old, "output:\n  fps: 30\n  width: 1280\nexport:\n  mode: video\n")
    summary = CarryOver(root).bring(old)
    assert here.load() == {"output": {"fps": 24, "width": 1280}, "export": {"mode": "video"}}
    assert summary.settings_here == ("output.fps",)


def test_a_voice_chosen_here_is_not_mixed_with_the_old_one(old, root, here):
    here.save({"voice": {"voice": "calm"}})
    put(old / "voice.wav")
    settings_of(old, "voice:\n  sample: voice.wav\n  sample_text: hello\n  speed: 1.2\n")
    CarryOver(root).bring(old)
    assert here.load() == {"voice": {"voice": "calm", "speed": 1.2}}


def test_videos_models_and_programs_already_here_stay_in_use(old, root, here):
    for folder in (old, root):
        (folder / "videos" / "one").mkdir(parents=True)
        (folder / "AI Models" / "engine").mkdir(parents=True)
        put(folder / "bin" / f"ffmpeg{EXECUTABLE_SUFFIX}")
    summary = CarryOver(root).bring(old)
    assert here.load() == {}
    assert summary.settings_here == ("videos_folder", "ai_folder", "tools.ffmpeg")


def test_what_is_gone_or_wrong_is_left_out_and_named(old, root, here):
    settings_of(
        old,
        "puppet: nobody\nvideos_folder: lost\nlive_recording: lost.wav\n"
        "voice:\n  sample: lost.wav\n  sample_text: hello\n"
        "tools:\n  ffmpeg: lost.exe\noutput:\n  fps: fast\n  width: 1280\n",
    )
    summary = CarryOver(root).bring(old)
    assert here.load() == {"output": {"width": 1280}}
    assert len(summary.left_out) == 6
    assert "The frame rate must be a whole number" in summary.left_out


def test_the_welcome_of_this_copy_is_not_skipped(old, root, here):
    settings_of(old, "first_start_done: true\n")
    CarryOver(root).bring(old)
    assert here.value("first_start_done") is False


def test_a_second_time_finds_nothing_new(old, root):
    settings_of(old, "output:\n  fps: 30\n")
    assert not CarryOver(root).bring(old).is_empty
    again = CarryOver(root).bring(old)
    assert again.is_empty
    assert again.settings_here == ()
    assert again.lines[0] == "There is nothing new to bring over"


def test_a_copy_that_fails_leaves_no_half_character(old, root, monkeypatch):
    def fail(_source, target):
        put(target / "model.glb", "half")
        raise OSError("disk full")

    monkeypatch.setattr(shutil, "copytree", fail)
    with pytest.raises(AppError, match="Could not copy the character"):
        CarryOver(root).bring(old)
    assert list((root / "puppets").iterdir()) == []


def test_other_folders_are_refused(old, root, tmp_path):
    with pytest.raises(AppError, match="not an earlier copy"):
        CarryOver(root).look(tmp_path)
    with pytest.raises(AppError, match="already uses"):
        CarryOver(old).look(old)


def test_unreadable_old_settings_are_explained(old, root):
    settings_of(old, "output:\n  fps: [30\n")
    with pytest.raises(AppError, match="could not be read"):
        CarryOver(root).bring(old)
    assert not root.exists()


def test_the_summary_is_in_plain_words(old, root):
    (old / "videos").mkdir()
    settings_of(old, "output:\n  fps: 30\n")
    assert CarryOver(root).look(old).lines == [
        "Characters: Ada L, bob",
        f"Videos, which stay in {old / 'videos'}",
        "Other settings: 1",
    ]
