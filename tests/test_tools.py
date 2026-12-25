import sys

import pytest

from characteranimator.core import tools
from characteranimator.core.tools import (
    EXECUTABLE_SUFFIX,
    ToolPathError,
    first_line,
    locate,
    run_tool,
)


def make_tool(folder, name="sometool"):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + EXECUTABLE_SUFFIX)
    path.write_text("", encoding="utf-8")
    return path


@pytest.fixture
def path_folder(tmp_path, monkeypatch):
    folder = tmp_path / "on_path"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    return folder


def test_config_path_wins_over_everything(tmp_path, path_folder):
    make_tool(path_folder)
    make_tool(tmp_path / "root" / "bin")
    configured = make_tool(tmp_path / "chosen")
    found = locate("sometool", str(configured), tmp_path / "root")
    assert (found.path, found.source) == (configured, "config.yaml")


def test_wrong_config_path_is_reported(tmp_path, path_folder):
    make_tool(path_folder)
    with pytest.raises(ToolPathError, match="no file is there"):
        locate("sometool", str(tmp_path / "nowhere" / "sometool"), tmp_path)


def test_project_bin_wins_over_path(tmp_path, path_folder):
    make_tool(path_folder)
    expected = make_tool(tmp_path / "bin")
    found = locate("sometool", None, tmp_path)
    assert (found.path, found.source) == (expected, "project bin/")


@pytest.mark.usefixtures("path_folder")
def test_project_bin_subfolder_is_searched(tmp_path):
    expected = make_tool(tmp_path / "bin" / "sometool")
    found = locate("sometool", None, tmp_path)
    assert (found.path, found.source) == (expected, "project bin/")


def test_path_is_used_last(tmp_path, path_folder):
    expected = make_tool(path_folder)
    found = locate("sometool", None, tmp_path)
    assert (found.path, found.source) == (expected, "PATH")


@pytest.mark.usefixtures("path_folder")
def test_nothing_found_returns_none(tmp_path):
    assert locate("sometool", None, tmp_path) is None


@pytest.mark.usefixtures("path_folder")
def test_current_directory_is_never_searched(tmp_path, monkeypatch):
    make_tool(tmp_path / "cwd")
    monkeypatch.chdir(tmp_path / "cwd")
    assert locate("sometool", None, tmp_path) is None


def test_run_tool_returns_output():
    output = run_tool(sys.executable, "-c", "print('hello')")
    assert first_line(output) == "hello"


def test_run_tool_returns_none_on_error_exit():
    assert run_tool(sys.executable, "-c", "raise SystemExit(3)") is None


def test_run_tool_returns_none_when_program_cannot_start(tmp_path):
    assert run_tool(tmp_path / "missing.exe") is None


def test_first_line_of_empty_text():
    assert first_line("  \n") == ""


@pytest.mark.usefixtures("path_folder")
def test_the_usual_folders_of_a_system_come_after_path(tmp_path, monkeypatch):
    expected = make_tool(tmp_path / "homebrew")
    monkeypatch.setattr(tools, "USUAL_FOLDERS", (str(tmp_path / "homebrew"),))
    assert locate("sometool", None, tmp_path).path == expected
