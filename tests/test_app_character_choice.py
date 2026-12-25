import os
from types import SimpleNamespace

import pytest
from PIL import Image

from characteranimator.app.character_choice import CharacterChoice
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.portraits import Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.videos import VideoLibrary


@pytest.fixture
def world(tmp_path):
    glb = tmp_path / "hero.glb"
    glb.write_bytes(b"glTF")
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    for name in ("ada", "bob"):
        library.add_model(glb, name)
    videos = VideoLibrary(tmp_path / "videos", lambda _: [])
    settings = SettingsStore(tmp_path / "config.yaml")
    busy = set()
    jobs = SimpleNamespace(is_busy_with=busy.__contains__)
    choice = CharacterChoice(library, settings, videos, jobs)
    return SimpleNamespace(library=library, videos=videos, busy=busy, choice=choice)


def test_a_video_without_its_own_character_uses_the_current_one(world):
    world.videos.create("one")
    world.videos.create("two", "bob")
    world.choice.use("ada")
    assert world.choice.videos_using("ada") == ["one"]
    assert world.choice.videos_using("bob") == ["two"]


def test_removing_the_current_character_leaves_none_chosen(world):
    world.choice.use("ada")
    kept = world.choice.remove("ada")
    assert (kept / "model.glb").is_file()
    assert world.choice.current is None


def test_a_character_is_not_removed_while_its_video_is_made(world):
    world.videos.create("two", "bob")
    world.busy.add("two")
    with pytest.raises(AppError, match="is being made"):
        world.choice.remove("bob")
    assert world.library.get("bob")


def test_a_portrait_is_drawn_once_and_again_after_a_change(world):
    drawn = []

    def draw(folder):
        drawn.append(folder)
        return Image.new("RGBA", (4, 4))

    ada, portraits = world.library.get("ada"), Portraits(draw)
    assert portraits.of(ada) == portraits.of(ada)
    assert len(drawn) == 1
    portrait = portraits.of(ada)
    model = ada.folder / "model.glb"
    later = portrait.stat().st_mtime + 10
    os.utime(model, (later, later))
    portraits.of(ada)
    assert len(drawn) == 2
