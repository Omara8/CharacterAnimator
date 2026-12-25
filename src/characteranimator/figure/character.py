"""Loads any rigged person from a GLB file and brings it to one size, upright and facing us.

Files differ in units, in which way is forward, and in how many pieces they are made of. Everything
after this module sees one skeleton and one set of parts, standing on the ground at the origin.
"""

from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from characteranimator.figure.clips import ClipReader, OwnClips
from characteranimator.figure.glb import Glb, ModelError
from characteranimator.figure.maths import frame
from characteranimator.figure.meshes import Part, PartLoader
from characteranimator.figure.nodes import NodeTree
from characteranimator.figure.proportions import MODEL_HEIGHT, Proportions, measure
from characteranimator.figure.skeleton import Skeleton, find_skeleton


@dataclass(frozen=True)
class Character:
    glb: Glb  # for its pictures
    skeleton: Skeleton
    parts: list[Part]
    proportions: Proportions
    clips: OwnClips = OwnClips()

    def shape_names(self) -> set[str]:
        """Every face shape that moves something."""
        return {n for part in self.parts for n, shape in part.shapes.items() if len(shape.rows)}


def _facing(skeleton: Skeleton) -> np.ndarray:
    """The quarter-turns that make the character upright and face +Z, whichever way it was."""
    up = skeleton.at("Head") - (skeleton.at("LeftFoot") + skeleton.at("RightFoot")) / 2
    left = skeleton.at("LeftUpperArm") - skeleton.at("RightUpperArm")
    straight_up, straight_left = np.zeros(3), np.zeros(3)
    straight_up[np.abs(up).argmax()] = np.sign(up[np.abs(up).argmax()])
    left = left * (straight_up == 0)
    straight_left[np.abs(left).argmax()] = np.sign(left[np.abs(left).argmax()])
    return (frame(straight_left, straight_up)).T


def _placed(part: Part, turn: np.ndarray, scale: float, shift: np.ndarray) -> Part:
    return replace(
        part,
        position=(part.position @ turn.T * scale + shift).astype("f4"),
        normal=(part.normal @ turn.T).astype("f4"),
        shapes={
            name: replace(
                shape,
                move=(shape.move @ turn.T * scale).astype("f4"),
                turn=None if shape.turn is None else (shape.turn @ turn.T).astype("f4"),
            )
            for name, shape in part.shapes.items()
        },
    )


def load_character(path: Path) -> Character:
    glb = Glb(path)
    tree = NodeTree(glb.json)
    skeleton, follows = find_skeleton(glb, tree)
    parts = list(PartLoader(glb, tree, follows, skeleton.index["Hips"]).load())
    if not parts:
        raise ModelError(f"{glb.path.name} has no surfaces to draw", "Export the mesh with the rig")
    turn = _facing(skeleton)
    heights = np.concatenate([part.position @ turn[1] for part in parts])
    ground, top = float(heights.min()), float(heights.max())
    if top - ground < 1e-6:
        raise ModelError(f"{glb.path.name} is completely flat", "Export the model again")
    scale = MODEL_HEIGHT / (top - ground)
    hips = turn @ skeleton.at("Hips") * scale
    shift = np.array([-hips[0], -ground * scale, -hips[2]])
    parts = [_placed(part, turn, scale, shift) for part in parts]
    skeleton = replace(skeleton, rest=skeleton.rest @ turn.T * scale + shift)
    clips = ClipReader(glb, tree, skeleton, turn, scale).read()
    return Character(glb, skeleton, parts, measure(skeleton, parts), clips)
