"""Project location and the optional config.yaml."""

from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field

from characteranimator import places
from characteranimator.system_folders import system_videos_folder

PROJECT_ROOT = places.DATA_ROOT  # the user's files; what comes with the program is elsewhere
CONFIG_FILE = PROJECT_ROOT / "config.yaml"


def load_config(path: Path = CONFIG_FILE) -> dict:
    """Read config.yaml. A missing or empty file means no settings."""
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain settings as key: value pairs at the top level")
    return data


def tool_paths(config: dict) -> dict[str, str]:
    """The `tools:` section of the config: tool name -> file or folder the user chose."""
    tools = config.get("tools") or {}
    if not isinstance(tools, dict):
        raise ValueError("config.yaml: 'tools' must be a list of name: path pairs")
    return {str(name): str(location) for name, location in tools.items() if location}


def videos_dir(config: dict, project_root: Path) -> Path:
    """Where the video folders live: `videos_folder` in config.yaml, or else the usual place.

    That is videos/ in the project, and for a packaged program a folder among the user's videos.
    A relative path starts at the project folder.
    """
    chosen = config.get("videos_folder")
    if not chosen and places.IS_PACKAGED:
        return (system_videos_folder() / places.NAME).resolve()
    return (project_root / (chosen or "videos")).resolve()


class OutputSettings(BaseModel):
    """The `output:` section of config.yaml. Every field has a default."""

    model_config = ConfigDict(extra="forbid")

    width: int = Field(1920, ge=64, le=7680, multiple_of=2)  # video needs even sizes
    height: int = Field(1080, ge=64, le=4320, multiple_of=2)
    fps: int = Field(60, ge=1, le=120)
    # How tall the figure is drawn (a fraction of the frame height) and the gap under it. When
    # left out, they come from the puppet's `body` (full or upper), see puppet/geometry.py.
    character_height: float | None = None
    bottom_margin: float | None = None
    anchor_x: float = 0.5


def output_settings(config: dict) -> OutputSettings:
    return OutputSettings.model_validate(config.get("output") or {})


class DirectorSettings(BaseModel):
    """The `director:` section of config.yaml: every tunable of the animation."""

    model_config = ConfigDict(extra="forbid")

    shape_openness: dict[str, float] = {
        "X": 0.0,
        "A": 0.0,
        "B": 0.33,
        "C": 0.66,
        "E": 0.66,
        "F": 0.66,
        "D": 1.0,
        "G": 1.0,
        "H": 1.0,
    }
    mouth_lead_ms: float = 70.0
    mouth_smooth_ms: float = 35.0
    mouth_hysteresis: float = 0.06
    mouth_min_hold_frames: int = 2
    loudness_floor: float = 0.85
    pose_transition_s: float = 0.4
    anticipation_s: float = 0.08
    crossfade_frames: int = 3
    stressed_word_letters: int = 7
    pause_s: float = 0.3
    nod_fraction: float = 0.25
    gesture_gap_s: float = 2.2
    gesture_s: float = 0.9
    gesture_shoulder_fraction: float = 0.08
    gesture_elbow_fraction: float = 0.18
    weight_shift_min_s: float = 2.0
    weight_shift_max_s: float = 5.0
    weight_shift_fraction: float = 0.6
    speech_bob_fraction: float = 0.2
    speech_tilt_fraction: float = 0.35
    arm_drift_fraction: float = 0.04
    right_lag_s: float = 0.04
    breath_fraction: float = 0.8
    blink_min_s: float = 2.0
    blink_max_s: float = 6.0
    blink_duration_s: float = 0.12
    breathing_hz: float = 0.25
    sway_fraction: float = 0.12
    # How much each part of the body is given life on top of the poses: 1 = as designed,
    # 0 = held still, above 1 = exaggerated. Pose tags still move whatever they name.
    head_motion: float = Field(1.0, ge=0)  # nods, speech bob, tilt, sway
    torso_motion: float = Field(1.0, ge=0)  # weight shift, breathing
    arm_motion: float = Field(1.0, ge=0)  # gestures, drift
    cape_motion: float = Field(1.0, ge=0)  # cape swing
    cape_gain: float = 40.0
    cape_hz: float = 1.2
    cape_damping: float = 0.35
    seed: int = 20260


def director_settings(config: dict) -> DirectorSettings:
    return DirectorSettings.model_validate(config.get("director") or {})


class ExportSettings(BaseModel):
    """The `export:` section of config.yaml."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["video", "file", "resolve-new", "resolve-open"] = "file"
    strict: bool = False
    project_name: str | None = None


def export_settings(config: dict) -> ExportSettings:
    return ExportSettings.model_validate(config.get("export") or {})


class VoiceSettings(BaseModel):
    """The `voice:` section of config.yaml: how a voice is made when there is no recording."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = None  # the voice model's id; None = the voice engine's default
    voice: str | None = None  # a saved voice's id
    sample: str | None = None  # or a sound file to copy the voice from
    sample_text: str | None = None  # what is said in the sample
    language: str = "English"
    speed: float = Field(1.0, gt=0.25, lt=4)
    loudness_lufs: float = Field(-15.0, ge=-40, le=-5)  # the level of the finished voice track


def voice_settings(config: dict) -> VoiceSettings:
    return VoiceSettings.model_validate(config.get("voice") or {})


class SoundSettings(BaseModel):
    """The `sound:` section of config.yaml: what happens to the finished voice of a video."""

    model_config = ConfigDict(extra="forbid")

    preset: str | None = None  # the id of a voice preset; None = the voice as it is
    inside: bool = False  # a see-through video also carries the voice; else it is only beside it


def sound_settings(config: dict) -> SoundSettings:
    return SoundSettings.model_validate(config.get("sound") or {})


class SpeechSettings(BaseModel):
    """The `speech:` section of config.yaml: how a recording is turned into words and times."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = None  # a model name or folder; None = the largest one in the AI folder
    language: str | None = None  # None = detect it
    device: Literal["auto", "graphics card", "processor"] = "auto"


def speech_settings(config: dict) -> SpeechSettings:
    return SpeechSettings.model_validate(config.get("speech") or {})


WIDEST_ANGLE = 70  # degrees; further round, the face is lost
LEAST_BESIDE_SCREEN = 25


class CameraPlace(BaseModel):
    """Where a camera stands. It can be saved under a name in the `cameras:` section."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # Degrees. 0 is straight ahead; above 0 the camera stands at the character's own left.
    camera_angle: int = Field(0, ge=-WIDEST_ANGLE, le=WIDEST_ANGLE)
    camera_height: int = Field(0, ge=-20, le=30)  # degrees; above 0 it looks down
    camera_zoom: float = Field(1.0, ge=0.6, le=1.6)  # 2 shows everything twice as large


# The places that are always there, whatever is saved.
READY_CAMERAS = {
    "center": CameraPlace(),
    "left": CameraPlace(camera_angle=35),
    "right": CameraPlace(camera_angle=-35),
}


def camera_places(config: dict) -> dict[str, CameraPlace]:
    """Every place a script can ask for, by name: the ready ones, then the saved ones."""
    saved = config.get("cameras") or {}
    return READY_CAMERAS | {
        name: CameraPlace.model_validate(place) for name, place in saved.items()
    }


class ViewSettings(CameraPlace):
    """How much of a 3D character is shown, from where, and where it looks. For videos and live."""

    body: Literal["full", "torso"] = "full"
    camera_moves: Literal["still", "gentle", "dynamic"] = "still"
    looks_at: Literal["camera", "screen"] = "camera"  # the screen is straight ahead
    microphone: bool = False  # on an arm in front of the character, who then stays on the spot

    @property
    def place(self) -> CameraPlace:
        return CameraPlace(**{name: getattr(self, name) for name in CameraPlace.model_fields})

    def seen_from(self, place: CameraPlace) -> Self:
        return self.model_copy(update=place.model_dump())

    @property
    def bearing(self) -> int:
        """The angle the camera really has: beside the screen the character looks at."""
        if self.looks_at == "camera" or abs(self.camera_angle) >= LEAST_BESIDE_SCREEN:
            return self.camera_angle
        return -LEAST_BESIDE_SCREEN if self.camera_angle < 0 else LEAST_BESIDE_SCREEN

    @property
    def microphone_side(self) -> int:
        """1 at the character's own left, -1 at its right, 0 without one. Away from the camera."""
        if not self.microphone:
            return 0
        return -1 if self.bearing > 0 else 1


class LiveViewSettings(ViewSettings):
    """The `live_view:` section of config.yaml."""

    body: Literal["full", "torso", "shoulders"] = "torso"
    # While a camera films the user, the character's camera stands where that one does.
    from_my_camera: bool = True

    def filmed_from(self, angle: float, height: float) -> "FilmedLikeUser":
        """The same view from the place of the user's camera, in degrees. The character looks
        ahead, not at it."""
        place = {"camera_angle": angle, "camera_height": height, "looks_at": "screen"}
        return FilmedLikeUser.model_construct(**self.model_dump() | place)


class FilmedLikeUser(LiveViewSettings):
    """A view from exactly the place of the user's camera, also when that is nearly in front."""

    @property
    def bearing(self) -> float:
        return self.camera_angle


CENTERED = {"camera_angle": 0, "camera_height": 0, "looks_at": "camera"}


def with_camera_choice(changes: dict[str, object]) -> dict[str, object]:
    """Changes of `live_view:` with what follows from them: the user's camera counts until a place
    is chosen by hand, and without such a camera the view is centered."""
    if changes.get("from_my_camera"):
        return CENTERED | changes
    if changes.keys() & CENTERED.keys():
        return {"from_my_camera": False} | changes
    return changes


class PerformanceSettings(ViewSettings):
    """The `performance:` section of config.yaml: how a 3D character is staged and filmed."""

    # See-through, to lay over other footage, or a finished video on one plain colour.
    background: Literal["transparent", "green", "blue"] = "transparent"
    # A small box in one corner, with the feet planted, or the whole picture.
    corner: Literal["none", "top left", "top right", "bottom left", "bottom right"] = "none"
    corner_size: float = Field(0.4, ge=0.15, le=1)  # the box's height, as a share of the video's
    roam: float = Field(1.0, ge=0, le=2)  # how far the character walks about; 0 = on the spot
    walk_in: bool = False  # enter before the voice starts; not in a transparent video
    seed: int = 7  # another number gives another take

    @property
    def is_transparent(self) -> bool:
        return self.background == "transparent"

    @property
    def in_corner(self) -> bool:
        return self.corner != "none"

    @property
    def stands_still(self) -> bool:
        return self.body == "torso" or self.in_corner or self.microphone


def performance_settings(config: dict) -> PerformanceSettings:
    return PerformanceSettings.model_validate(config.get("performance") or {})
