"""Runs slow work away from the window, so that the window never freezes."""

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal, Slot

logger = logging.getLogger(__name__)
WORKERS = 4


class Background(QObject):
    """`then` and `failed` are called on the window's own thread, where widgets may be changed."""

    _ended = Signal(object, object)

    def __init__(self):
        super().__init__()
        self._workers = ThreadPoolExecutor(WORKERS, thread_name_prefix="window-work")
        self._ended.connect(self._deliver)

    def run[Result](
        self,
        work: Callable[[], Result],
        then: Callable[[Result], object],
        failed: Callable[[Exception], object],
    ) -> None:
        def hand_over(future: Future) -> None:
            if future.cancelled():
                return
            error = future.exception()
            if error is None:
                self._ended.emit(then, future.result())
                return
            logger.error("Background work failed", exc_info=error)
            self._ended.emit(failed, error)

        self._workers.submit(work).add_done_callback(hand_over)

    def close(self) -> None:
        """Results that still arrive are dropped: whoever asked for them may be gone."""
        self._ended.disconnect()
        self._workers.shutdown(wait=False, cancel_futures=True)

    @Slot(object, object)
    def _deliver(self, receiver: Callable[[object], object], value: object) -> None:
        receiver(value)
