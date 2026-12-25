"""A person's skeleton found in a rig, with the same bone names whatever tool made it.

Rotations are kept as turns away from the rest pose in world space, so a rig's own bone axes do
not matter.
"""

import re
from dataclasses import dataclass, field

import numpy as np

from characteranimator.figure.bone_names import FINGERS, canonical_name, vrm_bones
from characteranimator.figure.glb import Glb, ModelError
from characteranimator.figure.nodes import NodeTree

SIDES = ("Left", "Right")
REQUIRED = (
    *("Hips", "Spine", "Head"),
    *(
        side + bone
        for side in SIDES
        for bone in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")
    ),
)
TORSO = ("Spine", "Chest", "UpperChest")
# Loose parts hang from these. Extra bones elsewhere (arms, hands, face) are part of the rig.
CAN_CARRY_CLOTH = ("Hips", *TORSO, "Neck", "Head", "Shoulder", "UpperLeg", "LowerLeg")
FACE_WORDS = re.compile(
    r"(?i)eye|lid|brow|lip|mouth|cheek|jaw|chin|nose|nostril|tongue|teeth|temple|face|forehead"
)
SHORTEST_HAIR = 0.055  # of the character's height; shorter runs on a head work the face

__all__ = ["FINGERS", "REQUIRED", "SIDES", "TORSO", "Skeleton", "find_skeleton"]


@dataclass
class Skeleton:
    names: list[str]
    parent: list[int]  # -1 for none
    order: list[int]  # parents before children
    rest: np.ndarray  # where each bone starts, in the rest pose
    index: dict[str, int]
    nodes: list[int]  # the node of the file each bone is
    chains: list[list[int]] = field(default_factory=list)  # loose parts: cloth, hair

    def __len__(self) -> int:
        return len(self.names)

    def has(self, name: str) -> bool:
        return name in self.index

    def at(self, name: str) -> np.ndarray:
        """Where a bone is in the rest pose."""
        return self.rest[self.index[name]]

    def above(self, bone: int) -> list[int]:
        """Every bone this one hangs from, nearest first."""
        line = []
        while (bone := self.parent[bone]) >= 0:
            line.append(bone)
        return line

    def hangs_from(self) -> np.ndarray:
        """The bone each one follows. Those that hang from nothing follow the hips."""
        parent = np.array(self.parent)
        return np.where(parent < 0, self.index["Hips"], parent)


class _Finder:
    """Works out which joint is which bone."""

    def __init__(self, glb: Glb, tree: NodeTree, joints: list[int]):
        place = {node: i for i, node in enumerate(joints)}
        self.parent = [
            up if (up := tree.nearest(tree.parent.get(node), place)) is not None else -1
            for node in joints
        ]
        self.raw = [glb.json["nodes"][node].get("name", f"bone {node}") for node in joints]
        listed = vrm_bones(glb.json)
        self.ours = [
            listed.get(node) if listed else canonical_name(raw)
            for node, raw in zip(joints, self.raw, strict=True)
        ]
        self.index: dict[str, int] = {}
        for i, name in enumerate(self.ours):
            if name:
                self.index.setdefault(name, i)
        self._shoulders_that_are_arms()
        self._hips_above_the_legs()
        self._spine_between_hips_and_head()

    def _line_up(self, bone: int) -> list[int]:
        """A bone's ancestors, nearest first."""
        line = []
        while self.parent[bone] >= 0:
            bone = self.parent[bone]
            line.append(bone)
        return line

    def _name(self, bone: int, name: str) -> None:
        self.ours[bone] = name
        self.index[name] = bone

    def _shoulders_that_are_arms(self) -> None:
        """Rigs without collar bones often call the upper arm "shoulder"."""
        for side in SIDES:
            if f"{side}UpperArm" not in self.index and f"{side}Shoulder" in self.index:
                self._name(self.index.pop(f"{side}Shoulder"), f"{side}UpperArm")

    def _hips_above_the_legs(self) -> None:
        legs = [self.index.get(f"{side}UpperLeg") for side in SIDES]
        if "Hips" in self.index or None in legs:
            return
        left, right = (self._line_up(leg) for leg in legs)
        shared = next((bone for bone in left if bone in right), None)
        if shared is not None:
            self._name(shared, "Hips")

    def _spine_between_hips_and_head(self) -> None:
        """Spine bones are named in countless ways, so they are told by where they are."""
        top = self.index.get("Neck", self.index.get("Head"))
        hips = self.index.get("Hips")
        if top is None or hips is None:
            return
        line = self._line_up(top)
        if hips not in line:
            return
        inner = line[: line.index(hips)][::-1]
        for name in TORSO:
            if name in self.index:
                self.ours[self.index.pop(name)] = None
        if len(inner) > len(TORSO):
            inner = [inner[0], inner[len(inner) // 2], inner[-1]]
        for bone, name in zip(inner, TORSO, strict=False):
            self._name(bone, name)


def _all_joints(glb: Glb) -> list[int]:
    skinned = [node for skin in glb.json.get("skins") or [] for node in skin["joints"]]
    if not skinned:
        raise ModelError(
            f"{glb.path.name} has no skeleton, so it cannot move",
            "Use a rigged model (one with bones), exported with its skin",
        )
    return list(dict.fromkeys([*skinned, *vrm_bones(glb.json)]))


def find_skeleton(glb: Glb, tree: NodeTree) -> tuple[Skeleton, dict[int, int]]:
    """The skeleton, and which of its bones each joint node of the file follows.

    Files made of several pieces may repeat the skeleton for each: copies follow the first.
    """
    joints = _all_joints(glb)
    finder = _Finder(glb, tree, joints)
    missing = [name for name in REQUIRED if name not in finder.index]
    if missing:
        raise ModelError(
            f"{glb.path.name} is missing bones the animation needs: {', '.join(missing)}",
            "Rig it as a person with standard bone names (VRM, Mixamo or Unity style)",
        )

    def depth(i: int) -> int:
        return 0 if finder.parent[i] < 0 else 1 + depth(finder.parent[i])

    skeleton = Skeleton(
        names=[
            ours if ours and finder.index.get(ours) == i else raw
            for i, (ours, raw) in enumerate(zip(finder.ours, finder.raw, strict=True))
        ],
        parent=finder.parent,
        order=sorted(range(len(joints)), key=depth),
        rest=np.array([tree.world[node][:3, 3] for node in joints]),
        index=finder.index,
        nodes=joints,
    )
    follows = {node: finder.index.get(finder.ours[i] or "", i) for i, node in enumerate(joints)}
    skeleton.chains = _hanging_chains(skeleton, set(follows.values()))
    return skeleton, follows


def _hanging_chains(skeleton: Skeleton, used: set[int]) -> list[list[int]]:
    """Runs of two or more extra bones hanging off the body: coat tails, capes, ties, hair."""
    body = set(skeleton.index.values())
    holders = set(body)  # a body bone, or an extra bone on the way to one
    for bone in body:
        while (bone := skeleton.parent[bone]) >= 0:
            holders.add(bone)
    children: dict[int, list[int]] = {}
    for i, up in enumerate(skeleton.parent):
        children.setdefault(up, []).append(i)
    chains = []
    for start in skeleton.order:
        holder = skeleton.parent[start]
        if start in holders or holder not in body or start not in used:
            continue
        chain = [start]
        while len(children.get(chain[-1], [])) == 1:
            chain.append(children[chain[-1]][0])
        if len(chain) > 1 and _is_loose(skeleton, holder, chain):
            chains.append(chain)
    return chains


def _is_loose(skeleton: Skeleton, holder: int, chain: list[int]) -> bool:
    name = skeleton.names[holder]
    if not name.removeprefix("Left").removeprefix("Right").startswith(CAN_CARRY_CLOTH):
        return False
    lengths = np.linalg.norm(np.diff(skeleton.rest[chain], axis=0), axis=1)
    if lengths.min() < 1e-6 * max(lengths.max(), 1e-9) or lengths.max() == 0:
        return False
    if name not in ("Head", "Neck"):
        return not re.search(r"(?i)twist|helper|ik|breast|bust", skeleton.names[chain[0]])
    height = np.ptp(skeleton.rest, axis=0).max()
    works_face = any(FACE_WORDS.search(skeleton.names[bone]) for bone in chain)
    return not works_face and lengths.sum() > SHORTEST_HAIR * height
