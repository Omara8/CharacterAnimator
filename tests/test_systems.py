"""What differs between Windows, macOS and Linux. Each system is only pretended here."""

import subprocess
import sys
from pathlib import Path

import moderngl
import pytest

from characteranimator.ai_folder import AiFolder
from characteranimator.app.errors import AppError
from characteranimator.core import graphics
from characteranimator.doctor import system as system_checks
from characteranimator.export.resolve_places import resolve_places
from characteranimator.programs import make, packaged, program, start


@pytest.mark.parametrize(
    ("system", "python", "packages", "card_libraries"),
    [
        ("win32", "python.exe", "Lib/site-packages", "torch/lib"),
        ("darwin", "bin/python3.11", "lib/python3.11/site-packages", "torch/lib"),
        ("linux", "bin/python3.11", "lib/python3.11/site-packages", "nvidia"),
    ],
)
def test_the_engine_is_laid_out_as_its_python_is(
    monkeypatch, tmp_path, system, python, packages, card_libraries
):
    monkeypatch.setattr(sys, "platform", system)
    folder, engine = AiFolder(tmp_path), tmp_path / "engine"
    assert (folder.engine, folder.python) == (engine, engine / python)
    assert folder.packages == engine / packages
    assert folder.card_libraries == engine / packages / card_libraries


def test_resolve_is_looked_for_where_each_system_keeps_it(monkeypatch):
    monkeypatch.setenv("PROGRAMFILES", "P")
    monkeypatch.setenv("PROGRAMDATA", "D")
    windows = resolve_places("win32")
    folder = Path("P/Blackmagic Design/DaVinci Resolve")
    assert windows.program == folder / "Resolve.exe"
    assert windows.library == folder / "fusionscript.dll"
    assert windows.modules == Path(
        "D/Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules"
    )
    assert str(resolve_places("darwin").library).endswith(
        "/DaVinci Resolve.app/Contents/Libraries/Fusion/fusionscript.so"
    )
    assert str(resolve_places("linux").program) == "/opt/resolve/bin/resolve"


@pytest.mark.parametrize("system", ["darwin", "linux"])
def test_the_windows_program_is_not_made_elsewhere(monkeypatch, tmp_path, system):
    monkeypatch.setattr(sys, "platform", system)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    with pytest.raises(AppError, match="only for Windows"):
        make.make_program()
    assert not list(tmp_path.iterdir())


def test_the_packaged_app_makes_no_program(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(make, "IS_PACKAGED", True)
    with pytest.raises(AppError, match="already a program"):
        make.make_program()


def test_the_packaged_app_is_its_own_program(monkeypatch):
    monkeypatch.setattr(program, "IS_PACKAGED", True)
    assert program.program_path() == Path(sys.executable)


def test_the_packaged_app_does_not_call_itself_python(monkeypatch):
    monkeypatch.setattr(system_checks, "IS_PACKAGED", True)
    result = system_checks.check_python()
    assert (result.found, "part of the app" in result.detail) == ("", True)


def test_the_packaged_app_passes_on_what_it_is_asked(monkeypatch):
    asked = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", ["CharacterAnimator", "live", "quit"])
    monkeypatch.setattr(start, "main", asked.append)
    with pytest.raises(SystemExit) as end:
        packaged.main()
    assert (asked, end.value.code) == ([["live", "quit"]], None)


@pytest.mark.parametrize("before", [None, "/usr/own"])
def test_other_programs_do_not_get_the_libraries_of_the_package(before):
    environment = {"LD_LIBRARY_PATH": "/app/_internal", "HOME": "/home/me"}
    if before:
        environment["LD_LIBRARY_PATH_ORIG"] = before
    packaged.give_back_library_path(environment)
    assert environment.pop("PYINSTALLER_RESET_ENVIRONMENT") == "1"
    assert environment.get("LD_LIBRARY_PATH") == before
    assert "LD_LIBRARY_PATH_ORIG" not in environment


def test_linux_without_an_x_server_draws_through_egl(monkeypatch):
    tried = []

    def create(**wanted):
        tried.append(wanted)
        if "backend" not in wanted:
            raise OSError("no display")
        return "context"

    monkeypatch.setattr(moderngl, "create_standalone_context", create)
    monkeypatch.setattr(sys, "platform", "linux")
    assert graphics.open_graphics() == "context"
    assert tried == [{"require": 330}, {"require": 330, "backend": "egl"}]
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(OSError, match="no display"):
        graphics.open_graphics()


def test_a_card_that_allows_fewer_samples_gets_fewer():
    class Card:
        max_samples = 4

    assert (graphics.samples(Card(), 8), graphics.samples(Card(), 2)) == (4, 2)


def test_the_live_parts_load_without_spout_and_without_windows():
    code = (
        "import sys, subprocess, ctypes, characteranimator.app.errors;"
        "sys.modules['SpoutGL'] = None;"
        "[delattr(subprocess, name) for name in ('DETACHED_PROCESS', 'CREATE_NEW_PROCESS_GROUP',"
        " 'CREATE_BREAKAWAY_FROM_JOB') if hasattr(subprocess, name)];"
        "ctypes.__dict__.pop('WinDLL', None);"
        "real, sys.platform = sys.platform, 'linux';"
        "import characteranimator.service.support as support;"
        "sys.platform = real;"
        "import characteranimator.service.launch, characteranimator.service.broadcast;"
        "import characteranimator.programs.make;"
        "print(support.LIVE_IS_SUPPORTED)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.stdout.strip() == "False", result.stderr
