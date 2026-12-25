"""The recipes for the packages name only what exists, and agree with each other."""

import importlib.util
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PACKAGING = ROOT / "packaging"
FILES = {
    "windows.iss": "CharacterAnimator-Windows",
    "macos.sh": "CharacterAnimator-macOS.dmg",
    "linux.sh": "CharacterAnimator-Linux.AppImage",
}


def text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_entry_script_lets_helper_processes_in_before_anything_else():
    lines = [line.strip() for line in text("packaging/start.py").splitlines() if line.strip()]
    assert lines[:3] == [
        "import multiprocessing",
        'if __name__ == "__main__":',
        "multiprocessing.freeze_support()",
    ]


@pytest.mark.parametrize(("recipe", "made"), FILES.items())
def test_the_readme_links_to_the_files_that_the_recipes_make(recipe, made):
    assert made in text(f"packaging/{recipe}")
    assert f"releases/latest/download/{made}" in text("README.md")
    assert made in text(".github/workflows/release.yml")


def test_the_data_files_of_the_package_exist():
    for name in ("pipeline_defs", "docs/3D_CHARACTER_GUIDE.md", "installer/characteranimator.ico"):
        assert (ROOT / name).exists(), name
    source = ROOT / "src/characteranimator"
    assert (source / "voices/speaking_worker.py").is_file()
    assert list((source / "figure/shaders").glob("*.frag"))


def test_what_face_tracking_needs_is_packed_and_exists():
    place = importlib.util.spec_from_file_location("self_check", PACKAGING / "self_check.py")
    self_check = importlib.util.module_from_spec(place)
    place.loader.exec_module(self_check)
    assert "*FACE_TRACKING_NEEDS" in text("packaging/characteranimator.spec")
    for name in self_check.FACE_TRACKING_NEEDS:
        assert importlib.util.find_spec(name), name


def test_scripts_for_other_systems_have_their_line_ends():
    for script in PACKAGING.glob("*.sh"):
        assert b"\r" not in script.read_bytes(), script.name


def test_the_licence_texts_that_are_named_are_there():
    named = re.findall(r'"([\w.-]+\.txt)"', text("packaging/licences.py"))
    texts = {file.name for file in (PACKAGING / "licences").iterdir()}
    made_or_found = {"CharacterAnimator.txt", "Python.txt", "LICENSE.txt"}
    assert set(named) - made_or_found <= texts


def test_the_project_file_has_no_address():
    project = tomllib.loads(text("pyproject.toml"))["project"]
    assert all("email" not in author for author in project["authors"])
