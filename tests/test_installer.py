"""The Windows setup scripts, tried on a small stand-in project without the internet."""

import os
import re
import shutil
import subprocess
import sys
import tomllib
from contextlib import suppress
from pathlib import Path

import pytest

from characteranimator.core.processes import NO_WINDOW

if sys.platform == "win32":
    import winreg

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows setup scripts")

ROOT = Path(__file__).parents[1]
INSTALLER = ROOT / "installer"

PYPROJECT = """
[project]
name = "characteranimator"
version = "0.0.1"
requires-python = ">=3.13"

[build-system]
requires = []
build-backend = "stand_in"
backend-path = ["."]
"""

# Builds without downloading a build tool, which the real project needs. Like the real one, it only
# points at the source code.
BUILDER = (
    f"""
SOURCE = {str(ROOT / "src")!r}
"""
    + """
import zipfile
from pathlib import Path

INFO = "characteranimator-0.0.1.dist-info"
FILES = {
    "characteranimator.pth": SOURCE,
    f"{INFO}/METADATA": "Metadata-Version: 2.1\\nName: characteranimator\\nVersion: 0.0.1\\n"
    "Provides-Extra: window\\n",
    f"{INFO}/WHEEL": "Wheel-Version: 1.0\\nRoot-Is-Purelib: true\\nTag: py3-none-any\\n",
}


def build_editable(folder, config_settings=None, metadata_directory=None):
    name = "characteranimator-0.0.1-py3-none-any.whl"
    record = "".join(f"{file},,\\n" for file in [*FILES, f"{INFO}/RECORD"])
    with zipfile.ZipFile(Path(folder) / name, "w") as wheel:
        for file, words in {**FILES, f"{INFO}/RECORD": record}.items():
            wheel.writestr(file, words)
    return name
"""
)


NO_LEFTOVERS = {"PYTHONDONTWRITEBYTECODE": "1"}


def run(script: str, *arguments: str, **environment: str) -> tuple[int, str]:
    process = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]
        + ["-File", str(INSTALLER / script), *arguments],
        capture_output=True,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        creationflags=NO_WINDOW,
        env=os.environ | {"PIP_NO_INDEX": "1"} | NO_LEFTOVERS | environment,
        check=False,
    )
    return process.returncode, process.stdout + process.stderr


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "my project"
    folder.mkdir()
    (folder / "pyproject.toml").write_text(PYPROJECT)
    (folder / "stand_in.py").write_text(BUILDER)
    for personal in ("videos/clip/script.txt", "puppets/ada/model.glb", "config.yaml"):
        (folder / personal).parent.mkdir(parents=True, exist_ok=True)
        (folder / personal).write_text("mine")
    return folder


@pytest.fixture
def places(project):
    """Arguments that keep every change inside the scratch folder."""
    shortcuts = project.parent / "shortcuts"
    shortcuts.mkdir()
    return ["-Project", str(project), "-ShortcutFolders", str(shortcuts)]


@pytest.fixture
def start_key():
    """A list of its own of what Windows starts, which is not there yet."""
    name = rf"Software\CharacterAnimator test {os.getpid()}"
    yield name
    with suppress(FileNotFoundError):
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, name)


def files_in(folder: Path) -> set[Path]:
    return {file for file in folder.rglob("*") if file.is_file()}


def test_a_trial_says_what_would_happen_and_changes_nothing(project, places):
    before = files_in(project.parent)
    code, words = run("install.ps1", *places, "-DryRun")
    assert code == 0, words
    assert "230 MB" in words
    assert "No voice, speech or 3D model is downloaded" in words
    assert files_in(project.parent) == before


def test_install_twice_then_remove_keeps_everything_personal(project, places, start_key):
    before = files_in(project.parent)
    shortcut = project.parent / "shortcuts" / "CharacterAnimator.lnk"
    code, words = run("install.ps1", *places, "-Yes")
    assert code == 0, words
    program = project / ".venv/program/CharacterAnimator.exe"
    assert program.is_file()
    assert [file.name for file in shortcut.parent.iterdir()] == ["CharacterAnimator.lnk"]
    inside = shortcut.read_bytes()
    words_inside = "".join(inside[at:].decode("utf-16-le", errors="ignore") for at in (0, 1))
    assert "characteranimator.ico" in words_inside
    assert r".venv\program\CharacterAnimator.exe" in words_inside

    code, words = run("install.ps1", *places, "-Yes")
    assert code == 0, words
    assert "Keep the Python folder" in words

    code, words = run("uninstall.ps1", *places, "-DryRun")
    assert code == 0, words
    assert shortcut.is_file()

    code, words = run("uninstall.ps1", *places, "-StartKey", rf"HKCU:\{start_key}", "-Yes")
    assert code == 0, words
    assert not (project / ".venv").exists()
    assert files_in(project.parent) == before


def test_removing_ends_only_the_starts_of_this_copy(project, places, start_key):
    code, words = run("install.ps1", *places, "-Yes")
    assert code == 0, words
    own = f'"{project}\\.venv\\program\\CharacterAnimator.exe" live hotkeys'
    other = '"C:\\Other\\.venv\\program\\CharacterAnimator.exe" live follow'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, start_key) as key:
        winreg.SetValueEx(key, "CharacterAnimator Hotkeys", 0, winreg.REG_SZ, own)
        winreg.SetValueEx(key, "CharacterAnimator Live", 0, winreg.REG_SZ, other)
    code, words = run("uninstall.ps1", *places, "-StartKey", rf"HKCU:\{start_key}", "-Yes")
    assert code == 0, words
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, start_key) as key:
        assert winreg.EnumValue(key, 0)[:2] == ("CharacterAnimator Live", other)
        assert winreg.QueryInfoKey(key)[1] == 1


def test_nothing_is_changed_while_the_program_runs(project, places):
    assert run("install.ps1", *places, "-Yes")[0] == 0
    program = project / ".venv/program/CharacterAnimator.exe"
    before = {file: file.stat().st_mtime_ns for file in files_in(project.parent)}
    waiting = [program, "-c", "import sys; sys.stdin.read()"]
    environment = os.environ | NO_LEFTOVERS
    with subprocess.Popen(waiting, stdin=subprocess.PIPE, env=environment):
        for script in ("install.ps1", "uninstall.ps1"):
            code, words = run(script, *places, "-Yes")
            assert (code, "turn the hotkeys off" in words) == (1, True), words
    assert {file: file.stat().st_mtime_ns for file in files_in(project.parent)} == before


def test_a_folder_setup_did_not_make_is_never_touched(project, places):
    (project / ".venv").mkdir()
    (project / ".venv" / "notes.txt").write_text("mine")
    code, words = run("install.ps1", *places, "-Yes")
    assert (code, "was not made by a Python setup" in words) == (1, True), words
    code, words = run("uninstall.ps1", *places, "-Yes")
    assert (code, "nothing to remove" in words) == (0, True), words
    assert (project / ".venv" / "notes.txt").is_file()


def test_a_folder_that_is_not_the_app_is_refused(tmp_path):
    for script in ("install.ps1", "uninstall.ps1"):
        code, words = run(script, "-Project", str(tmp_path), "-DryRun")
        assert (code, "is not the CharacterAnimator folder" in words) == (1, True), words


def test_without_a_new_enough_python_it_says_where_to_get_one(project, places):
    file = project / "pyproject.toml"
    file.write_text(PYPROJECT.replace(">=3.13", ">=3.99"))
    code, words = run("install.ps1", *places, "-DryRun")
    assert code == 1
    assert "Python 3.99 (64-bit) is needed" in words
    assert "python.org" in words


def test_a_broken_python_folder_is_rebuilt(project, places):
    (project / ".venv").mkdir()
    (project / ".venv" / "pyvenv.cfg").write_text("home = gone")
    code, words = run("install.ps1", *places, "-DryRun")
    assert (code, "Empty and rebuild" in words) == (0, True), words


def test_the_real_project_is_accepted():
    code, words = run("install.ps1", "-DryRun")
    assert (code, "Nothing was changed" in words) == (0, True), words


def test_the_setup_file_recipe_names_only_things_that_exist():
    recipe = (INSTALLER / "setup.nsi").read_text(encoding="utf-8")
    sources = re.findall(r'"\.\.\\([^"]+)"', "\n".join(re.findall(r"^  File .*", recipe, re.M)))
    assert sources
    assert all((ROOT / source).exists() for source in sources)
    for personal in ("puppets", "videos", "config.yaml", "bin"):
        assert f"$INSTDIR\\{personal}" not in recipe


def test_the_download_size_matches_the_locked_libraries():
    """Fails when libraries grow, so that the size people agree to stays true."""
    with (ROOT / "uv.lock").open("rb") as file:
        packages = {each["name"]: each for each in tomllib.load(file)["package"]}
    app = packages["characteranimator"]
    waiting = app["dependencies"] + app["optional-dependencies"]["window"]
    needed = set()
    while waiting:
        wanted = waiting.pop()
        other_system = re.search(r"!= 'win32'|== '(linux|darwin)'", wanted.get("marker", ""))
        if wanted["name"] not in needed and not other_system:
            needed.add(wanted["name"])
            waiting += packages[wanted["name"]].get("dependencies", [])
    total = sum(max(windows_sizes(packages[name]), default=0) for name in needed) / 1e6
    script = (INSTALLER / "install.ps1").read_text(encoding="utf-8")
    promised = int(re.search(r"DownloadMegabytes = (\d+)", script).group(1))
    assert abs(total - promised) < 15


def windows_sizes(package: dict) -> list[int]:
    fits = re.compile(r"none-any\.whl$|(cp313-cp313|abi3|none)-win_amd64\.whl$")
    return [w["size"] for w in package.get("wheels", []) if fits.search(w["url"])]


def test_scripts_can_be_read_by_the_powershell_in_windows():
    """It misreads anything but plain characters in a file without a special mark."""
    assert shutil.which("powershell.exe")
    for script in INSTALLER.glob("*.ps1"):
        assert script.read_text(encoding="utf-8").isascii(), script.name
