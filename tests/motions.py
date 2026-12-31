"""Movements that a test takes through step by step, however slow the computer is."""

from collections.abc import Iterator

from PySide6.QtWidgets import QApplication

from characteranimator.window.material.motion import Motion

STEP_MS = 20


def steps_of(motion: Motion) -> Iterator[None]:
    """Takes a movement that has begun to its end, and stops after each step."""
    for time in range(STEP_MS, motion.duration() + STEP_MS, STEP_MS):
        motion.setCurrentTime(min(time, motion.duration()))
        if motion.state() == Motion.State.Running:
            motion.pause()  # so that the clock moves nothing meanwhile
        QApplication.processEvents()
        yield
        if motion.state() == Motion.State.Paused:
            motion.resume()
