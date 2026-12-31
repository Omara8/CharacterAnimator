"""The characters a user has: list, add, rename, remove, their voices, and who to credit."""

import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from characteranimator.app.credits import CREDITS_FILE, Credits
from characteranimator.app.errors import AppError
from characteranimator.app.files import copy_file_safely
from characteranimator.app.json_file import read_json, write_json
from characteranimator.app.shelf import Shelf
from characteranimator.app.trash import Deleted
from characteranimator.character_kind import MODEL_FILE, RIG_FILE, CharacterKind, kind_of
from characteranimator.core.finding import Finding
from characteranimator.figure.clip_names import own_moves
from characteranimator.figure.glb import ModelError

# Given a .glb file or a puppet folder, says what stops or weakens it as a character.
CharacterCheck = Callable[[Path], list[Finding]]


@dataclass(frozen=True)
class Character:
    id: str  # the folder name: it never changes, so videos can refer to it
    folder: Path
    kind: CharacterKind
    credits: Credits
    problem: str = ""  # why character.json could not be read

    @property
    def name(self) -> str:
        return self.credits.name or self.id


class CharacterRejected(AppError):
    """The character cannot be animated. `findings` holds every reason, with its fix."""

    def __init__(self, findings: list[Finding]):
        first = next(finding for finding in findings if finding.level == "error")
        super().__init__(first.message, first.fix)
        self.findings = findings


class CharacterLibrary:
    def __init__(self, folder: Path, checks: Mapping[CharacterKind, CharacterCheck]):
        self._shelf = Shelf(folder, "character")
        self._checks = checks

    def all(self) -> list[Character]:
        return [
            self._describe(name)
            for name in self._shelf.names()
            if kind_of(self._shelf.path(name)) is not None
        ]

    def get(self, character_id: str) -> Character:
        if kind_of(self._shelf.path(character_id)) is None:
            raise AppError(
                f"The folder of '{character_id}' has no character in it",
                f"It needs a {MODEL_FILE} (3D) or a {RIG_FILE} (2D)",
            )
        return self._describe(character_id)

    def check(self, character_id: str) -> list[Finding]:
        """Everything wrong with a character already in the library. Empty means ready."""
        character = self.get(character_id)
        is_model = character.kind is CharacterKind.MODEL
        source = character.folder / MODEL_FILE if is_model else character.folder
        return self._checks[character.kind](source)

    def own_moves(self, character_id: str | None) -> tuple[str, ...]:
        """The animations inside a 3D character's file that can be played like a move."""
        try:
            return own_moves(self.get(character_id).folder / MODEL_FILE) if character_id else ()
        except (AppError, ModelError, OSError, ValueError):
            return ()  # no 3D character, or a damaged one: its check says what is wrong

    def check_model(self, glb_file: Path) -> list[Finding]:
        """What is wrong with a .glb file that is not in the library yet."""
        return self._checks[CharacterKind.MODEL](glb_file)

    def add_model(self, glb_file: Path, name: str = "") -> Character:
        """Copy a .glb file into the library. Without a name it takes the file's name."""
        if not glb_file.is_file() or glb_file.suffix.lower() != ".glb":
            raise AppError(f"{glb_file} is not a 3D character file", "Choose a file ending in .glb")
        self._reject_unusable(CharacterKind.MODEL, glb_file)
        title = name or glb_file.stem
        folder = self._shelf.free_path(title)
        copy_file_safely(glb_file, folder / MODEL_FILE)
        write_json(folder / CREDITS_FILE, Credits(name=title))
        return self.get(folder.name)

    def add_puppet(self, puppet_folder: Path, name: str = "") -> Character:
        """Copy a 2D puppet folder into the library, with its credits if it has any."""
        if not (puppet_folder / RIG_FILE).is_file():
            raise AppError(
                f"{puppet_folder} is not a puppet folder", f"Choose a folder with a {RIG_FILE}"
            )
        self._reject_unusable(CharacterKind.PUPPET, puppet_folder)
        credits = read_json(puppet_folder / CREDITS_FILE, Credits)
        title = name or credits.name or puppet_folder.name
        folder = self._shelf.free_path(title)
        _copy_folder(puppet_folder, folder)
        write_json(folder / CREDITS_FILE, credits.model_copy(update={"name": title}))
        return self.get(folder.name)

    def rename(self, character_id: str, name: str) -> None:
        """Change the name people see. The folder keeps its name, so no video loses it."""
        if not name.strip():
            raise AppError("A character needs a name")
        credits = self.credits(character_id)
        self.save_credits(character_id, credits.model_copy(update={"name": name.strip()}))

    def choose_voice(self, character_id: str, voice_id: str | None) -> None:
        """The voice it has in every video that names no other one. None takes it away."""
        credits = self.credits(character_id)
        self.save_credits(character_id, credits.model_copy(update={"voice": voice_id}))

    def remove(self, character_id: str) -> Path:
        """Move the character to the `.trash` folder. Returns where it went."""
        return self._shelf.remove(character_id)

    def deleted(self) -> list[Deleted]:
        """Removed characters under the name people saw, the last one removed first."""
        return self._shelf.trash.items(_name_in)

    def restore(self, item_id: str) -> str:
        """Put a removed character back. Returns the name people see."""
        return self._describe(self._shelf.trash.restore(item_id)).name

    def credits(self, character_id: str) -> Credits:
        return read_json(self._shelf.path(character_id) / CREDITS_FILE, Credits)

    def save_credits(self, character_id: str, credits: Credits) -> None:
        write_json(self._shelf.path(character_id) / CREDITS_FILE, credits)

    def _describe(self, character_id: str) -> Character:
        folder = self._shelf.path(character_id)
        kind = kind_of(folder)
        try:
            return Character(character_id, folder, kind, self.credits(character_id))
        except AppError as error:
            return Character(character_id, folder, kind, Credits(), str(error))

    def _reject_unusable(self, kind: CharacterKind, source: Path) -> None:
        findings = self._checks[kind](source)
        if any(finding.level == "error" for finding in findings):
            raise CharacterRejected(findings)


def _name_in(folder: Path) -> str:
    try:
        return read_json(folder / CREDITS_FILE, Credits).name or folder.name
    except AppError:
        return folder.name


def _copy_folder(source: Path, target: Path) -> None:
    try:
        shutil.copytree(source, target)
    except (OSError, shutil.Error) as error:
        shutil.rmtree(target, ignore_errors=True)
        raise AppError(
            f"Could not copy {source}", "Check that there is free space on the disk"
        ) from error
