"""What a character folder holds: a 3D character or a 2D puppet."""

from enum import Enum
from pathlib import Path

MODEL_FILE = "model.glb"
RIG_FILE = "rig.json"


class CharacterKind(Enum):
    MODEL = "3D character"
    PUPPET = "2D puppet"


def kind_of(folder: Path) -> CharacterKind | None:
    """None when the folder holds no character."""
    if (folder / MODEL_FILE).is_file():
        return CharacterKind.MODEL
    if (folder / RIG_FILE).is_file():
        return CharacterKind.PUPPET
    return None
