"""Reads the named expressions of VRM characters: each is a mix of the meshes' own shapes."""

from collections.abc import Iterator
from typing import NamedTuple

# VRM 0 preset -> VRM 1 name.
OLD_NAMES = {
    "a": "aa",
    "i": "ih",
    "u": "ou",
    "e": "ee",
    "o": "oh",
    "blink_l": "blinkLeft",
    "blink_r": "blinkRight",
    "joy": "happy",
    "sorrow": "sad",
}


class Ingredient(NamedTuple):
    expression: str
    mesh: int
    target: int
    amount: float


def vrm_expressions(gltf: dict) -> Iterator[Ingredient]:
    extensions = gltf.get("extensions", {})
    if "VRMC_vrm" in extensions:
        presets = extensions["VRMC_vrm"].get("expressions", {}).get("preset", {})
        for name, expression in presets.items():
            for bind in expression.get("morphTargetBinds") or []:
                mesh = gltf["nodes"][bind["node"]]["mesh"]
                yield Ingredient(name, mesh, bind["index"], bind.get("weight", 1.0))
    elif "VRM" in extensions:
        groups = extensions["VRM"].get("blendShapeMaster", {}).get("blendShapeGroups", [])
        for group in groups:
            preset = group.get("presetName", "")
            for bind in group.get("binds") or []:
                name = OLD_NAMES.get(preset, preset)
                yield Ingredient(name, bind["mesh"], bind["index"], bind["weight"] / 100)
