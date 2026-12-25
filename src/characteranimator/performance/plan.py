"""The plan for a performance: which move, mood, step and shot happens when. Saved as JSON.

It holds decisions only. The planner writes it, the app can show and edit it, and the body, the
face and the camera carry it out.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class PlannedMove:
    name: str
    time: float
    second: float | None
    size: float  # 1 = as written; louder words get bigger moves
    mirrored: bool
    word: str
    reason: str


@dataclass(frozen=True)
class PlannedClip:
    """An animation from the character's own file."""

    name: str
    time: float


@dataclass(frozen=True)
class Relax:
    """The hands go back to a resting stance."""

    time: float
    left: str
    right: str


@dataclass(frozen=True)
class Stance:
    """How the body carries itself for a phrase, under all the moves."""

    time: float
    forward: float
    side: float
    twist: float
    hip: float
    head_turn: float
    head_tilt: float


@dataclass(frozen=True)
class Walk:
    """Set off at `time` for a spot on the floor, ending turned by `facing` (0 = the viewer)."""

    time: float
    x: float
    z: float
    facing: float = 0.0


@dataclass(frozen=True)
class Mood:
    time: float
    name: str


@dataclass(frozen=True)
class Shot:
    """A camera cut and the slow move that follows it. Positions are relative to the character."""

    time: float
    eye_from: tuple[float, float, float]
    eye_to: tuple[float, float, float]
    target_from: tuple[float, float, float]
    target_to: tuple[float, float, float]
    lens_from: float
    lens_to: float
    follows: bool = True
    sway: float = 0.0  # how much the camera floats about: 0 = not at all, 1 = gently


@dataclass(frozen=True)
class Look:
    """From `time` on the character looks into the camera, or at the screen straight ahead."""

    time: float
    at: Literal["camera", "screen"]


@dataclass
class Plan:
    fps: int
    duration: float
    lead_s: float
    seed: int
    moves: list[PlannedMove] = field(default_factory=list)
    relaxes: list[Relax] = field(default_factory=list)
    stances: list[Stance] = field(default_factory=list)
    walks: list[Walk] = field(default_factory=list)
    moods: list[Mood] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)
    clips: list[PlannedClip] = field(default_factory=list)
    looks: list[Look] = field(default_factory=list)  # empty: always into the camera

    @property
    def frames(self) -> int:
        return round(self.duration * self.fps)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Plan":
        data = json.loads(path.read_text(encoding="utf-8"))
        kinds = {
            "moves": PlannedMove,
            "relaxes": Relax,
            "stances": Stance,
            "walks": Walk,
            "moods": Mood,
            "shots": Shot,
            "clips": PlannedClip,
            "looks": Look,
        }
        for name, kind in kinds.items():
            data[name] = [kind(**item) for item in data.get(name, [])]
        return cls(**data)
