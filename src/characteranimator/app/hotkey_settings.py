"""The `hotkeys:` section of config.yaml: which keys steer Live from any program."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Action = Literal[
    "live",  # start or stop
    "character",  # the one with the id in `value`; the next one without
    "face",  # copy my face, on or off
    "straight",  # fix where the character looks
    "mute",  # on or off
    "preset",  # the voice preset with the id in `value`
    "move",
    "mood",
    "camera",  # a saved or ready camera place
    "ground",
]
STREAMING = "Streaming"


class Hotkey(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: Action
    value: str | None = None  # what the action needs, for example the name of a move
    keys: str | None = None  # for example "Ctrl+Alt+1"; None while no keys are set


class ReminderSettings(BaseModel):
    """The slim list of all hotkeys at the side of the screen."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    keys: str | None = "Ctrl+Alt+K"
    side: Literal["left", "right"] = "right"
    see_through: Literal["little", "medium", "very"] = "medium"


def _suggested() -> dict[str, list[Hotkey]]:
    moves = ("wave", "shrug", "thumbs up", "facepalm", "big reveal")
    return {
        STREAMING: [
            Hotkey(action="live", keys="Ctrl+Alt+L"),
            Hotkey(action="character", keys="Ctrl+Alt+N"),
            Hotkey(action="face", keys="Ctrl+Alt+F"),
            Hotkey(action="straight"),
            Hotkey(action="mute", keys="Ctrl+Alt+M"),
            Hotkey(action="preset", value="normal", keys="Ctrl+Alt+0"),
            Hotkey(action="preset", value="giant", keys="Ctrl+Alt+G"),
            Hotkey(action="preset", value="robot", keys="Ctrl+Alt+R"),
            *(
                Hotkey(action="move", value=move, keys=f"Ctrl+Alt+{number}")
                for number, move in enumerate(moves, start=1)
            ),
            Hotkey(action="mood", value="happy", keys="Ctrl+Alt+H"),
            Hotkey(action="mood", value="angry", keys="Ctrl+Alt+J"),
        ]
    }


class HotkeySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on: bool = False  # nothing listens to the keyboard before the user wants it
    current: str = STREAMING  # the name of the set in use
    sets: dict[str, list[Hotkey]] = Field(default_factory=_suggested)
    reminder: ReminderSettings = ReminderSettings()

    @property
    def in_use(self) -> list[Hotkey]:
        return self.sets.get(self.current, [])
