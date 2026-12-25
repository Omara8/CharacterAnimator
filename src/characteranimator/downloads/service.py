"""Everything that can be downloaded: what is here, getting it, checking it and deleting it."""

from collections.abc import Callable, Iterable
from pathlib import Path

from characteranimator.ai_folder import ENGINE, HELPER, AiFolder, ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import speech_settings
from characteranimator.core.stage import StageError
from characteranimator.core.tools import ToolPathError, locate
from characteranimator.downloads.catalogue import (
    ABOUT,
    FOLDER,
    Plan,
    item_for,
    plan_for,
    this_system,
    why_not_here,
)
from characteranimator.downloads.contents import DAMAGED, Contents
from characteranimator.downloads.drive import drive_error, drive_of, free_bytes, remove_tree
from characteranimator.downloads.installing import Installation, remove_files
from characteranimator.downloads.items import Item, ItemStatus, Progress, State
from characteranimator.downloads.updates import has_news
from characteranimator.transcribing.models import choose_model

PROGRAMS = {"ffmpeg": ("ffmpeg", "ffprobe"), "rhubarb": ("rhubarb",)}  # in the folder bin
SMALLEST_SPEECH_MODEL = "faster-whisper-small"
NEWER = "Its makers have a newer version. It comes with a new version of this app"
MARGIN = 200_000_000  # bytes that stay free on the drive
HERE = (State.READY, State.UPDATE)


class DownloadService:
    """`install` and `delete` change files that the voice engine may be using."""

    def __init__(self, settings: SettingsStore, project_root: Path, catalogue: Path = FOLDER):
        self._settings = settings
        self._project_root = project_root
        self._catalogue = catalogue
        self._system = this_system()
        self._news: dict[str, str] = {}  # item id: the plan for which its makers have a newer one

    def statuses(self) -> list[ItemStatus]:
        return [self._status(item_id) for item_id in ABOUT]

    def with_needs(self, ids: Iterable[str]) -> list[Item]:
        """These, and before each the items it needs that are not here yet."""
        chosen = set(ids)
        needed = {
            need
            for item_id in chosen
            for need in ABOUT[item_id].needs
            if self._status(need).state not in HERE
        }
        return [self._item(item_id) for item_id in ABOUT if item_id in chosen | needed]

    def free_bytes(self) -> int:
        return free_bytes(self._ai_folder().path)

    def install(
        self,
        ids: Iterable[str],
        on_progress: Callable[[Progress], None],
        check_stop: Callable[[], None],
    ) -> None:
        """Only these items: `with_needs` tells what else they need. Those that are ready stay."""
        chosen = set(ids)
        work = [
            Installation(self._contents(item_id), on_progress, check_stop)
            for item_id in ABOUT
            if item_id in chosen and self._status(item_id).state is not State.READY
        ]
        self._refuse_without_space(work)
        for installation in work:
            installation.run()

    def check(
        self,
        item_id: str,
        on_progress: Callable[[Progress], None],
        check_stop: Callable[[], None],
    ) -> ItemStatus:
        contents = self._contents(item_id)
        total, done = contents.bytes_to_check(), 0

        def count(more: int) -> None:
            nonlocal done
            done = min(done + more, total)
            on_progress(Progress(item_id, "Checking", done, total))

        count(0)
        try:
            damaged = contents.find_damage(count, check_stop)
        except OSError as error:
            raise drive_error(error, contents.folder) from error
        if damaged:
            more = f" and {len(damaged) - 1} more" if len(damaged) > 1 else ""
            note = f"{DAMAGED}: {damaged[0]}{more}"
            return ItemStatus(self._item(item_id), State.INCOMPLETE, note)
        return self._status(item_id)

    def look_for_updates(self) -> list[ItemStatus]:
        """Files are only downloaded in the versions this app knows. What is newer at the makers
        is told in the note of an item, and its state stays READY."""
        for status in self.statuses():
            plan = self._plan(status.item.id)
            if plan and status.state in HERE:
                self._news[plan.item_id] = plan.key if has_news(plan) else ""
        return self.statuses()

    def delete(self, item_id: str) -> None:
        """Only what the app put there itself. Files the user added stay."""
        contents = self._contents(item_id)
        files = contents.own_files
        if not files and not contents.has_download:
            name = ABOUT[item_id].name
            raise AppError(
                f"{name} was not downloaded by this app, so the app does not delete it",
                f"Delete it yourself if you do not need it: {self._place(item_id)}",
            )
        try:
            remove_files(contents.folder, files)
            remove_files(contents.folder, [contents.record_file.name])
            remove_tree(contents.work)
        except OSError as error:
            raise drive_error(error, contents.folder) from error

    # Where things are

    def _ai_folder(self) -> AiFolder:
        return ai_folder(self._settings.load(), self._project_root)

    def _folder(self, item_id: str) -> Path:
        if item_id in PROGRAMS:
            return self._project_root / "bin"
        folder = self._ai_folder()
        return folder.engine if item_id == ENGINE else folder.model(item_id)

    def _place(self, item_id: str) -> Path:
        """Where the user finds an item."""
        try:
            found = self._program(item_id)
        except ToolPathError:
            found = None
        return found or self._folder(item_id)

    def _plan(self, item_id: str) -> Plan | None:
        folder = self._ai_folder()
        packages = HELPER
        if item_id == ENGINE:
            packages = folder.packages.relative_to(folder.engine).as_posix()
        return plan_for(item_id, self._system, packages, self._catalogue)

    def _contents(self, item_id: str) -> Contents:
        plan = self._plan(item_id)
        if plan is None:
            raise AppError(
                f"{ABOUT[item_id].name}: {why_not_here(item_id, self._system)}",
                "Everything else in the app can be used without it",
            )
        return Contents(plan, self._folder(item_id))

    # What the user is told

    def _status(self, item_id: str) -> ItemStatus:
        item, plan = self._item(item_id), self._plan(item_id)
        if plan is None:
            return ItemStatus(item, State.MISSING, why_not_here(item_id, self._system))
        state, note = Contents(plan, self._folder(item_id)).look()
        if state in HERE:
            is_news = self._news.get(item_id) == plan.key
            return ItemStatus(item, state, NEWER if is_news else note)
        try:
            program = self._program(item_id)
        except ToolPathError as error:
            return ItemStatus(item, state, str(error))
        if program and note != DAMAGED:
            return ItemStatus(item, State.READY, f"Found at {program}")
        return ItemStatus(item, state, note)

    def _program(self, item_id: str) -> Path | None:
        """Where the app finds a helper program, also when it did not download it."""
        chosen = self._settings.load().get("tools") or {}
        names = PROGRAMS.get(item_id, ())
        found = [locate(name, chosen.get(name), self._project_root) for name in names]
        return found[0].path if found and all(found) else None

    def _item(self, item_id: str) -> Item:
        required = ABOUT[item_id].required
        if item_id == SMALLEST_SPEECH_MODEL:
            required = not self._has_other_speech_model()
        return item_for(item_id, self._plan(item_id), required)

    def _has_other_speech_model(self) -> bool:
        """One speech model is enough, whichever it is and wherever the user keeps it."""
        folder = self._ai_folder()
        try:
            model = choose_model(speech_settings(self._settings.load()), folder.path)
        except (StageError, OSError, ValueError):
            return False
        return model.folder.resolve() != folder.model(SMALLEST_SPEECH_MODEL)

    def _refuse_without_space(self, work: list[Installation]) -> None:
        """Counts everything for each drive before the first download."""
        needed: dict[int, tuple[Path, int, int]] = {}
        for installation in work:
            drive = drive_of(installation.folder)
            stays, meanwhile = installation.space_needed()
            folder, before, most = needed.get(drive, (installation.folder, 0, 0))
            needed[drive] = (folder, before + stays, max(most, meanwhile))
        for folder, stays, meanwhile in needed.values():
            missing = stays + meanwhile + MARGIN - free_bytes(folder)
            if stays and missing > 0:
                raise AppError(
                    f"There is not enough free space for {folder}: about "
                    f"{(stays + meanwhile + MARGIN) / 1024**3:.1f} GB is needed",
                    f"Make {missing / 1024**3:.1f} GB more space, or choose another drive for the "
                    "AI models in Settings",
                )
