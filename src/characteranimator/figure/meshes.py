"""Turns the meshes of a GLB into parts ready to be drawn, all in one space and on one skeleton."""

from collections.abc import Iterator
from dataclasses import dataclass, field

import numpy as np

from characteranimator.figure.expressions import vrm_expressions
from characteranimator.figure.glb import Glb
from characteranimator.figure.nodes import NodeTree

MOVED_AT_LEAST = 1e-4  # of the part's own size; smaller moves cannot be seen
BONES_PER_POINT = 4


@dataclass(frozen=True)
class Finish:
    """How a surface answers light."""

    gloss: float = 0.0
    rim: float = 1.0
    ambient: float = 1.0


# Word in a mesh or material name -> finish. The first match wins.
FINISHES = (
    (("eye", "cornea", "iris"), Finish(gloss=0.9)),
    (("teeth", "tongue"), Finish(gloss=0.35)),
    (("lining", "inside", "under"), Finish(rim=0.0, ambient=0.55)),
    (("head", "face"), Finish(gloss=0.05)),
    (("coat",), Finish(rim=0.3)),
)
NOT_EYES = ("eyebrow", "eyelash", "eyeline")


def finish_for(name: str) -> Finish:
    text = name.lower()
    if any(word in text for word in NOT_EYES):
        return Finish()
    return next((f for words, f in FINISHES if any(w in text for w in words)), Finish())


@dataclass(frozen=True)
class Paint:
    """What a surface looks like. Textures are numbers in the file's texture list."""

    base_color: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0)
    base_texture: int | None = None
    glow_texture: int | None = None
    relief_texture: int | None = None  # small bumps, such as stitches, that only the light shows
    relief_depth: float = 1.0
    unlit: bool = False
    cutout: bool = False
    double_sided: bool = False


@dataclass(frozen=True)
class Shape:
    """One face shape: which points move, and by how much."""

    rows: np.ndarray
    move: np.ndarray
    turn: np.ndarray | None


@dataclass
class Part:
    name: str
    position: np.ndarray
    normal: np.ndarray
    uv: np.ndarray
    joint: np.ndarray  # bones of the skeleton, four per point
    weight: np.ndarray
    triangles: np.ndarray
    finish: Finish
    paint: Paint
    shapes: dict[str, Shape] = field(default_factory=dict)

    def main_bone(self) -> np.ndarray:
        """The bone each point follows most."""
        return self.joint[np.arange(len(self.joint)), self.weight.argmax(axis=1)]


def _flat_normals(position: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Smooth normals worked out from the triangles, for models exported without any."""
    corner = triangles.reshape(-1, 3)
    a, b, c = (position[corner[:, i]] for i in range(3))
    face = np.cross(b - a, c - a)
    normal = np.zeros_like(position)
    for i in range(3):
        np.add.at(normal, corner[:, i], face)
    return _units(normal)


def _units(rows: np.ndarray) -> np.ndarray:
    return rows / np.maximum(np.linalg.norm(rows, axis=1, keepdims=True), 1e-12)


def _paint(material: dict) -> Paint:
    surface = material.get("pbrMetallicRoughness", {})
    return Paint(
        base_color=tuple(surface.get("baseColorFactor", (1.0, 1.0, 1.0, 1.0))),
        base_texture=surface.get("baseColorTexture", {}).get("index"),
        glow_texture=material.get("emissiveTexture", {}).get("index"),
        relief_texture=material.get("normalTexture", {}).get("index"),
        relief_depth=material.get("normalTexture", {}).get("scale", 1.0),
        unlit="KHR_materials_unlit" in material.get("extensions", {}),
        cutout=material.get("alphaMode", "OPAQUE") != "OPAQUE",
        double_sided=material.get("doubleSided", False),
    )


def _uv(material: dict, uv: np.ndarray) -> np.ndarray:
    """Texture places, moved the way the material asks for (used by packed textures)."""
    texture = material.get("pbrMetallicRoughness", {}).get("baseColorTexture", {})
    moved = texture.get("extensions", {}).get("KHR_texture_transform", {})
    return uv * np.array(moved.get("scale", (1, 1)), "f4") + np.array(
        moved.get("offset", (0, 0)), "f4"
    )


def target_names(mesh: dict, primitive: dict) -> list[str]:
    """What the face shapes of a mesh are called."""
    extras = {**(primitive.get("extras") or {}), **(mesh.get("extras") or {})}
    count = len(primitive.get("targets", []))
    return extras.get("targetNames") or [f"shape {i}" for i in range(count)]


class _Reader:
    """Reads one primitive, keeping only the points its triangles use."""

    def __init__(self, glb: Glb, primitive: dict):
        self._glb = glb
        self._attributes = primitive["attributes"]
        count = glb.json["accessors"][self._attributes["POSITION"]]["count"]
        if "indices" in primitive:
            triangles = glb.accessor(primitive["indices"]).ravel()
        else:
            triangles = np.arange(count)
        self._rows, triangles = np.unique(triangles, return_inverse=True)
        self.triangles = triangles.astype("u4")

    def __len__(self) -> int:
        return len(self._rows)

    def has(self, name: str) -> bool:
        return name in self._attributes

    def rows(self, accessor: int) -> np.ndarray:
        return self._glb.accessor(accessor)[self._rows].astype("f4")

    def read(self, name: str, width: int) -> np.ndarray:
        if not self.has(name):
            return np.zeros((len(self), width), "f4")
        return self.rows(self._attributes[name])[:, :width]

    def joints_and_weights(self) -> tuple[np.ndarray, np.ndarray]:
        """The four strongest bones per point, sharing out a total of 1."""
        sets = [i for i in range(4) if self.has(f"JOINTS_{i}") and self.has(f"WEIGHTS_{i}")]
        if not sets:
            return np.zeros((len(self), 4), int), np.zeros((len(self), 4), "f4")
        joint = np.hstack([self.read(f"JOINTS_{i}", 4) for i in sets]).astype(int)
        weight = np.hstack([self.read(f"WEIGHTS_{i}", 4) for i in sets])
        strongest = np.argsort(-weight, axis=1, kind="stable")[:, :BONES_PER_POINT]
        joint = np.take_along_axis(joint, strongest, 1)
        weight = np.take_along_axis(weight, strongest, 1)
        return joint, weight / np.maximum(weight.sum(axis=1, keepdims=True), 1e-9)


class PartLoader:
    """`follows` says which bone of the skeleton each joint node moves with."""

    def __init__(self, glb: Glb, tree: NodeTree, follows: dict[int, int], hips: int):
        self._glb, self._tree, self._follows, self._hips = glb, tree, follows, hips
        self._mixes: dict[int, list[tuple[str, int, float]]] = {}
        for mix in vrm_expressions(glb.json):
            self._mixes.setdefault(mix.mesh, []).append((mix.expression, mix.target, mix.amount))

    def load(self) -> Iterator[Part]:
        for number, node in enumerate(self._glb.json["nodes"]):
            if "mesh" in node and number in self._tree.shown:
                for primitive in self._glb.json["meshes"][node["mesh"]]["primitives"]:
                    if primitive.get("mode", 4) == 4:  # triangles
                        yield self._part(number, node, primitive)

    def _part(self, number: int, node: dict, primitive: dict) -> Part:
        gltf, reader = self._glb.json, _Reader(self._glb, primitive)
        mesh = gltf["meshes"][node["mesh"]]
        material = gltf["materials"][primitive["material"]] if "material" in primitive else {}
        joint, weight, to_world = self._binding(number, node, reader)
        turn = to_world[:, :3, :3]
        position = reader.read("POSITION", 3)
        triangles = reader.triangles
        placed = np.einsum("pij,pj->pi", turn, position) + to_world[:, :3, 3]
        if np.linalg.det(turn[0]) < 0:  # a mirrored copy: keep its outside facing out
            triangles = triangles.reshape(-1, 3)[:, ::-1].ravel()
        if reader.has("NORMAL"):
            normal = _units(np.einsum("pij,pj->pi", turn, reader.read("NORMAL", 3)))
        else:
            normal = _flat_normals(placed, triangles)
        part = Part(
            name=mesh.get("name", ""),
            position=placed.astype("f4"),
            normal=normal.astype("f4"),
            uv=_uv(material, reader.read("TEXCOORD_0", 2)).astype("f4"),
            joint=joint,
            weight=weight,
            triangles=triangles.astype("u4"),
            finish=finish_for(f"{mesh.get('name', '')} {material.get('name', '')}"),
            paint=_paint(material),
        )
        self._add_shapes(part, node, mesh, primitive, reader, turn)
        return part

    def _binding(self, number: int, node: dict, reader: _Reader):
        """Bones and weights per point, and a matrix per point that puts it in the scene."""
        count = len(reader)
        if "skin" not in node:
            holder = self._tree.nearest(number, self._follows)
            joint = np.full((count, BONES_PER_POINT), self._hips if holder is None else holder)
            weight = np.tile(np.eye(1, BONES_PER_POINT, dtype="f4"), (count, 1))
            return joint, weight, np.broadcast_to(self._tree.world[number], (count, 4, 4))
        skin = self._glb.json["skins"][node["skin"]]
        nodes = np.array(skin["joints"])
        carry = np.array([self._tree.world[n] for n in nodes])
        if "inverseBindMatrices" in skin:
            bind = self._glb.accessor(skin["inverseBindMatrices"]).astype(float)
            carry = carry @ bind.reshape(-1, 4, 4).transpose(0, 2, 1)
        joint, weight = reader.joints_and_weights()
        loose = weight.sum(axis=1) < 0.5
        weight[loose] = np.eye(1, BONES_PER_POINT, dtype="f4")
        to_world = np.einsum("pk,pkij->pij", weight, carry[joint])
        bones = np.array([self._follows[int(n)] for n in nodes])[joint]
        bones[loose] = self._hips
        return bones, weight, to_world

    def _add_shapes(
        self,
        part: Part,
        node: dict,
        mesh: dict,
        primitive: dict,
        reader: _Reader,
        turn: np.ndarray,
    ) -> None:
        targets = primitive.get("targets", [])
        if not targets:
            return
        names = target_names(mesh, primitive)
        moves = [
            np.einsum("pij,pj->pi", turn, reader.rows(t["POSITION"]))
            if "POSITION" in t
            else np.zeros_like(part.position)
            for t in targets
        ]
        turns = [
            np.einsum("pij,pj->pi", turn, reader.rows(t["NORMAL"])) if "NORMAL" in t else None
            for t in targets
        ]
        size = float(np.ptp(part.position, axis=0).max())
        for name, move, tilt in zip(names, moves, turns, strict=False):
            part.shapes[name] = _shape(move, tilt, size)
        mixes: dict[str, np.ndarray] = {}
        for name, target, amount in self._mixes.get(node["mesh"], []):
            mixes[name] = mixes.get(name, 0) + moves[target] * amount
        for name, move in mixes.items():
            part.shapes.setdefault(name, _shape(move, None, size))
        for move, amount in zip(
            moves, node.get("weights") or mesh.get("weights") or [], strict=False
        ):
            part.position += (move * amount).astype("f4")


def _shape(move: np.ndarray, turn: np.ndarray | None, size: float) -> Shape:
    rows = np.nonzero(np.abs(move).max(axis=1) > MOVED_AT_LEAST * size * 0.01)[0]
    return Shape(rows, move[rows].astype("f4"), None if turn is None else turn[rows].astype("f4"))
