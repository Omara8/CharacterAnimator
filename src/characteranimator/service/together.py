"""Lets the live character come on together with Streamlabs, also after Windows starts again."""

from collections.abc import Callable

from characteranimator.service.follow import stop_following
from characteranimator.service.starting import start_following
from characteranimator.service.with_windows import KEY, StartWithWindows

NAME = "CharacterAnimator Live"


class Together:
    def __init__(
        self,
        start: Callable[[], object] = start_following,
        stop: Callable[[], object] = stop_following,
        key: str = KEY,
    ):
        self._start = start
        self._stop = stop
        self._entry = StartWithWindows(NAME, "follow", key)

    def is_on(self) -> bool:
        return self._entry.is_on()

    def turn_on(self) -> None:
        """From now on, and each time the user signs in to Windows."""
        self._entry.turn_on()
        self._start()

    def turn_off(self) -> None:
        """A character that is live now stays so."""
        self._entry.turn_off()
        self._stop()
