"""Brings the settings, characters and helper programs of an earlier copy of the app into this one.

The earlier copy is only read. Its videos and AI models stay where they are: the settings here
point to them.
"""

import os
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from characteranimator.ai_folder import SETTING as AI_SETTING
from characteranimator.ai_folder import USUAL_NAME as USUAL_AI_FOLDER
from characteranimator.ai_folder import ai_folder
from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.data_folder import CHARACTERS_FOLDER, ready_characters_folder
from characteranimator.app.errors import AppError
from characteranimator.app.files import move
from characteranimator.app.settings_model import (
    merged,
    problems_in,
    value_at,
    with_value,
    without_value,
)
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import CONFIG_FILE, videos_dir
from characteranimator.core.tools import locate

VIDEOS_SETTING = "videos_folder"
# Each folder setting: where the folder is when nothing is set, and what people call it.
FOLDERS = {
    VIDEOS_SETTING: ("videos", "folder for videos"),
    AI_SETTING: (USUAL_AI_FOLDER, "folder for AI models"),
}
FILES = {
    "voice.sample": "sound file of the voice",
    "live_recording": "recording for the Live screen",
}
PROGRAMS = ("ffmpeg", "ffprobe", "ffplay", "rhubarb")  # those that can be in the bin folder
SPEECH_MODEL = "speech.model"  # the name of a model, or its folder
NOT_BROUGHT = "first_start_done"  # is about the other copy
WHO_SPEAKS = ("voice", "sample", "sample_text")  # belong together, in the `voice` section

Key = tuple[Any, ...]  # the names that lead to one setting, from the outside in


@dataclass(frozen=True)
class Summary:
    """What is brought over from an earlier copy, or would be."""

    folder: Path
    characters: tuple[str, ...]  # the names people see
    characters_here: tuple[str, ...]  # not copied: this app has one in a folder of that name
    videos_folder: Path | None
    ai_folder: Path | None
    programs: tuple[str, ...]
    settings: tuple[str, ...]  # all others, as dotted keys
    settings_here: tuple[str, ...]  # not brought: something else is chosen in this app
    left_out: tuple[str, ...]  # what cannot be used, one sentence each

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing to bring."""
        places = self.videos_folder or self.ai_folder
        return not (self.characters or places or self.programs or self.settings)

    @property
    def lines(self) -> list[str]:
        """The summary in plain words, for before and after."""
        lines = []
        if self.characters:
            lines.append(f"Characters: {', '.join(self.characters)}")
        if self.videos_folder:
            lines.append(f"Videos, which stay in {self.videos_folder}")
        if self.ai_folder:
            lines.append(f"AI models, which stay in {self.ai_folder}")
        if self.programs:
            lines.append(f"Helper programs, used from where they are: {', '.join(self.programs)}")
        if self.settings:
            lines.append(f"Other settings: {len(self.settings)}")
        if not lines:
            lines.append("There is nothing new to bring over")
        if self.characters_here:
            lines.append(f"Already here, so not copied: {', '.join(self.characters_here)}")
        if self.settings_here:
            lines.append(f"Settings that stay as they are in this app: {len(self.settings_here)}")
        return lines + [f"Left out. {reason}" for reason in self.left_out]


@dataclass(frozen=True)
class _Plan:
    summary: Summary
    characters: list[Character]
    settings: dict  # all of this app's settings, as they are afterwards


class CarryOver:
    def __init__(self, project_root: Path):
        self._project_root = project_root
        self._settings = SettingsStore(project_root / CONFIG_FILE.name)

    def look(self, folder: Path) -> Summary:
        """What `bring` would do. Changes nothing."""
        return self._plan(folder).summary

    def bring(self, folder: Path) -> Summary:
        """Copy the characters and take over the settings. What is here already always stays.

        After a problem it can simply be done again: it goes on with what is still missing.
        """
        plan = self._plan(folder)
        for character in plan.characters:
            _copy_whole(character.folder, ready_characters_folder(self._project_root))
        if plan.settings != self._settings.load():
            self._settings.save(plan.settings)
        return plan.summary

    def _plan(self, folder: Path) -> _Plan:
        folder = Path(os.path.abspath(folder))
        self._refuse_unusable(folder)
        coming, here = self._sort_characters(folder)
        old, left_out = _with_full_paths(SettingsStore(folder / CONFIG_FILE.name).load(), folder)
        old = without_value(old, NOT_BROUGHT)
        character = old.get("puppet")
        if character and not self._will_have(character, folder):
            old = without_value(old, "puppet")
            left_out.append(f"The usual character was not found: {character}")

        before = self._settings.load()
        after, known = before, problems_in(before)
        brought: dict[Key, Any] = {}
        kept: list[Key] = []
        for key, value in _single_settings(old):
            if self._is_chosen_here(before, key):
                if _value_of(before, key) != value:
                    kept.append(key)
                continue
            candidate = merged(after, _nested(key, value))
            problems = [each for each in problems_in(candidate) if each not in known]
            if problems:
                left_out += problems
                continue
            after = candidate
            brought[key] = value

        videos, models = brought.pop((VIDEOS_SETTING,), None), brought.pop((AI_SETTING,), None)
        summary = Summary(
            folder=folder,
            characters=tuple(character.name for character in coming),
            characters_here=tuple(character.name for character in here),
            videos_folder=Path(videos) if videos else None,
            ai_folder=Path(models) if models else None,
            programs=tuple(str(key[-1]) for key in brought if key[0] == "tools"),
            settings=tuple(_dotted(key) for key in brought if key[0] != "tools"),
            settings_here=tuple(_dotted(key) for key in kept),
            left_out=tuple(left_out),
        )
        return _Plan(summary, coming, after)

    def _refuse_unusable(self, folder: Path) -> None:
        if not (folder / CHARACTERS_FOLDER).is_dir():
            raise AppError(
                f"{folder} is not an earlier copy of CharacterAnimator",
                f"Choose the folder that has {CONFIG_FILE.name} and {CHARACTERS_FOLDER} in it",
            )
        if self._project_root.is_dir() and folder.samefile(self._project_root):
            raise AppError("That is the folder this app already uses", "Choose another folder")

    def _sort_characters(self, folder: Path) -> tuple[list[Character], list[Character]]:
        """Those to copy, and those whose folder name is taken here."""
        coming, here = [], []
        for character in CharacterLibrary(folder / CHARACTERS_FOLDER, checks={}).all():
            taken = (self._project_root / CHARACTERS_FOLDER / character.id).exists()
            (here if taken else coming).append(character)
        return coming, here

    def _will_have(self, character: Any, folder: Path) -> bool:
        roots = (self._project_root, folder)
        return any((root / CHARACTERS_FOLDER / str(character)).is_dir() for root in roots)

    def _is_chosen_here(self, settings: dict, key: Key) -> bool:
        """Whether this app has a value for it, or already uses what is in the usual place."""
        if _value_of(settings, key) is not None:
            return True
        if key[0] == "voice" and key[-1] in WHO_SPEAKS:
            return any(_value_of(settings, ("voice", name)) is not None for name in WHO_SPEAKS)
        if key == (VIDEOS_SETTING,):
            return _has_folders(videos_dir(settings, self._project_root))
        if key == (AI_SETTING,):
            return _has_folders(ai_folder(settings, self._project_root).path)
        if key[0] == "tools":
            return _in_bin(str(key[-1]), self._project_root) is not None
        return False


def _with_full_paths(settings: dict, folder: Path) -> tuple[dict, list[str]]:
    """The settings of the copy in `folder` with full paths, and what they name but is gone."""
    missing = []
    for key, (usual, name) in FOLDERS.items():
        chosen = value_at(settings, key)
        place = _full(folder, chosen or usual)
        if place.is_dir():
            settings = with_value(settings, key, str(place))
        elif chosen:
            settings = without_value(settings, key)
            missing.append(f"The {name} was not found: {place}")
    for key, name in FILES.items():
        chosen = value_at(settings, key)
        if not chosen:
            continue
        file = _full(folder, chosen)
        if file.is_file():
            settings = with_value(settings, key, str(file))
            continue
        settings = without_value(settings, key)
        if key == "voice.sample":
            settings = without_value(settings, "voice.sample_text")
        missing.append(f"The {name} was not found: {file}")
    model = value_at(settings, SPEECH_MODEL)
    if model and _full(folder, model).is_dir():
        settings = with_value(settings, SPEECH_MODEL, str(_full(folder, model)))
    tools, missing_tools = _programs(settings.get("tools"), folder)
    return {**settings, "tools": tools}, missing + missing_tools


def _programs(chosen: Any, folder: Path) -> tuple[Any, list[str]]:
    """Where the helper programs are: those named in the settings, and those in the bin folder."""
    if chosen and not isinstance(chosen, dict):
        return chosen, []
    found, missing = {}, []
    for name, location in (chosen or {}).items():
        if not location:
            continue
        file = _full(folder, location)
        if file.is_file():
            found[name] = str(file)
        else:
            missing.append(f"The helper program {name} was not found: {file}")
    for name in PROGRAMS:
        if name not in found and (file := _in_bin(name, folder)):
            found[name] = str(file)
    return found, missing


def _in_bin(name: str, root: Path) -> Path | None:
    found = locate(name, None, root)
    return found.path if found and found.path.is_relative_to(root / "bin") else None


def _full(folder: Path, chosen: Any) -> Path:
    return Path(os.path.abspath(folder / str(chosen)))


def _has_folders(place: Path) -> bool:
    return place.is_dir() and any(
        each.is_dir() and not each.name.startswith(".") for each in place.iterdir()
    )


def _single_settings(settings: dict, above: Key = ()) -> Iterator[tuple[Key, Any]]:
    """Every value that is set, without the sections around it."""
    for name, value in settings.items():
        if isinstance(value, dict):
            yield from _single_settings(value, (*above, name))
        elif value is not None:
            yield (*above, name), value


def _value_of(settings: Any, key: Key) -> Any:
    """What is set at a key. A plain value where a section should be counts as set."""
    for name in key:
        if not isinstance(settings, dict):
            break
        settings = settings.get(name)
    return settings


def _nested(key: Key, value: Any) -> dict:
    for name in reversed(key):
        value = {name: value}
    return value


def _dotted(key: Key) -> str:
    return ".".join(str(name) for name in key)


def _copy_whole(source: Path, characters: Path) -> None:
    """Copied beside its place first, so that a character here is always complete."""
    unfinished: Path | None = None
    try:
        unfinished = Path(tempfile.mkdtemp(dir=characters, prefix=".coming-"))
        shutil.copytree(source, unfinished / source.name)
        move(unfinished / source.name, characters / source.name)
    except (OSError, shutil.Error) as error:
        raise AppError(
            f"Could not copy the character in {source}",
            "Check that there is free space on the disk, then do this again",
        ) from error
    finally:
        if unfinished is not None:
            shutil.rmtree(unfinished, ignore_errors=True)
