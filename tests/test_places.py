"""Where the user's files go: from the source folder, and as a packaged program."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from characteranimator import places, system_folders
from characteranimator.app.data_folder import ready_characters_folder
from characteranimator.app.errors import AppError
from characteranimator.app.services import build_characters
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import CONFIG_FILE, PROJECT_ROOT, videos_dir
from characteranimator.pipeline import MANIFESTS
from characteranimator.system_folders import system_videos_folder

AS_PACKAGED = """
import json, sys
sys.frozen, sys._MEIPASS = True, sys.argv[1]
from characteranimator import config, pipeline
found = [config.PROJECT_ROOT, config.CONFIG_FILE, *pipeline.MANIFESTS.values()]
print(json.dumps([str(path) for path in found]))
"""


@pytest.fixture
def packaged(tmp_path, monkeypatch):
    """The user's own videos folder, as a packaged program sees it."""
    films = tmp_path / "Films"
    monkeypatch.setattr(places, "IS_PACKAGED", True)
    monkeypatch.setattr("characteranimator.config.system_videos_folder", lambda: films)
    return films


@pytest.fixture
def linux(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_VIDEOS_DIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    (tmp_path / ".config").mkdir()
    return tmp_path


def test_from_source_everything_is_in_the_project():
    root = Path(__file__).resolve().parents[1]
    assert root == PROJECT_ROOT
    assert root / "config.yaml" == CONFIG_FILE
    assert {file.parent for file in MANIFESTS.values()} == {root / "pipeline_defs"}


def test_a_packaged_program_keeps_its_own_files_and_the_users_apart(tmp_path):
    program, home = tmp_path / "program", tmp_path / "home"
    homes = dict.fromkeys(("LOCALAPPDATA", "XDG_DATA_HOME", "HOME", "USERPROFILE"), str(home))
    result = subprocess.run(
        [sys.executable, "-c", AS_PACKAGED, str(program)],
        capture_output=True,
        text=True,
        check=True,
        env=os.environ | homes,
    )
    root, config, *manifests = [Path(each) for each in json.loads(result.stdout)]
    assert root.is_relative_to(home)
    assert root.name == "CharacterAnimator"
    assert config == root / "config.yaml"
    assert {file.parent for file in manifests} == {program / "pipeline_defs"}


def test_videos_are_in_the_project_when_run_from_source(tmp_path):
    assert videos_dir({}, tmp_path) == tmp_path / "videos"


def test_a_packaged_program_puts_videos_among_the_users_own(tmp_path, packaged):
    assert videos_dir({}, tmp_path) == packaged / "CharacterAnimator"


@pytest.mark.usefixtures("packaged")
def test_the_chosen_videos_folder_always_wins(tmp_path):
    assert videos_dir({"videos_folder": str(tmp_path / "mine")}, tmp_path) == tmp_path / "mine"
    assert videos_dir({"videos_folder": "mine"}, tmp_path) == tmp_path / "mine"


def test_the_videos_folder_of_a_mac(tmp_path):
    assert system_videos_folder("darwin", tmp_path) == tmp_path / "Movies"


@pytest.mark.skipif(sys.platform != "win32", reason="asks Windows")
def test_windows_knows_its_videos_folder():
    assert system_videos_folder("win32").is_absolute()


def test_windows_without_an_answer_uses_the_usual_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(system_folders, "_windows_videos", lambda: None)
    assert system_videos_folder("win32", tmp_path) == tmp_path / "Videos"


@pytest.mark.parametrize(
    ("line", "folder"),
    [
        ('XDG_VIDEOS_DIR="$HOME/Vidéos"', "Vidéos"),
        ('XDG_MUSIC_DIR="$HOME/Music"', "Videos"),
        ('XDG_VIDEOS_DIR="$HOME/"', "Videos"),  # how a system says that there is none
        ('#XDG_VIDEOS_DIR="$HOME/Old"', "Videos"),
    ],
)
def test_linux_names_its_videos_folder_in_a_file(linux, line, folder):
    (linux / ".config" / "user-dirs.dirs").write_text(f"# folders\n{line}\n", encoding="utf-8")
    assert system_videos_folder("linux", linux) == linux / folder


def test_linux_without_that_file_uses_videos(linux):
    assert system_videos_folder("linux", linux) == linux / "Videos"


def test_the_linux_variable_comes_first(linux, monkeypatch):
    monkeypatch.setenv("XDG_VIDEOS_DIR", str(linux / "films"))
    assert system_videos_folder("linux", linux) == linux / "films"


def test_the_data_folder_is_made_when_first_needed(tmp_path):
    root = tmp_path / "new" / "CharacterAnimator"
    characters = build_characters(root, SettingsStore(root / "config.yaml"), lambda _file: [])
    assert (root / "puppets").is_dir()
    assert characters.all() == []


def test_a_data_folder_that_cannot_be_made_is_explained(tmp_path):
    (tmp_path / "file").touch()
    with pytest.raises(AppError, match="Could not make the folder"):
        ready_characters_folder(tmp_path / "file")
