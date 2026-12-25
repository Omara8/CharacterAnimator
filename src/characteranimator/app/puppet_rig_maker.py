"""Works out a first rig for a new puppet from where its cut-out pictures lie."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from characteranimator.app.puppet_moods import STANCES, Stance
from characteranimator.app.puppet_parts import BLINK, MOUTHS, SIDES, Part, PartKind
from characteranimator.puppet.rig import Rig


@dataclass(frozen=True)
class Placed:
    """A cut-out picture and where it lies on the shared canvas."""

    image: str
    x: int
    y: int
    width: int
    height: int

    def point(self, across: float, down: float) -> tuple[float, float]:
        return round(self.x + across * self.width, 1), round(self.y + down * self.height, 1)


@dataclass(frozen=True)
class Limb:
    """How one kind of part is built in. `joint` is its turning point as a fraction of the
    picture, for the left side; the right side mirrors it."""

    role: str
    z: int
    joint: tuple[float, float]
    parents: tuple[str, ...] = ()


LIMBS = {
    PartKind.BACK: Limb("back_layer", 10, (0.5, 0.09)),
    PartKind.BODY: Limb("torso", 20, (0.5, 1.0)),
    PartKind.FOREARM: Limb("arm_lower", 30, (0.6, 0.25), ("arm_upper", "torso")),
    PartKind.UPPER_ARM: Limb("arm_upper", 40, (0.66, 0.23), ("torso",)),
    PartKind.HAND: Limb("hand", 45, (0.3, 0.2), ("arm_lower", "arm_upper", "torso")),
    PartKind.HEAD: Limb("head", 50, (0.5, 0.93), ("torso",)),
}
BLINK_Z = 52
BACK_LOOK = {"mesh": [8, 16], "tint": 0.55}  # it bends as it swings, and shows its shaded side

# Movement name -> role, kind of movement, lowest, highest, value at rest.
MOVEMENTS = {
    "head_tilt": ("head", "rotate", -9, 9, 0),
    "head_x": ("head", "translate_x", -15, 15, 0),
    "head_y": ("head", "translate_y", -15, 15, 0),
    "torso_lean": ("torso", "rotate", -3, 3, 0),
    "breath": ("torso", "scale_y", 0.99, 1.02, 1.0),
    "cape_sway": ("back_layer", "sway", -60, 60, 0),
}
# Positive always means outward for a shoulder and toward the body for the rest, so a movement
# that turns the picture the other way is flipped. The last value names the flipped side.
ARM_MOVEMENTS = {
    "shoulder": ("arm_upper", -15, 100, "R"),
    "elbow": ("arm_lower", 0, 130, "L"),
    "wrist": ("hand", -35, 35, "L"),
}


def make_rig(placed: Mapping[Part, Placed], canvas: tuple[int, int], body: str) -> Rig:
    nodes = _nodes(placed)
    movements = _movements(nodes)
    names = {part: _sprite_name(part) for part in placed}
    heads: dict[str, dict[str, dict[str, str]]] = {}
    hands: dict[str, dict[str, str]] = {}
    for part, name in sorted(names.items(), key=_how_open):
        if part.kind is PartKind.HEAD:
            heads.setdefault(part.variant, {"heads": {}})["heads"][part.mouth] = name
        elif part.kind is PartKind.HAND:
            hands.setdefault(part.variant, {})[part.side] = name
    loose = (PartKind.HEAD, PartKind.HAND, PartKind.BLINK)
    return Rig.model_validate(
        {
            "body": body,
            "canvas": {"width": canvas[0], "height": canvas[1]},
            "roles": {node: node for node in nodes},
            "nodes": nodes,
            "sprites": {names[part]: _sprite(part, place) for part, place in placed.items()},
            "fixed": [name for part, name in names.items() if part.kind not in loose],
            "parameters": movements,
            "expressions": heads,
            "hand_poses": hands,
            "poses": {mood: _pose(mood, movements, hands) for mood in heads},
            "blink_sprite": names.get(BLINK),
        }
    )


def _how_open(named: tuple[Part, str]) -> int:
    """The rig lists an expression's mouths from closed to widest."""
    mouth = named[0].mouth
    return list(MOUTHS).index(mouth) if mouth else 0


def _node_name(part: Part) -> str:
    kind = PartKind.HEAD if part.kind is PartKind.BLINK else part.kind
    role = LIMBS[kind].role
    return f"{role}_{part.side}" if part.side else role


def _nodes(placed: Mapping[Part, Placed]) -> dict[str, dict[str, Any]]:
    """One joint per movable part. Of several pictures for one part, the first decides."""
    first: dict[str, tuple[Part, Placed]] = {}
    for part, place in placed.items():
        if part.kind is not PartKind.BLINK:
            first.setdefault(_node_name(part), (part, place))
    nodes = {}
    for name, (part, place) in first.items():
        limb = LIMBS[part.kind]
        across, down = limb.joint
        candidates = [name for role in limb.parents for name in (f"{role}_{part.side}", role)]
        nodes[name] = {
            "parent": next((other for other in candidates if other in first), None),
            "pivot": place.point(1 - across if part.side == "R" else across, down),
        }
    return nodes


def _movements(nodes: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    result = {
        name: {"node": role, "type": kind, "range": [low, high], "default": rest}
        for name, (role, kind, low, high, rest) in MOVEMENTS.items()
        if role in nodes
    }
    for side in SIDES:
        for joint, (role, low, high, flipped) in ARM_MOVEMENTS.items():
            node = f"{role}_{side}"
            if node in nodes:
                result[f"arm_{side}_{joint}"] = {
                    "node": node,
                    "type": "rotate",
                    "range": [low, high],
                    "flip": side == flipped,
                }
    return result


def _sprite_name(part: Part) -> str:
    words = (part.kind.name.lower(), part.side, part.variant, part.mouth)
    return "_".join(word.replace(" ", "_") for word in words if word)


def _sprite(part: Part, place: Placed) -> dict[str, Any]:
    is_blink = part.kind is PartKind.BLINK
    sprite = {
        "image": place.image,
        "x": place.x,
        "y": place.y,
        "node": _node_name(part),
        "z": BLINK_Z if is_blink else LIMBS[part.kind].z,
    }
    return sprite | (BACK_LOOK if part.kind is PartKind.BACK else {})


def _pose(
    mood: str, movements: Mapping[str, Any], hands: Mapping[str, Mapping[str, str]]
) -> dict[str, Any]:
    stance = STANCES.get(mood, Stance())
    pose: dict[str, Any] = {
        "expression": mood,
        "params": {name: v for name, v in stance.movements.items() if name in movements},
    }
    for side in SIDES:
        shapes = [shape for shape, sides in hands.items() if side in sides]
        if shapes:
            calm = "relaxed" if "relaxed" in shapes else shapes[0]
            wanted = stance.hands.get(side)
            pose[f"hand_{side}"] = wanted if wanted in shapes else calm
    return pose
