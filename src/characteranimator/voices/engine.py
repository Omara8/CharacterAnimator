"""What any program that makes voices must offer, whichever program it is."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from characteranimator.ai_folder import AiFolder
from characteranimator.core.stage import StageError
from characteranimator.voices.licences import Licence


class VoiceError(StageError):
    """A voice could not be made for a reason the user can act on."""


class VoiceProgramNotRunning(VoiceError):
    """The voice program is closed, or still starting."""


@dataclass(frozen=True)
class VoiceModel:
    id: str
    name: str
    licence: Licence
    available: bool  # can speak now, without downloading anything
    is_default: bool = False
    can_copy_voices: bool | None = None  # None = the voice program does not say
    note: str = ""  # why it is not available
    languages: tuple[str, ...] | None = None  # the only ones it speaks; None = not limited
    sets_speed: bool = True  # False = it always speaks at its own speed


@dataclass(frozen=True)
class Voice:
    id: str
    name: str
    language: str = ""


@dataclass(frozen=True)
class VoiceRequest:
    """Who speaks, and how. With neither `voice` nor `sample`, the model uses its own voice."""

    model: str
    voice: str | None = None
    sample: Path | None = None
    sample_text: str | None = None
    language: str = "English"
    speed: float = 1.0


@dataclass(frozen=True)
class Speech:
    samples: np.ndarray  # one channel, floating point, -1 to 1
    sample_rate: int


class VoiceEngine(ABC):
    def awake(
        self,
        folder: AiFolder,  # noqa: ARG002 (subclasses may use it)
        log: Callable[[str], None],  # noqa: ARG002
        check_stop: Callable[[], None] = lambda: None,  # noqa: ARG002
        linger: float = 0,  # noqa: ARG002
    ) -> AbstractContextManager[None]:
        """Use the engine inside this. One that is always there has nothing to start.

        `folder` holds the engine and its models. `linger` is how many seconds it may stay
        ready afterwards, for the next use.
        """
        return nullcontext()

    @abstractmethod
    def list_models(self) -> list[VoiceModel]:
        """Every voice model the program knows, including ones that are not available."""

    @abstractmethod
    def list_voices(self) -> list[Voice]:
        """The voices the user has saved in the program."""

    @abstractmethod
    def speak(self, text: str, request: VoiceRequest) -> Speech: ...

    def speak_lines(self, lines: list[str], request: VoiceRequest) -> Iterator[Speech]:
        """The sound of each line, in order. An engine may make several at the same time."""
        return (self.speak(line, request) for line in lines)
