"""Turns parameter values into one 2D transform per node, in source-canvas coordinates."""

import math

import numpy as np

from characteranimator.puppet.rig import Rig


def _translation(x: float, y: float) -> np.ndarray:
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], dtype=np.float64)


def _rotation(degrees: float) -> np.ndarray:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


def _scale(x: float, y: float) -> np.ndarray:
    return np.array([[x, 0, 0], [0, y, 0], [0, 0, 1]], dtype=np.float64)


def clamped(rig: Rig, params: dict[str, float]) -> dict[str, float]:
    """Every parameter's value for this frame, kept inside its range."""
    values = {}
    for name, parameter in rig.parameters.items():
        low, high = parameter.range
        values[name] = min(max(params.get(name, parameter.default), low), high)
    return values


def _sums(rig: Rig, values: dict[str, float], kind: str) -> dict[str, float]:
    """What the parameters of one kind add up to, for each node."""
    totals = dict.fromkeys(rig.nodes, 0.0)
    for name, parameter in rig.parameters.items():
        if parameter.type == kind:
            totals[parameter.node] += -values[name] if parameter.flip else values[name]
    return totals


def _products(rig: Rig, values: dict[str, float], kind: str) -> dict[str, float]:
    """The same for scales, which are multiplied and never flipped."""
    totals = dict.fromkeys(rig.nodes, 1.0)
    for name, parameter in rig.parameters.items():
        if parameter.type == kind:
            totals[parameter.node] *= values[name]
    return totals


def node_matrices(rig: Rig, params: dict[str, float]) -> dict[str, np.ndarray]:
    """The matrix that carries each node (with everything attached to it) from rest to now."""
    values = clamped(rig, params)
    turn, move_x, move_y = (_sums(rig, values, k) for k in ("rotate", "translate_x", "translate_y"))
    scale_x, scale_y = (_products(rig, values, kind) for kind in ("scale_x", "scale_y"))
    world: dict[str, np.ndarray] = {}

    def build(name: str) -> np.ndarray:
        if name not in world:
            node = rig.nodes[name]
            px, py = node.pivot
            local = (
                _translation(move_x[name], move_y[name])
                @ _translation(px, py)
                @ _rotation(turn[name])
                @ _scale(scale_x[name], scale_y[name])
                @ _translation(-px, -py)
            )
            world[name] = local if node.parent is None else build(node.parent) @ local
        return world[name]

    for name in rig.nodes:
        build(name)
    return world


def sway_amounts(rig: Rig, params: dict[str, float]) -> dict[str, float]:
    """How far each bending node's mesh sways this frame, in source pixels."""
    values = clamped(rig, params)
    sway = dict.fromkeys(rig.nodes, 0.0)
    for name, parameter in rig.parameters.items():
        if parameter.type == "sway":
            sway[parameter.node] += -values[name] if parameter.flip else values[name]
    return sway
