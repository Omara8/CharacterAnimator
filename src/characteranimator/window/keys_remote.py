"""The window's line to the hotkeys' own process: it asks in the background, one after the other."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from characteranimator.app.errors import AppError
from characteranimator.service.key_switch import KeySwitch
from characteranimator.window.background import Background
from characteranimator.window.widgets import error_words


@dataclass(frozen=True)
class KeysNews:
    taken: frozenset[str] = frozenset()  # keys that other programs have
    problem: str = ""


class KeysRemote(QObject):
    changed = Signal(object)  # KeysNews, when everything that was asked for is done

    def __init__(self, switch: KeySwitch, background: Background):
        super().__init__()
        self._switch, self._background = switch, background
        self._wishes: deque[Callable[[KeySwitch], object]] = deque()
        self._is_busy = False
        self._problem = ""

    def ask(self, wish: Callable[[KeySwitch], object]) -> None:
        self._wishes.append(wish)
        self._go_on()

    def look(self) -> None:
        """Which keys other programs have, by the settings as they are now."""
        self.ask(lambda _switch: None)

    def _go_on(self) -> None:
        if self._is_busy or not self._wishes:
            return
        self._is_busy = True
        wish = self._wishes.popleft()
        is_last = not self._wishes
        self._background.run(lambda: self._try(wish, is_last), self._take, self._take_fault)

    def _try(self, wish: Callable[[KeySwitch], object], is_last: bool) -> KeysNews:
        problem, taken = "", frozenset()
        try:
            wish(self._switch)
            if is_last:
                taken = frozenset(self._switch.taken())
        except AppError as error:
            problem = error_words(error)
        return KeysNews(taken, problem)

    def _take(self, news: KeysNews) -> None:
        """A problem of an earlier wish is told together with the last one."""
        self._is_busy = False
        self._problem = news.problem or self._problem
        if self._wishes:
            self._go_on()
            return
        problem, self._problem = self._problem, ""
        self.changed.emit(KeysNews(news.taken, problem))

    def _take_fault(self, error: Exception) -> None:
        self._take(KeysNews(problem=error_words(error)))
