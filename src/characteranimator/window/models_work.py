"""Downloads, checks and deletes away from the window, one thing at a time."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from threading import Event
from time import monotonic

from PySide6.QtCore import QObject, Signal

from characteranimator.app.errors import AppError
from characteranimator.downloads.items import Item, ItemStatus, Progress, State
from characteranimator.downloads.service import DownloadService
from characteranimator.window.background import Background
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import error_words

NEWS_SECONDS = 0.1  # a download reports far more often than a window can show
STOPPED = "Stopped. What was downloaded so far is kept, and you can continue later."


class StopWanted(Exception):  # noqa: N818 (a request, not an error)
    """Unwinds a download after the user pressed Stop."""


@dataclass(frozen=True)
class Ending:
    """How the last piece of work ended, in words for the user."""

    words: str
    tone: Tone


Result = tuple[Ending, list[ItemStatus]]


class ModelWork(QObject):
    """Goes on when a screen closes. Whoever shows it later finds everything in the properties."""

    changed = Signal()  # other states, or work that began or ended
    progressed = Signal(object)  # a Progress
    files_changed = Signal()  # something may have been added, replaced or deleted

    def __init__(
        self,
        service: DownloadService,
        background: Background,
        close_files: Callable[[], None] = lambda: None,
    ):
        """`close_files` ends whatever keeps files open, before they are replaced or deleted."""
        super().__init__()
        self._close_files = close_files
        self._service = service
        self._background = background
        self._stop = Event()
        self._reported: tuple[str, str, float] = ("", "", 0.0)
        self.statuses: list[ItemStatus] = []
        self.is_working = False
        self.is_replacing = False  # files that a video may need
        self.can_stop = False
        self.is_stopping = False
        self.progress: Progress | None = None
        self.ending: Ending | None = None
        self.progressed.connect(self._keep_progress)

    def name(self, item_id: str) -> str:
        names = (each.item.name for each in self.statuses if each.item.id == item_id)
        return next(names, "")

    def with_needs(self, ids: Iterable[str]) -> list[Item]:
        return self._service.with_needs(ids)

    def free_bytes(self) -> int | None:
        """None when the drive cannot be reached."""
        try:
            return self._service.free_bytes()
        except (AppError, OSError):
            return None

    def fits(self, items: list[Item]) -> bool:
        """Whether there is room for what is new. The rest is partly on the drive already."""
        free = self.free_bytes()
        new = {each.item.id for each in self.statuses if each.state is State.MISSING}
        return free is None or sum(item.disk_bytes for item in items if item.id in new) <= free

    def refuse_while_working(self) -> None:
        if self.is_working:
            raise AppError("A download is still busy", "Wait until it is done, or stop it first")

    def refuse_while_replacing(self) -> None:
        if self.is_replacing:
            raise AppError(
                "Files that a video needs are being replaced or deleted",
                "Wait until that is done, then make the video",
            )

    def refresh(self) -> None:
        """Look again at what is here."""
        if not self.is_working:
            self._background.run(self._service.statuses, self._keep_statuses, self._fail)

    def install(self, items: list[Item]) -> None:
        ids = [item.id for item in items]
        in_use = {
            each.item.id for each in self.statuses if each.state in (State.READY, State.UPDATE)
        }
        replaces = not in_use.isdisjoint(ids)

        def work() -> Result:
            if replaces:
                self._close_files()
            self._service.install(ids, self._report, self._check_stop)
            return Ending("The download is done.", Tone.GOOD), self._service.statuses()

        self._begin(work, can_stop=True, changes_files=True, replaces=replaces)

    def check(self, item: Item) -> None:
        def work() -> Result:
            found = self._service.check(item.id, self._report, self._check_stop)
            statuses = [
                found if each.item.id == item.id else each for each in self._service.statuses()
            ]
            if found.state in (State.READY, State.UPDATE):
                return Ending(f"{item.name}: every file is complete.", Tone.GOOD), statuses
            why = found.note or "Some files are missing or damaged"
            words = f"{item.name}: {why.rstrip('.')}. Download it again to repair it."
            return Ending(words, Tone.WARNING), statuses

        self._begin(work, can_stop=True, changes_files=True)

    def delete(self, item: Item) -> None:
        def work() -> Result:
            self._close_files()
            self._service.delete(item.id)
            return Ending(f"{item.name} was deleted.", Tone.QUIET), self._service.statuses()

        self._begin(work, can_stop=False, changes_files=True, replaces=True)

    def look_for_updates(self) -> None:
        def work() -> Result:
            statuses = self._service.look_for_updates()
            newer = [each.item.name for each in statuses if each.state is State.UPDATE]
            if newer:
                words = f"There is a newer version of {' and '.join(newer)}."
                return Ending(words, Tone.ACTIVE), statuses
            return Ending("Everything you have is up to date.", Tone.GOOD), statuses

        self._begin(work, can_stop=False, changes_files=False)

    def stop(self) -> None:
        """The work ends at its next safe place."""
        self._stop.set()
        if self.can_stop:
            self.can_stop, self.is_stopping = False, True
            self.changed.emit()

    def _begin(
        self,
        work: Callable[[], Result],
        can_stop: bool,
        changes_files: bool,
        replaces: bool = False,
    ) -> None:
        self.refuse_while_working()
        self._stop.clear()
        self._reported = ("", "", 0.0)
        self.is_working, self.is_replacing, self.can_stop = True, replaces, can_stop
        self.progress = self.ending = None
        self.changed.emit()

        def end(result: Result) -> None:
            self._end(*result)
            if changes_files:
                self.files_changed.emit()

        self._background.run(lambda: self._carried_out(work), end, self._fail)

    def _carried_out(self, work: Callable[[], Result]) -> Result:
        """Runs in the background. A stop or a known problem is a normal ending."""
        try:
            return work()
        except StopWanted:
            ending = Ending(STOPPED, Tone.QUIET)
        except AppError as error:
            ending = Ending(error_words(error), Tone.BAD)
        return ending, self._service.statuses()

    def _end(self, ending: Ending, statuses: list[ItemStatus]) -> None:
        self.is_working = self.is_replacing = self.can_stop = self.is_stopping = False
        self.progress, self.ending, self.statuses = None, ending, statuses
        self.changed.emit()

    def _fail(self, error: Exception) -> None:
        self._end(Ending(f"That did not work: {error_words(error)}", Tone.BAD), self.statuses)

    def _keep_statuses(self, statuses: list[ItemStatus]) -> None:
        self.statuses = statuses
        self.changed.emit()

    def _keep_progress(self, progress: Progress) -> None:
        self.progress = progress if self.is_working else None

    def _report(self, progress: Progress) -> None:
        """Called in the background. Passes on every new step, and otherwise a few a second."""
        item_id, step, when = self._reported
        now = monotonic()
        is_new = (progress.item_id, progress.step) != (item_id, step)
        is_full = progress.done_bytes >= progress.total_bytes
        if is_new or is_full or now - when >= NEWS_SECONDS:
            self._reported = (progress.item_id, progress.step, now)
            self.progressed.emit(progress)

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise StopWanted
