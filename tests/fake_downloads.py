"""Stands in for the download service: nothing is downloaded, it only remembers what was asked."""

from characteranimator.app.errors import AppError
from characteranimator.downloads.items import Item, ItemStatus, Progress, State

GIGABYTE = 1024**3


def item(name: str, size: int = 1, **more) -> Item:
    size *= GIGABYTE
    return Item(name, name.upper(), f"What {name} does.", size, 2 * size, "Free to use.", **more)


ITEMS = (
    item("ffmpeg", required=True),
    item("ears", 2, required=True),
    item("engine", 3),
    item("voice", 4, needs=("engine",)),
    item("limited", 5, needs=("engine",), needs_agreement=True),
)


class FakeDownloads:
    def __init__(self, free: int = 1000, is_complete: bool = False):
        first = State.READY if is_complete else State.MISSING
        self.states = {each.id: first for each in ITEMS}
        self.free = free * GIGABYTE
        self.asked: list[tuple] = []
        self.newer: set[str] = set()  # what a look for updates finds
        self.problem: AppError | None = None  # given to the next download
        self.during = lambda: None  # runs halfway through a download

    def statuses(self) -> list[ItemStatus]:
        return [ItemStatus(each, self.states[each.id]) for each in ITEMS]

    def with_needs(self, ids) -> list[Item]:
        wanted = set(ids)
        wanted |= {need for each in ITEMS if each.id in wanted for need in each.needs}
        return [each for each in ITEMS if each.id in wanted and self._can_get(each)]

    def free_bytes(self) -> int:
        return self.free

    def install(self, ids, on_progress, check_stop) -> None:
        self.asked.append(("install", tuple(ids)))
        for name in ids:
            self.states[name] = State.INCOMPLETE
            on_progress(Progress(name, "Downloading", GIGABYTE, 4 * GIGABYTE))
            self.during()
            check_stop()
            if self.problem:
                raise self.problem
            self.states[name] = State.READY

    def check(self, item_id, _on_progress, _check_stop) -> ItemStatus:
        self.asked.append(("check", item_id))
        return next(each for each in self.statuses() if each.item.id == item_id)

    def look_for_updates(self) -> list[ItemStatus]:
        for name in self.newer:
            self.states[name] = State.UPDATE
        return self.statuses()

    def delete(self, item_id) -> None:
        self.asked.append(("delete", item_id))
        self.states[item_id] = State.MISSING

    def _can_get(self, each: Item) -> bool:
        return self.states[each.id] is not State.READY
