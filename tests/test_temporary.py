"""Temporary files go away, also those that a crash left behind."""

import os
import time

import pytest

from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.tidying import tidy
from characteranimator.core import temporary
from characteranimator.core.checkpoint import KEPT, Checkpoint, CheckpointStatus, CheckpointStore

LONG_AGO = time.time() - 2 * temporary.ABANDONED_AFTER_S


@pytest.fixture(autouse=True)
def system_folder(tmp_path, monkeypatch):
    folder = tmp_path / "system"
    folder.mkdir()
    monkeypatch.setattr(temporary, "gettempdir", lambda: str(folder))
    monkeypatch.setattr("tempfile.tempdir", str(folder))
    return folder


def make(path, age=LONG_AGO, is_folder=False):
    if is_folder:
        path.mkdir(parents=True)
        (path / "piece.wav").write_text("sound")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("words")
    os.utime(path, (age, age))
    return path


def test_a_work_folder_goes_with_its_block(system_folder):
    with temporary.work_folder() as folder:
        assert folder.startswith(str(system_folder / temporary.NAME))
    assert not list(system_folder.iterdir())


def test_only_old_leftovers_of_this_app_are_removed(tmp_path, system_folder):
    project = tmp_path / "project"
    gone = [
        make(system_folder / "characteranimator-ab12cd34", is_folder=True),
        make(system_folder / "characteranimator-voice-test.wav"),
        make(project / ".tmp-ab12cd_4.yaml"),
        make(project / "puppets" / ".coming-ab12cd34", is_folder=True),
        make(project / "puppets" / "ada" / ".tmp-ab12cd34.json"),
        make(project / "videos" / "one" / ".tmp-ab12cd34.wav"),
        make(project / "videos" / "one" / "checkpoints" / ".tmp-ab12cd34.json"),
    ]
    stays = [
        make(system_folder / "another-program", is_folder=True),
        make(system_folder / "characteranimator-young123", time.time(), is_folder=True),
        make(project / "puppets" / ".trash" / "old one", is_folder=True),
        make(project / "videos" / "one" / "voice.wav"),
        make(project / "videos" / "one" / ".tmp-notes of the user.txt"),
    ]
    tidy(SettingsStore(project / "config.yaml"), project)
    assert not any(path.exists() for path in gone)
    assert all(path.exists() for path in stays)


def test_a_new_project_without_folders_is_fine(tmp_path):
    tidy(SettingsStore(tmp_path / "config.yaml"), tmp_path)


def test_only_the_last_replaced_checkpoints_are_kept(tmp_path):
    store = CheckpointStore(tmp_path)
    for number in range(KEPT + 5):
        done = CheckpointStatus.COMPLETED
        store.write(Checkpoint("voice", done, {}, {"number": number}))
        store.write(Checkpoint("voice-check", done, {}, {}))
    assert len(list(store.history.glob("voice-[0-9]*.json"))) == KEPT
    assert len(list(store.history.glob("voice-check-*.json"))) == KEPT
    assert store.read("voice").settings == {"number": KEPT + 4}
