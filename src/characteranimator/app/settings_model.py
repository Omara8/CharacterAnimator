"""All settings together: what is allowed, what is wrong in plain words, and how they combine."""

from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_core import ErrorDetails

from characteranimator.app.hotkey_settings import HotkeySettings
from characteranimator.config import (
    CameraPlace,
    DirectorSettings,
    ExportSettings,
    LiveViewSettings,
    OutputSettings,
    PerformanceSettings,
    SoundSettings,
    SpeechSettings,
    VoiceSettings,
)
from characteranimator.sound.effects import VoicePreset


class VideoSettings(BaseModel):
    """The sections a single video may change for itself."""

    model_config = ConfigDict(extra="forbid")

    output: OutputSettings = OutputSettings()
    director: DirectorSettings = DirectorSettings()
    export: ExportSettings = ExportSettings()
    voice: VoiceSettings = VoiceSettings()
    sound: SoundSettings = SoundSettings()
    speech: SpeechSettings = SpeechSettings()
    performance: PerformanceSettings = PerformanceSettings()


class AppSettings(VideoSettings):
    """The whole of config.yaml with every default filled in. Unknown sections are kept."""

    model_config = ConfigDict(extra="allow")

    tools: dict[str, str | None] = {}
    videos_folder: str | None = None
    ai_folder: str | None = None  # the voice engine, and the models that speak and listen
    puppet: str | None = None  # the character used when a video does not name one
    voice_presets: dict[str, VoicePreset] = {}  # the user's own, and ready-made ones they tuned
    hotkeys: HotkeySettings = HotkeySettings()
    live_character: str | None = None  # by id; none means the usual one
    live_preset: str | None = None  # the id of a voice preset; none means the normal voice
    live_recording: str | None = None  # the last one played on the Live screen
    live_microphone: str | None = None  # by name; none means the one Windows uses
    live_camera: Literal["nothing", "webcam", "phone"] = "nothing"  # what drives the live face
    live_webcam: str | None = None  # by name; none means the first one
    live_phone_side: Literal["front", "back"] = "front"  # which camera of the phone
    live_mirror: bool = True  # the character moves like a mirror image of the user
    live_face_strength: float = Field(default=1.0, ge=0.3, le=2.0)
    cameras: dict[str, CameraPlace] = {}  # the places the user saved, by name
    live_view: LiveViewSettings = LiveViewSettings()
    first_start_done: bool = False  # the welcome screens are shown until this is true

    @property
    def character_for_live(self) -> str | None:
        """The one chosen for Live, else the one that videos use."""
        return self.live_character or self.puppet


PLAIN_NAMES = {
    "output.width": "The width",
    "output.height": "The height",
    "output.fps": "The frame rate",
    "puppet": "The character",
    "speech.model": "The speech model",
    "voice.language": "The language of the voice",
    "voice.speed": "The speed of the voice",
    "voice.loudness_lufs": "The loudness of the voice",
}
PLAIN_MESSAGES = {
    "extra_forbidden": "is not a setting the app knows",
    "int_type": "must be a whole number",
    "int_parsing": "must be a whole number",
    "int_from_float": "must be a whole number",
    "float_type": "must be a number",
    "float_parsing": "must be a number",
    "bool_type": "must be true or false",
    "bool_parsing": "must be true or false",
    "string_type": "must be text",
    "dict_type": "must be a list of name: value pairs",
    "model_type": "must be a list of name: value pairs",
}


def problems_in(settings: dict, model: type[BaseModel] = AppSettings) -> list[str]:
    """What is wrong with some settings, one sentence each. Empty when all is well."""
    try:
        model.model_validate(_without_blanks(settings))
    except ValidationError as error:
        return [_in_plain_words(detail) for detail in error.errors()]
    return []


def with_defaults(settings: dict) -> AppSettings:
    return AppSettings.model_validate(_without_blanks(settings))


def merged(settings: dict, overrides: dict) -> dict:
    """`settings` with every value that `overrides` names replaced. Neither input changes."""
    result = deepcopy(settings)
    for key, value in overrides.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = merged(current, value)
        else:
            result[key] = deepcopy(value)
    return result


def value_at(settings: dict, key: str) -> Any:
    """The value at a dotted key such as `output.fps`, or None when it is not there."""
    value: Any = settings
    for part in key.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def with_value(settings: dict, key: str, value: Any) -> dict:
    """A copy of `settings` with the value at a dotted key changed."""
    for part in reversed(key.split(".")):
        value = {part: value}
    return merged(settings, value)


def without_value(settings: dict, key: str) -> dict:
    """A copy of `settings` in which a dotted key is not set."""
    result = deepcopy(settings)
    parent, _, name = key.rpartition(".")
    section = value_at(result, parent) if parent else result
    if isinstance(section, dict):
        section.pop(name, None)
    return result


def _without_blanks(settings: dict) -> dict:
    """A section with nothing under it (`output:`) counts as left out."""
    return {key: value for key, value in settings.items() if value is not None}


def _in_plain_words(detail: ErrorDetails) -> str:
    key = ".".join(str(part) for part in detail["loc"])
    message = PLAIN_MESSAGES.get(
        detail["type"], detail["msg"].replace("Input should be", "must be")
    )
    name = PLAIN_NAMES.get(key, f"'{key}'")
    return f"{name} {message}"
