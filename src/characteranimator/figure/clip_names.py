"""What the animations inside a character's file are called, and which of them is its idle."""

import re
from dataclasses import dataclass
from pathlib import Path

from characteranimator.figure.glb import read_description

IDLE = re.compile(r"idle|breath")
SHORTEST_S = 0.1  # a file often holds a single pose as an "animation"


@dataclass(frozen=True)
class Listed:
    name: str
    animation: dict  # as the file describes it
    start: float
    end: float

    @property
    def is_idle(self) -> bool:
        return bool(IDLE.search(self.name))


def _readable(name: str) -> str:
    """`Armature|Big_Bow` is written `[big bow]` in a script."""
    words = re.sub(r"[\[\]_.\s]+", " ", name.rpartition("|")[2])
    return words.strip().lower()


def _times(gltf: dict, animation: dict) -> tuple[float, float]:
    inputs = [gltf["accessors"][sampler["input"]] for sampler in animation["samplers"]]
    return (
        min((spec.get("min", [0.0])[0] for spec in inputs), default=0.0),
        max((spec.get("max", [0.0])[0] for spec in inputs), default=0.0),
    )


def list_animations(gltf: dict) -> list[Listed]:
    """Every animation long enough to see, each with a name of its own."""
    listed: dict[str, Listed] = {}
    for number, animation in enumerate(gltf.get("animations", []), start=1):
        start, end = _times(gltf, animation)
        if end - start < SHORTEST_S:
            continue
        plain = name = _readable(animation.get("name", "")) or f"animation {number}"
        copies = 1
        while name in listed:
            copies += 1
            name = f"{plain} {copies}"
        listed[name] = Listed(name, animation, start, end)
    return list(listed.values())


def idle_of(listed: list[Listed]) -> Listed | None:
    """The one that plays all the time."""
    return next((one for one in listed if one.is_idle), None)


def own_moves(glb_file: Path) -> tuple[str, ...]:
    """The moves a file brings along, without reading its meshes and pictures."""
    listed = list_animations(read_description(glb_file))
    idle = idle_of(listed)
    return tuple(one.name for one in listed if one is not idle)
