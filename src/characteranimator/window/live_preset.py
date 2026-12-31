"""Keeps a live character that runs beside the window up to date with the voice presets."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from typing import TYPE_CHECKING

from characteranimator.app.errors import AppError
from characteranimator.sound.effects import NORMAL
from characteranimator.window.background import Background

if TYPE_CHECKING:
    from characteranimator.service.client import LiveClient


class LivePreset:
    def __init__(self, client: LiveClient | None, background: Background):
        """Without a client, where Live cannot run, nothing happens."""
        self._client = client
        self._background = background

    def ask_if_running(self, then: Callable[[bool], object]) -> None:
        if self._client:
            self._background.run(self._client.is_running, then, lambda _error: None)

    def saved(self, preset_id: str) -> None:
        """When it speaks with this preset, the changes are heard at once."""
        self._replace(preset_id, preset_id)

    def removed(self, preset_id: str) -> None:
        """When it speaks with this preset, it goes on with the normal voice."""
        self._replace(preset_id, NORMAL)

    def _replace(self, preset_id: str, new: str) -> None:
        if self._client:
            self._background.run(
                lambda: self._use_instead(preset_id, new), lambda _: None, lambda _error: None
            )

    def _use_instead(self, preset_id: str, new: str) -> None:
        with suppress(AppError):  # it does not run, or ends just now
            if self._client.state().preset == preset_id:
                self._client.use_preset(new)
