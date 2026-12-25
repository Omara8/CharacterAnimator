"""The puppet rig: `rig.json` describes how a puppet's part images move and swap."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

ROLES = (
    "head",
    "torso",
    "back_layer",
    "arm_upper_L",
    "arm_upper_R",
    "arm_lower_L",
    "arm_lower_R",
    "hand_L",
    "hand_R",
)
REQUIRED_ROLES = ("head", "torso")
CLOSED = "closed"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Canvas(Strict):
    width: int
    height: int


class Node(Strict):
    """A part of the skeleton that moves. Children follow their parent."""

    parent: str | None = None
    pivot: tuple[float, float]


class Sprite(Strict):
    """One picture, placed on the source canvas and attached to a node.

    `tint` darkens it (1 = as painted, 0 = black), for a layer that is shown from its shaded side.
    """

    image: str
    x: float
    y: float
    node: str
    z: int
    mesh: tuple[int, int] | None = None
    tint: float = 1.0


class Parameter(Strict):
    """A number that moves a node. `flip` reverses its direction, so that a left and a right limb
    can share one convention (for example: positive always means outward)."""

    node: str
    type: Literal["rotate", "translate_x", "translate_y", "scale_x", "scale_y", "sway"]
    range: tuple[float, float]
    default: float = 0.0
    flip: bool = False


class Expression(Strict):
    """One full head picture per mouth state (the first is `closed`, the others are open)."""

    heads: dict[str, str]


class Pose(Strict):
    expression: str
    hand_L: str | None = None
    hand_R: str | None = None
    params: dict[str, float] = {}


class Rig(Strict):
    # "full" is a whole figure standing on the bottom of the frame. "upper" is cut off at the
    # bottom (shoulders up, or down to the waist) and sits on the bottom edge of the frame.
    body: Literal["full", "upper"] = "full"
    canvas: Canvas
    roles: dict[str, str]
    nodes: dict[str, Node]
    sprites: dict[str, Sprite]
    fixed: list[str]
    parameters: dict[str, Parameter]
    expressions: dict[str, Expression]
    hand_poses: dict[str, dict[str, str]] = {}
    poses: dict[str, Pose]
    blink_sprite: str | None = None
    mouth_values: dict[str, float] = {}

    @model_validator(mode="after")
    def _check_references(self) -> "Rig":
        self._check_roles()
        self._check_nodes()
        self._check_parameters()
        if "base" not in self.poses:
            raise ValueError("the poses must include 'base'")
        self._check_expressions()
        self._check_poses()
        if self.blink_sprite:
            self._need_sprite(self.blink_sprite, "blink_sprite")
        return self

    def _check_roles(self) -> None:
        for role in REQUIRED_ROLES:
            if role not in self.roles:
                raise ValueError(f"the roles list must name the '{role}' node")
        for role, node in self.roles.items():
            if role not in ROLES:
                raise ValueError(f"unknown role '{role}'. Roles: {', '.join(ROLES)}")
            self._need_node(node, f"role '{role}'")

    def _check_nodes(self) -> None:
        for name, node in self.nodes.items():
            if node.parent is not None:
                self._need_node(node.parent, f"node '{name}' parent")
        for name, sprite in self.sprites.items():
            self._need_node(sprite.node, f"sprite '{name}'")
            if not 0.0 <= sprite.tint <= 1.0:
                raise ValueError(f"sprite '{name}' tint must be between 0 and 1")
        for name in self.fixed:
            self._need_sprite(name, "the fixed list")

    def _check_parameters(self) -> None:
        for name, parameter in self.parameters.items():
            self._need_node(parameter.node, f"parameter '{name}'")
            low, high = parameter.range
            if not low <= parameter.default <= high:
                raise ValueError(f"parameter '{name}' default is outside its range")
            if parameter.type == "sway":
                self._check_mesh(parameter.node, name)
            if parameter.flip and parameter.type.startswith("scale"):
                raise ValueError(f"parameter '{name}' is a scale, which cannot be flipped")

    def _check_expressions(self) -> None:
        for name, expression in self.expressions.items():
            if CLOSED not in expression.heads or len(expression.heads) < 2:
                raise ValueError(
                    f"expression '{name}' needs a 'closed' head and at least one open mouth state"
                )
            for sprite in expression.heads.values():
                self._need_sprite(sprite, f"expression '{name}' heads")

    def _check_poses(self) -> None:
        for name, pose in self.poses.items():
            if pose.expression not in self.expressions:
                raise ValueError(f"pose '{name}' uses the unknown expression '{pose.expression}'")
            for hand in (pose.hand_L, pose.hand_R):
                if hand is not None and hand not in self.hand_poses:
                    raise ValueError(f"pose '{name}' uses the unknown hand pose '{hand}'")
            for parameter, value in pose.params.items():
                if parameter not in self.parameters:
                    raise ValueError(f"pose '{name}' sets the unknown parameter '{parameter}'")
                low, high = self.parameters[parameter].range
                if not low <= value <= high:
                    raise ValueError(f"pose '{name}' sets '{parameter}' outside its range")
        for hand, sprites in self.hand_poses.items():
            for sprite in sprites.values():
                self._need_sprite(sprite, f"hand pose '{hand}'")

    def _check_mesh(self, node: str, parameter: str) -> None:
        sprites = [s for s in self.sprites.values() if s.node == node]
        if not sprites or any(s.mesh is None for s in sprites):
            raise ValueError(
                f"parameter '{parameter}' bends '{node}', so every sprite on it needs a mesh"
            )

    def _need_node(self, node: str, where: str) -> None:
        if node not in self.nodes:
            raise ValueError(f"{where} names '{node}', which is not a node")

    def _need_sprite(self, sprite: str, where: str) -> None:
        if sprite not in self.sprites:
            raise ValueError(f"{where} names '{sprite}', which is not a sprite")


def mouth_levels(states: list[str], overrides: dict[str, float]) -> list[tuple[str, float]]:
    """Spread an expression's mouth states over 0..1 (closed = 0, the widest = 1).

    Defaults: 2 states give 0 and 1, 3 give 0, 0.5 and 1, 4 give 0, 0.33, 0.66 and 1, and so on
    in equal steps. `overrides` replaces the value of a named state. The result is sorted by value.
    """
    count = len(states)
    levels = [(state, index / (count - 1)) for index, state in enumerate(states)]
    levels = [(state, overrides.get(state, value)) for state, value in levels]
    return sorted(levels, key=lambda item: item[1])


def expression_levels(
    expression: Expression, overrides: dict[str, float]
) -> list[tuple[str, float]]:
    """An expression's mouth states with their openness values, `closed` first in the order."""
    states = [CLOSED, *[state for state in expression.heads if state != CLOSED]]
    return mouth_levels(states, overrides)


def nearest_state(levels: list[tuple[str, float]], mouth_open: float) -> str:
    """The mouth state whose value is closest to `mouth_open`."""
    return min(levels, key=lambda item: abs(item[1] - mouth_open))[0]


def load_rig(puppet_dir: Path) -> Rig:
    return Rig.model_validate(json.loads((puppet_dir / "rig.json").read_text(encoding="utf-8")))
