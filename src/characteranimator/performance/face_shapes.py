"""Translates the face the acting asks for into the shapes a model actually has.

The acting speaks in mouth letters (`mouth_A` to `mouth_H`, as Rhubarb names them) and in the 52
ARKit shape names. A model may have those, only ARKit, the 15 speech shapes many avatars carry
(`viseme_aa`, `vrc.v_aa`), or the VRM presets.

Newer moods are asked for twice: in detail, and as a mix of ready-made faces (happy, sad, angry).
A model gets the one it can show best, never both.
"""

import re

import numpy as np

Recipe = dict[str, float]

FROM_SPEECH_SHAPES: dict[str, Recipe] = {
    "mouth_A": {"pp": 1.0},
    "mouth_B": {"ss": 0.8},
    "mouth_C": {"e": 0.8},
    "mouth_D": {"aa": 1.0},
    "mouth_E": {"o": 0.8},
    "mouth_F": {"u": 1.0},
    "mouth_G": {"ff": 1.0},
    "mouth_H": {"nn": 0.9},
}
FROM_ARKIT: dict[str, Recipe] = {
    "mouth_A": {"mouthClose": 0.1, "mouthPressLeft": 0.35, "mouthPressRight": 0.35},
    "mouth_B": {"jawOpen": 0.08, "mouthStretchLeft": 0.25, "mouthStretchRight": 0.25},
    "mouth_C": {"jawOpen": 0.28, "mouthLowerDownLeft": 0.2, "mouthLowerDownRight": 0.2},
    "mouth_D": {"jawOpen": 0.55, "mouthLowerDownLeft": 0.3, "mouthLowerDownRight": 0.3},
    "mouth_E": {"jawOpen": 0.3, "mouthFunnel": 0.45},
    "mouth_F": {"jawOpen": 0.08, "mouthPucker": 0.75},
    "mouth_G": {"jawOpen": 0.05, "mouthRollLower": 0.55, "mouthUpperUpLeft": 0.15},
    "mouth_H": {"jawOpen": 0.3, "tongueOut": 0.05},
}
FROM_VRM: dict[str, Recipe] = {
    "mouth_B": {"ih": 0.5},
    "mouth_C": {"ee": 0.6},
    "mouth_D": {"aa": 1.0},
    "mouth_E": {"oh": 0.8},
    "mouth_F": {"ou": 0.9},
    "mouth_G": {"ih": 0.3},
    "mouth_H": {"aa": 0.45},
    "eyeBlinkLeft": {"blinkLeft": 1.0},
    "eyeBlinkRight": {"blinkRight": 1.0},
    "mouthSmileLeft": {"happy": 0.45},
    "browInnerUp": {"surprised": 0.5},
    "browDownLeft": {"angry": 0.5},
    "relaxed": {"fun": 1.0},  # its name in the first version of VRM
}
# One shape that does both sides, for models without a left and a right one.
FROM_ONE_SHAPE: dict[str, Recipe] = {
    "eyeBlinkLeft": {"blink": 1.0, "eyesClosed": 1.0},
    "mouthSmileLeft": {"mouthSmile": 1.0},
    "mouth_C": {"mouthOpen": 0.45},
    "mouth_D": {"mouthOpen": 0.9},
    "mouth_E": {"mouthOpen": 0.5},
    "mouth_H": {"mouthOpen": 0.4},
    "mouth_B": {"mouthOpen": 0.12},
}
DETAILED, READY_MADE = "detailed ", "ready-made "  # put before a shape's name
BROWS = ("browInnerUp", "browDownLeft", "browOuterUpLeft")
READY_MADE_NAMES = ("happy", "angry", "sad", "relaxed", "surprised")
RECIPES = (FROM_SPEECH_SHAPES, FROM_ARKIT, FROM_VRM, FROM_ONE_SHAPE)
ABILITIES = {
    "talk": ("mouth_D", "mouth_E", "mouth_C"),
    "blink": ("eyeBlinkLeft", "eyeBlinkRight"),
    "show feelings": ("mouthSmileLeft", "browInnerUp", "browDownLeft"),
}


def _plain(name: str) -> str:
    """The same shape under any tool's spelling: jaw_Open, vrc.v_aa, eyeBlink_L."""
    name = re.sub(r"(?i)^(?:vrc\.)?v(?:iseme)?_", "speech ", name)
    name = re.sub(r"_L$", "Left", re.sub(r"_R$", "Right", name))
    return re.sub(r"[^a-z0-9 ]", "", name.lower())


class _ModelShapes:
    def __init__(self, names: set[str]):
        self._names = {_plain(name): name for name in sorted(names)}
        has_faces = any(self.recipe(name) for name in READY_MADE_NAMES)
        self._skipped = DETAILED if has_faces and not any(map(self.find, BROWS)) else READY_MADE

    def find(self, name: str) -> str | None:
        return self._names.get(_plain(name))

    def recipe(self, name: str) -> Recipe:
        """The model's own shapes, and how much of each, that show what was asked for."""
        own = self.find(name)
        if own:
            return {own: 1.0}
        for table in RECIPES:
            prefix = "viseme_" if table is FROM_SPEECH_SHAPES else ""
            found = {self.find(prefix + part): share for part, share in table.get(name, {}).items()}
            found.pop(None, None)
            if found:
                return found
        return {}

    def best_recipe(self, name: str) -> Recipe:
        """As `recipe`, for a name that may ask for a detailed or a ready-made face."""
        if name.startswith(self._skipped):
            return {}
        return self.recipe(name.removeprefix(DETAILED).removeprefix(READY_MADE))


def can_talk(model_shapes: set[str]) -> bool:
    """Does the model have shapes that open the mouth?"""
    return "talk" not in missing_abilities(model_shapes)


def fit_to_model(curves: dict[str, np.ndarray], model_shapes: set[str]) -> dict[str, np.ndarray]:
    """The same face using only shapes the model has. What it cannot show is left out."""
    shapes = _ModelShapes(model_shapes)
    fitted: dict[str, np.ndarray] = {}
    for name, values in curves.items():
        for part, share in shapes.best_recipe(name).items():
            fitted[part] = fitted.get(part, 0) + values * share
    return {name: np.clip(values, 0, 1) for name, values in fitted.items()}


def missing_abilities(model_shapes: set[str]) -> list[str]:
    """What the model's face cannot do."""
    shapes = _ModelShapes(model_shapes)
    return [
        ability
        for ability, names in ABILITIES.items()
        if not any(shapes.recipe(name) for name in names)
    ]
