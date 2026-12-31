import pytest

from characteranimator.app.layers import Layers
from characteranimator.app.preset_uses import PresetUses
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary
from characteranimator.sound.effects import NORMAL

MINE = "own 1"


def no_status(_folder):
    return []


@pytest.fixture
def settings(tmp_path):
    return SettingsStore(tmp_path / "config.yaml")


@pytest.fixture
def videos(tmp_path):
    return VideoLibrary(tmp_path / "videos", no_status)


@pytest.fixture
def uses(settings, videos):
    return PresetUses(settings, videos)


def speak_with(library, name, preset):
    library.create(name)
    library.set_overrides(name, {"sound": {"preset": preset, "inside": True}})


def test_an_unused_preset_has_no_places(uses, videos):
    speak_with(videos, "clip", "giant")
    assert uses.places(MINE) == []


def test_a_video_is_named_once_however_many_layers_use_it(uses, videos):
    videos.create("two friends")
    layers = Layers(videos.folder("two friends"), no_status)
    for name in ("Robin", "Alex"):
        speak_with(layers, name, MINE)
    assert uses.places(MINE) == ["Video “two friends”"]


def test_a_damaged_video_is_passed_over(uses, videos):
    speak_with(videos, "clip", MINE)
    videos.create("broken")
    (videos.folder("broken") / "video.json").write_text("{", encoding="utf-8")
    assert uses.places(MINE) == ["Video “clip”"]


def test_forgetting_a_preset_leaves_everything_else_as_it_was(uses, videos, settings):
    speak_with(videos, "clip", MINE)
    videos.create("two friends")
    layers = Layers(videos.folder("two friends"), no_status)
    speak_with(layers, "Robin", MINE)
    speak_with(layers, "Alex", "giant")
    settings.change("sound.preset", MINE)
    settings.change("live_preset", MINE)
    keys = [
        {"action": "preset", "value": MINE, "keys": "Ctrl+Alt+1"},
        {"action": "move", "value": MINE, "keys": "Ctrl+Alt+2"},
    ]
    settings.change("hotkeys.sets", {"Streaming": keys})
    assert uses.places(MINE)[-3:] == ["Videos without a preset of their own", "Live", "Hotkeys"]

    uses.forget(MINE)

    assert uses.places(MINE) == []
    assert videos.details("clip").overrides["sound"] == {"preset": NORMAL, "inside": True}
    assert layers.details("Alex").overrides["sound"]["preset"] == "giant"
    assert [key.action for key in settings.effective().hotkeys.in_use] == ["move"]
