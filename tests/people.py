"""Builds small rigged people as GLB files: different sizes, bone names, units and rig habits."""

import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

SIDES = {"Left": 1, "Right": -1}
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
MIXAMO = {
    "Chest": "Spine1",
    "UpperChest": "Spine2",
    "UpperArm": "Arm",
    "LowerArm": "ForeArm",
    "UpperLeg": "UpLeg",
    "LowerLeg": "Leg",
    "Toes": "ToeBase",
}
UNREAL = {
    "Hips": "pelvis",
    "Spine": "spine_01",
    "Chest": "spine_02",
    "UpperChest": "spine_03",
    "Neck": "neck_01",
    "Head": "head",
    "Shoulder": "clavicle",
    "UpperArm": "upperarm",
    "LowerArm": "lowerarm",
    "UpperLeg": "thigh",
    "LowerLeg": "calf",
    "Toes": "ball",
}
BLENDER = {
    "Hips": "DEF-spine",
    "Spine": "DEF-spine.001",
    "Chest": "DEF-spine.002",
    "UpperChest": "DEF-spine.003",
    "Neck": "DEF-spine.004",
    "Head": "DEF-spine.006",
    "UpperArm": "upper_arm",
    "LowerArm": "forearm",
    "UpperLeg": "thigh",
    "LowerLeg": "shin",
    "Toes": "toe",
}


def _split(bone: str) -> tuple[str, str]:
    side = next((s for s in SIDES if bone.startswith(s)), "")
    return side, bone.removeprefix(side)


def mixamo_name(bone: str) -> str:
    side, rest = _split(bone)
    if rest.startswith(FINGERS):
        return f"mixamorig:{side}Hand{rest.replace('Little', 'Pinky')}"
    return f"mixamorig:{side}{MIXAMO.get(rest, rest)}"


def unreal_name(bone: str) -> str:
    side, rest = _split(bone)
    if rest.startswith(FINGERS):
        rest = f"{rest[:-1].lower().replace('little', 'pinky')}_0{rest[-1]}"
    rest = UNREAL.get(rest, rest.lower())
    return f"{rest}_{side[0].lower()}" if side else rest


def blender_name(bone: str) -> str:
    side, rest = _split(bone)
    if rest.startswith(FINGERS):
        rest = f"f_{rest[:-1].lower().replace('little', 'pinky')}.0{rest[-1]}"
    rest = BLENDER.get(rest, rest.lower())
    return f"DEF-{rest}.{side[0]}" if side else rest


def nameless(bone: str) -> str:
    """Names that say nothing: only a VRM bone list can help."""
    return f"node_{abs(hash(bone)) % 10**6}"


NAMES = {"mixamo": mixamo_name, "unreal": unreal_name, "blender": blender_name}


@dataclass(frozen=True)
class Person:
    names: str = "mixamo"  # mixamo, unreal, blender or vrm
    metres: float = 1.0  # how many file units make a metre: 100 = centimetres
    facing_back: bool = False
    lying: bool = False  # Z is up
    arms_down: float = 0.0  # 0 = straight out, 1 = hanging
    height: float = 1.7
    head: float = 1.0  # size of the head compared with a grown-up's
    legs: float = 1.0
    girth: float = 1.0
    neck: bool = True
    spine_bones: int = 3
    pieces: int = 1  # separately rigged pieces, each with its own copy of the skeleton list
    face: str = "arkit"  # arkit, speech, vrm, jaw or none
    fingers: bool = True
    tail: bool = False  # a loose chain hanging behind


def _bones(p: Person) -> dict[str, tuple[str | None, np.ndarray]]:
    """name -> (parent, place), metres, upright, facing +Z."""
    leg = 0.80 * p.legs
    hips = np.array([0, leg + 0.10, 0])
    bones: dict[str, tuple[str | None, np.ndarray]] = {"Hips": (None, hips)}
    last = "Hips"
    torso = ("Spine", "Chest", "UpperChest")[: p.spine_bones]
    for i, name in enumerate(torso, start=1):
        bones[name] = (last, hips + [0, 0.36 * i / p.spine_bones, 0])
        last = name
    chest = bones[last][1]
    if p.neck:
        bones["Neck"] = (last, chest + [0, 0.15, 0])
    bones["Head"] = ("Neck" if p.neck else last, chest + [0, 0.23, 0])
    if p.face == "jaw":
        bones["Jaw"] = ("Head", chest + [0, 0.23 + 0.03 * p.head, 0.03 * p.head])
    drop = p.arms_down * np.pi / 2 * 0.95
    for side, sign in SIDES.items():
        way = np.array([np.cos(drop) * sign, -np.sin(drop), 0])
        shoulder = chest + [0.16 * p.girth * sign, 0.12, 0]
        bones[f"{side}Shoulder"] = (last, chest + [0.04 * sign, 0.12, 0])
        bones[f"{side}UpperArm"] = (f"{side}Shoulder", shoulder)
        bones[f"{side}LowerArm"] = (f"{side}UpperArm", shoulder + way * 0.27)
        bones[f"{side}Hand"] = (f"{side}LowerArm", shoulder + way * 0.52)
        hip = hips + [0.09 * p.girth * sign, -0.03, 0]
        bones[f"{side}UpperLeg"] = ("Hips", hip)
        bones[f"{side}LowerLeg"] = (f"{side}UpperLeg", hip - [0, leg * 0.48, 0])
        bones[f"{side}Foot"] = (f"{side}LowerLeg", np.array([hip[0], 0.08, 0]))
        bones[f"{side}Toes"] = (f"{side}Foot", np.array([hip[0], 0.02, 0.13]))
        if p.fingers:
            across = np.array([0, 0, 1.0])
            for k, finger in enumerate(FINGERS):
                root = shoulder + way * (0.55 if k == 0 else 0.60) + across * (0.045 - 0.022 * k)
                for joint in range(3):
                    parent = f"{side}Hand" if joint == 0 else f"{side}{finger}{joint}"
                    bones[f"{side}{finger}{joint + 1}"] = (parent, root + way * 0.028 * joint)
    if p.tail:
        for i in range(4):
            parent = "Hips" if i == 0 else f"tail_{i - 1}"
            bones[f"tail_{i}"] = (parent, hips + [0, 0.05 - 0.14 * i, -0.16 * p.girth])
    return bones


def _ball(centre, size, rows: int = 8, columns: int = 12):
    """Points and triangles of an egg shape."""
    v, u = np.meshgrid(np.linspace(0, np.pi, rows), np.linspace(0, 2 * np.pi, columns + 1))
    points = np.stack([np.sin(v) * np.sin(u), np.cos(v), np.sin(v) * np.cos(u)], -1)
    points = points.reshape(-1, 3) * size + centre
    a = (np.arange(columns)[:, None] * rows + np.arange(rows - 1)).ravel()
    triangles = np.concatenate(
        [np.stack([a, a + 1, a + rows], 1), np.stack([a + 1, a + rows + 1, a + rows], 1)]
    )
    return points, triangles


def _limb(start, end, radius):
    """An egg stretched between two points."""
    points, triangles = _ball(np.zeros(3), np.array([radius, 0.5, radius]))
    along = (end - start) / np.linalg.norm(end - start)
    side = np.cross(along, [0, 0, 1.0])
    side /= np.linalg.norm(side)
    turn = np.stack([side, along, np.cross(side, along)], 1)
    length = np.linalg.norm(end - start) + radius
    return points * [1, length, 1] @ turn.T + (start + end) / 2, triangles


class _Mesh:
    def __init__(self):
        self.points, self.triangles, self.bones, self.count = [], [], [], 0

    def add(self, shape, bone: int) -> None:
        points, triangles = shape
        self.points.append(points)
        self.triangles.append(triangles + self.count)
        self.bones.append(np.full(len(points), bone))
        self.count += len(points)


def _surfaces(p: Person, bones: dict, number: dict[str, int]):
    """(body mesh, head mesh, moves of the face shapes)."""
    body, head = _Mesh(), _Mesh()
    place = {name: spot for name, (_, spot) in bones.items()}
    chest = place[[n for n in ("Spine", "Chest", "UpperChest") if n in place][-1]]
    belly = place["Spine"]
    body.add(_ball(belly, np.array([0.17, 0.24, 0.125]) * [p.girth, 1, p.girth]), number["Spine"])
    top_bone = [n for n in ("Spine", "Chest", "UpperChest") if n in place][-1]
    body.add(_ball(chest, np.array([0.18, 0.19, 0.12]) * [p.girth, 1, p.girth]), number[top_bone])
    for side in SIDES:
        for a, b, radius in (
            ("UpperArm", "LowerArm", 0.045),
            ("LowerArm", "Hand", 0.038),
            ("UpperLeg", "LowerLeg", 0.075 * p.girth),
            ("LowerLeg", "Foot", 0.055 * p.girth),
        ):
            body.add(_limb(place[side + a], place[side + b], radius), number[side + a])
        hand = place[f"{side}Hand"]
        way = hand - place[f"{side}LowerArm"]
        body.add(_limb(hand, hand + way / np.linalg.norm(way) * 0.1, 0.035), number[f"{side}Hand"])
        foot = place[f"{side}Foot"]
        size = np.array([0.05, 0.04, 0.13])
        body.add(_ball(foot + [0, -0.04, 0.06], size), number[f"{side}Foot"])
    if p.tail:
        for i in range(3):
            points = place[f"tail_{i}"], place[f"tail_{i + 1}"]
            body.add(_limb(*points, 0.05), number[f"tail_{i}"])
    centre = place["Head"] + np.array([0, 0.11, 0.02]) * p.head
    head.add(_ball(centre, np.array([0.085, 0.12, 0.1]) * p.head, 20, 28), number["Head"])
    return body, head, centre


def _face_moves(p: Person, points: np.ndarray, centre: np.ndarray) -> dict[str, np.ndarray]:
    local = (points - centre) / p.head

    def patch(x: float, y: float, radius: float) -> np.ndarray:
        distance = np.hypot(local[:, 0] - x, local[:, 1] - y)
        return np.clip(1 - distance / radius, 0, 1) * (local[:, 2] > 0.02)

    down = np.array([0, -1.0, 0]) * p.head
    mouth = patch(0, -0.055, 0.04)[:, None] * down * 0.03
    left = patch(0.035, 0.015, 0.03)[:, None] * down * 0.02
    right = patch(-0.035, 0.015, 0.03)[:, None] * down * 0.02
    sets = {
        "arkit": {"jawOpen": mouth, "eyeBlinkLeft": left, "eyeBlinkRight": right},
        "speech": {"viseme_aa": mouth, "viseme_O": mouth * 0.6, "eyesClosed": left + right},
        "vrm": {"Fcl_MTH_A": mouth, "Fcl_EYE_L": left, "Fcl_EYE_R": right},
    }
    return sets.get(p.face, {})


class _Writer:
    def __init__(self):
        self.binary, self.views, self.accessors = bytearray(), [], []

    def add(self, values: np.ndarray, kind: str) -> int:
        code = {"f": 5126, "u": 5125 if values.dtype.itemsize == 4 else 5123}[values.dtype.kind]
        self.views.append(
            {"buffer": 0, "byteOffset": len(self.binary), "byteLength": values.nbytes}
        )
        self.binary += values.tobytes()
        self.binary += b"\0" * (-len(self.binary) % 4)
        spec = {
            "bufferView": len(self.views) - 1,
            "componentType": code,
            "count": len(values),
            "type": kind,
        }
        if kind == "VEC3":
            spec |= {"min": values.min(0).tolist(), "max": values.max(0).tolist()}
        self.accessors.append(spec)
        return len(self.accessors) - 1


def _vrm_extension(bones: dict, number: dict[str, int], head_mesh: int) -> dict:
    def title(bone: str) -> str:
        for finger in FINGERS:
            for digit, joint in enumerate(("Proximal", "Intermediate", "Distal"), start=1):
                bone = bone.replace(f"{finger}{digit}", finger + joint)
        return bone[0].lower() + bone[1:]

    listed = [{"bone": title(b), "node": number[b]} for b in bones if not b.startswith("tail")]
    groups = [
        {"presetName": preset, "binds": [{"mesh": head_mesh, "index": i, "weight": 100}]}
        for i, preset in enumerate(("a", "blink_l", "blink_r"))
    ]
    return {
        "VRM": {
            "humanoid": {"humanBones": listed},
            "blendShapeMaster": {"blendShapeGroups": groups},
        }
    }


@dataclass(frozen=True)
class Animation:
    """Keys at `times`. Turns are about axes through the upright person, who faces +Z."""

    times: tuple[float, ...]
    turns: dict[str, np.ndarray]  # bone -> a quaternion for each key
    hips: np.ndarray | None = None  # the way of the hips at each key, metres
    face: dict[int, tuple[float, ...]] = field(default_factory=dict)  # shape number -> values


def _animation(file: _Writer, name: str, one: Animation, number, out, turn, standing) -> dict:
    """In the file's own directions and units. `standing` is where the hips are at rest."""
    keys = file.add(np.array(one.times, "f4")[:, None], "SCALAR")
    file.accessors[keys] |= {"min": [min(one.times)], "max": [max(one.times)]}
    samplers, channels = [], []

    def add(node: int, path: str, values: np.ndarray, kind: str) -> None:
        channels.append({"sampler": len(samplers), "target": {"node": node, "path": path}})
        samplers.append({"input": keys, "output": file.add(values.astype("f4"), kind)})

    for bone, quaternions in one.turns.items():
        turned = np.hstack([quaternions[:, :3] @ turn.T, quaternions[:, 3:]])
        add(number[bone], "rotation", turned, "VEC4")
    if one.hips is not None:
        add(number["Hips"], "translation", out(one.hips + standing), "VEC3")
    if one.face:
        count = max(one.face) + 1
        values = np.array([one.face.get(i, (0.0,) * len(one.times)) for i in range(count)]).T
        add(len(number) + 1, "weights", values.reshape(-1, 1), "SCALAR")
    return {"name": name, "samplers": samplers, "channels": channels}


def write_person(
    path: Path, person: Person, animations: dict[str, Animation] | None = None
) -> Path:
    p = person
    bones = _bones(p)
    order = list(bones)
    number = {name: i for i, name in enumerate(order)}
    body, head, centre = _surfaces(p, bones, number)
    tallest = np.vstack(head.points)[:, 1].max()
    scale = p.height / tallest * p.metres
    turn = np.eye(3)
    if p.facing_back:
        turn = np.diag([-1.0, 1, -1])
    if p.lying:
        turn = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]]) @ turn

    def out(points: np.ndarray) -> np.ndarray:
        return (np.asarray(points) @ turn.T * scale).astype("f4")

    rename = nameless if p.names == "vrm" else NAMES[p.names]
    nodes = []
    for name, (parent, spot) in bones.items():
        above = bones[parent][1] if parent else np.zeros(3)
        node = {"name": rename(name) if not name.startswith("tail") else name}
        node["translation"] = out(spot - above).tolist()
        children = [number[c] for c, (up, _) in bones.items() if up == name]
        nodes.append(node | ({"children": children} if children else {}))

    file = _Writer()
    bind = np.tile(np.eye(4), (len(order), 1, 1))
    bind[:, :3, 3] = -np.array([out(bones[b][1]) for b in order])
    bind_accessor = file.add(bind.transpose(0, 2, 1).astype("f4"), "MAT4")
    meshes, roots = [], [0]
    skins = [
        {"joints": list(range(len(order))), "inverseBindMatrices": bind_accessor}
        for _ in range(p.pieces)
    ]
    colours = ((0.30, 0.45, 0.75, 1), (0.95, 0.72, 0.58, 1))
    for mesh, label in ((body, "body"), (head, "head")):
        points, triangles = np.vstack(mesh.points), np.vstack(mesh.triangles)
        joints = np.zeros((len(points), 4), "u2")
        joints[:, 0] = np.concatenate(mesh.bones)
        weights = np.zeros((len(points), 4), "f4")
        weights[:, 0] = 1
        primitive = {
            "attributes": {
                "POSITION": file.add(out(points), "VEC3"),
                "JOINTS_0": file.add(joints, "VEC4"),
                "WEIGHTS_0": file.add(weights, "VEC4"),
            },
            "indices": file.add(triangles.ravel().astype("u4"), "SCALAR"),
            "material": len(meshes),
        }
        entry = {"name": label, "primitives": [primitive]}
        moves = _face_moves(p, points, centre) if label == "head" else {}
        if moves:
            primitive["targets"] = [{"POSITION": file.add(out(m), "VEC3")} for m in moves.values()]
            entry["extras"] = {"targetNames": list(moves)}
        roots.append(len(nodes))
        nodes.append({"name": label, "mesh": len(meshes), "skin": len(meshes) % p.pieces})
        meshes.append(entry)
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": roots}],
        "nodes": nodes,
        "meshes": meshes,
        "skins": skins,
        "materials": [{"pbrMetallicRoughness": {"baseColorFactor": c}} for c in colours],
        "animations": [
            _animation(file, name, one, number, out, turn, bones["Hips"][1])
            for name, one in (animations or {}).items()
        ],
        "accessors": file.accessors,
        "bufferViews": file.views,
        "buffers": [{"byteLength": len(file.binary)}],
    }
    if p.names == "vrm":
        gltf["extensions"] = _vrm_extension(bones, number, 1)
    text = json.dumps(gltf).encode()
    text += b" " * (-len(text) % 4)
    total = 28 + len(text) + len(file.binary)
    path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(text), b"JSON")
        + text
        + struct.pack("<I4s", len(file.binary), b"BIN\0")
        + bytes(file.binary)
    )
    return path


CAST = {
    "grown-up": Person(),
    "cartoon": Person(names="vrm", face="vrm", head=2.6, legs=0.45, girth=1.15, facing_back=True),
    "centimetres": Person(names="unreal", metres=100, lying=True, arms_down=0.5, face="speech"),
    "wide": Person(names="blender", girth=1.9, arms_down=1.0, face="jaw", pieces=2, tail=True),
    "plain": Person(neck=False, spine_bones=1, fingers=False, face="none", height=1.1),
}
