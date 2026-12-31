"""CharacterAnimator.exe, made in an environment of its own and really started, without a window."""

import json
import os
import struct
import subprocess
import sys
import venv
from pathlib import Path

import pytest

from characteranimator.app.errors import AppError
from characteranimator.core.processes import NO_WINDOW
from characteranimator.programs import program_path, start
from characteranimator.version import app_version

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="a Windows program")

ROOT = Path(__file__).parents[1]
ICON = ROOT / "installer" / "characteranimator.ico"

# Found before the real package, which it leads on to for everything it does not have itself.
STAND_IN = {
    "__init__.py": f"__path__.append({str(ROOT / 'src' / 'characteranimator')!r})",
    "service/__init__.py": "",
    "service/launch.py": """
import atexit, json, os, sys
from concurrent.futures import ProcessPoolExecutor


def who(_):
    return os.getpid(), sys.executable


def main(arguments):
    if arguments == ["fail"]:
        raise RuntimeError("it broke")
    if arguments == ["refuse"]:
        sys.exit("no such move")
    with ProcessPoolExecutor(2) as pool:
        helpers = list(pool.map(who, range(4)))
    window = any(name.startswith("characteranimator.window") for name in sys.modules)
    print(json.dumps([arguments, sys.argv, os.getpid(), helpers, window]))
    atexit.register(print, "tidied up")
    return 5
""",
}


def run(program: Path, *arguments: str, **environment: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [program, *arguments],
        capture_output=True,
        text=True,
        timeout=60,
        creationflags=NO_WINDOW,
        env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"} | environment,
        check=False,
    )


def make(environment: Path) -> subprocess.CompletedProcess:
    return run(environment / "Scripts/python.exe", "-m", "characteranimator.programs")


def new_environment(folder: Path) -> Path:
    venv.create(folder, with_pip=False)
    packages = folder / "Lib/site-packages"
    (packages / "characteranimator.pth").write_text(str(ROOT / "src"))
    about = packages / "characteranimator-1.2.3.dist-info"
    about.mkdir()
    (about / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: characteranimator\nVersion: 1.2.3"
    )
    return folder


@pytest.fixture(scope="module")
def environment(tmp_path_factory):
    folder = new_environment(tmp_path_factory.mktemp("made here") / "env")
    made = make(folder)
    assert made.returncode == 0, made.stderr
    return folder


@pytest.fixture(scope="module")
def program(environment):
    return environment / "program/CharacterAnimator.exe"


@pytest.fixture
def stand_in(tmp_path):
    for name, code in STAND_IN.items():
        file = tmp_path / "characteranimator" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(code)
    return {"PYTHONPATH": str(tmp_path)}


def test_everything_that_runs_is_the_program_itself(program, stand_in):
    done = run(program, "live", "move", "two words", **stand_in)
    assert done.returncode == 5, done.stderr
    answer, tidied = done.stdout.splitlines()
    arguments, argv, own_id, helpers, window = json.loads(answer)
    assert arguments == ["move", "two words"]
    assert argv == [str(program), "live", "move", "two words"]
    assert {file for _, file in helpers} == {str(program)}
    assert own_id not in {process for process, _ in helpers}
    assert not window
    assert tidied == "tidied up"


def test_what_goes_wrong_reaches_the_one_who_asked(program, stand_in):
    broke = run(program, "live", "fail", **stand_in)
    assert (broke.returncode, "RuntimeError: it broke" in broke.stderr) == (1, True)
    refused = run(program, "live", "refuse", **stand_in)
    assert (refused.returncode, refused.stderr.strip()) == (1, "no such move")


def test_an_unknown_word_is_refused_in_plain_words(program):
    done = run(program, "dance")
    assert done.returncode == start.WRONG_USE
    assert "'dance' is not something CharacterAnimator can do" in done.stderr


def test_the_ordinary_python_beside_it_stays_ordinary(environment):
    ours = "import sys; print('characteranimator.programs' in sys.modules)"
    assert run(environment / "Scripts/python.exe", "-c", ours).stdout.strip() == "False"


def test_windows_shows_our_name_and_icon(program):
    asked = "$words = (Get-Item -LiteralPath $env:PROGRAM).VersionInfo; "
    asked += "$words.FileDescription, $words.ProductName, $words.FileVersion"
    shown = run("powershell.exe", "-NoProfile", "-Command", asked, PROGRAM=str(program))
    assert shown.stdout.split() == ["CharacterAnimator", "CharacterAnimator", app_version()]
    inside, icon = program.read_bytes(), ICON.read_bytes()
    for number in range(struct.unpack_from("<H", icon, 4)[0]):
        size, place = struct.unpack_from("<2I", icon, 14 + 16 * number)
        assert icon[place : place + size] in inside
    assert b"longPathAware" in inside  # Python's own manifest


def test_the_licence_of_python_goes_along(program):
    words = (program.parent / "LICENSE.txt").read_text(encoding="utf-8")
    assert words.startswith("CharacterAnimator.exe is a copy of pythonw.exe from Python")
    assert "PYTHON SOFTWARE FOUNDATION LICENSE" in words


def test_an_old_one_is_replaced_but_never_while_it_runs(environment, program):
    program.write_bytes(b"left by an earlier run")
    assert make(environment).returncode == 0
    before = {file: file.stat().st_mtime_ns for file in program.parent.iterdir()}
    with subprocess.Popen([program, "-c", "input()"], stdin=subprocess.PIPE) as running:
        refused = make(environment)
        running.stdin.close()
    assert refused.returncode == 1
    assert "Nothing was replaced. Close the app" in refused.stderr
    assert {file: file.stat().st_mtime_ns for file in program.parent.iterdir()} == before
    assert not (environment / "program-being-made").exists()


def test_a_start_file_of_something_else_is_left_alone(tmp_path):
    environment = new_environment(tmp_path / "env")
    other = environment / "Lib/site-packages/sitecustomize.py"
    other.write_text("# mine")
    refused = make(environment)
    assert (refused.returncode, "belongs to something else" in refused.stderr) == (1, True)
    assert other.read_text() == "# mine"
    assert not (environment / "program").exists()


def test_the_program_is_found_or_the_way_to_get_it_is_told(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    with pytest.raises(AppError) as told:
        program_path()
    assert "install.cmd" in told.value.fix
    program = tmp_path / "program/CharacterAnimator.exe"
    program.parent.mkdir()
    program.touch()
    assert program_path() == program


def test_without_arguments_the_app_opens(monkeypatch):
    launch = pytest.importorskip("characteranimator.window.launch")
    opened = []
    monkeypatch.setattr(launch, "main", lambda: opened.append(True))
    start.main([])
    assert opened == [True]
