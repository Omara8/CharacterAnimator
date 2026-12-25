import os
import sys
import threading
from datetime import datetime, timedelta

import pytest

from characteranimator.app import files
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.files import move_to_trash
from characteranimator.app.videos import VideoLibrary


@pytest.fixture
def videos(tmp_path):
    return VideoLibrary(tmp_path / "videos", lambda _: [])


def test_nothing_deleted_yet(videos):
    assert videos.deleted() == []


def test_deleted_videos_are_listed_with_the_time_last_one_first(videos):
    for name in ("one", "two"):
        videos.create(name)
        videos.save_script(name, name)
        os.utime(videos.folder(name), (1, 1))
    first = videos.remove("one")
    long_ago = datetime.now() - timedelta(days=3)
    os.utime(first, (long_ago.timestamp(),) * 2)
    videos.remove("two")
    two, one = videos.deleted()
    assert (two.name, one.name) == ("two", "one")
    assert datetime.now() - two.when < timedelta(minutes=1)
    assert one.when == long_ago


def test_a_restored_video_never_replaces_another(videos):
    videos.create("one")
    videos.save_script("one", "old")
    videos.remove("one")
    videos.create("one")
    videos.save_script("one", "new")
    assert videos.restore("one") == "one 2"
    assert (videos.script("one"), videos.script("one 2")) == ("new", "old")
    assert videos.deleted() == []


@pytest.mark.parametrize("name", ["..", "", "nobody"])
def test_only_deleted_items_can_be_restored(videos, name):
    videos.create("one")
    videos.remove("one")
    with pytest.raises(AppError, match="no longer among"):
        videos.restore(name)


def test_a_restored_character_is_known_by_its_own_name_and_keeps_its_id(tmp_path):
    glb = tmp_path / "ada.glb"
    glb.write_bytes(b"glTF")
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    library.add_model(glb)
    library.rename("ada", "Countess")
    library.remove("ada")
    (deleted,) = library.deleted()
    assert (deleted.id, deleted.name) == ("ada", "Countess")
    assert library.restore("ada") == "Countess"
    assert library.get("ada").name == "Countess"


def test_the_last_one_deleted_comes_back_under_its_own_name(videos):
    for words in ("first", "second"):
        videos.create("clip")
        videos.save_script("clip", words)
        videos.remove("clip")
    assert videos.restore("clip") == "clip"
    assert videos.script("clip") == "second"
    assert [each.name for each in videos.deleted()] == ["clip 2"]


def test_a_file_that_is_open_for_a_moment_does_not_stop_a_move(tmp_path):
    folder = tmp_path / "ada"
    folder.mkdir()
    portrait = (folder / "portrait.png").open("wb")
    closing = threading.Timer(0.2, portrait.close)
    closing.start()
    moved = move_to_trash(folder)
    closing.join()
    assert (moved / "portrait.png").is_file()


@pytest.mark.skipif(sys.platform != "win32", reason="Other systems move an open file")
def test_a_file_that_stays_open_is_explained(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "PATIENCE", 0.05)
    folder = tmp_path / "ada"
    folder.mkdir()
    with (folder / "portrait.png").open("wb"), pytest.raises(AppError, match="Could not move"):
        move_to_trash(folder)
    assert folder.is_dir()
