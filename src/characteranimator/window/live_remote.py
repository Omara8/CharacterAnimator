"""The window's line to the live service: it asks in the background, and says what is true now."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

from characteranimator.app.errors import AppError
from characteranimator.service.client import LiveClient, LiveState, NotRunning
from characteranimator.window.background import Background
from characteranimator.window.widgets import error_words

LOOK_AGAIN_MS = 1000


@dataclass(frozen=True)
class LiveNews:
    state: LiveState | None  # None while the service does not run
    problem: str = ""


class LiveRemote(QObject):
    """One request at a time, in the order they came, so the last wish always wins."""

    changed = Signal(LiveNews)

    def __init__(self, client: LiveClient, background: Background):
        super().__init__()
        self._client, self._background = client, background
        self._wishes: deque[Callable[[], object]] = deque()
        self._is_busy = False
        self._refusal = ""  # why the last wish failed; stays until the next one
        self._timer = QTimer(self, interval=LOOK_AGAIN_MS)
        self._timer.timeout.connect(self._look_when_idle)

    def watch(self) -> None:
        """Keep looking, also for what others change. Only for as long as someone can see it."""
        self._timer.start()
        self._look_when_idle()

    def rest(self) -> None:
        self._timer.stop()

    def ask(self, wish: Callable[[LiveClient], object]) -> None:
        self._wishes.append(lambda: self._try(wish))
        self._go_on()

    def level(self) -> float:
        """How loud the voice is now, from 0 to 1. Slow, so only for the background."""
        try:
            return self._client.state().level
        except AppError:
            return 0

    def _look_when_idle(self) -> None:
        if not self._is_busy:
            self._run(self._look)

    def _go_on(self) -> None:
        if self._wishes and not self._is_busy:
            self._run(self._wishes.popleft())

    def _run(self, work: Callable[[], LiveNews]) -> None:
        self._is_busy = True
        self._background.run(work, self._take, lambda error: self._take(_no_answer(error)))

    def _take(self, news: LiveNews) -> None:
        """What was true before the wishes that still wait is not worth showing."""
        self._is_busy = False
        if self._wishes:
            self._go_on()
        else:
            self.changed.emit(news)

    def _try(self, wish: Callable[[LiveClient], object]) -> LiveNews:
        self._refusal = ""
        try:
            wish(self._client)
        except AppError as error:
            self._refusal = error_words(error)
        return self._look()

    def _look(self) -> LiveNews:
        try:
            state = self._client.state()
        except NotRunning:
            return LiveNews(None, self._refusal)
        except AppError as error:
            return _no_answer(error)
        return LiveNews(state, self._refusal or state.problem)


def _no_answer(error: Exception) -> LiveNews:
    return LiveNews(None, error_words(error))
