"""The keys that Windows hands to this program, kept the same as the ones that are wanted."""

from collections.abc import Collection
from typing import Protocol

from characteranimator.app.key_names import Keys


class KeySource(Protocol):
    def take(self, keys: Keys) -> bool: ...
    def give_back(self, keys: Keys) -> None: ...


class HeldKeys:
    def __init__(self, source: KeySource):
        self._source = source
        self._wanted: set[Keys] = set()
        self._held: set[Keys] = set()
        self._rests = 0
        self.taken: set[Keys] = set()  # by other programs, as far as is known

    def want(self, keys: Collection[Keys]) -> None:
        self._wanted = set(keys)
        self.refresh()

    def refresh(self) -> None:
        """Also tries the ones again that another program had."""
        if self._rests:
            return
        self._give_back(self._held - self._wanted)
        self._held |= {keys for keys in self._wanted - self._held if self._source.take(keys)}
        self.taken = self._wanted - self._held

    def rest(self) -> None:
        """Lets go of all keys, so that they reach the program in front. Every `rest` needs a
        `go_on`."""
        self._rests += 1
        self._give_back(set(self._held))

    def go_on(self) -> None:
        self._rests -= 1
        self.refresh()

    def _give_back(self, some: set[Keys]) -> None:
        for keys in some:
            self._source.give_back(keys)
        self._held -= some
