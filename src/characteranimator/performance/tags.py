"""The tags a script may use for a 3D character: what each one does, and which are not known.

A tag is a mood (`[smug]`), a move (`[shrug]`), a direction (`[close]`), a camera (`[camera left]`)
or a pose of the 2D
puppet, which a 3D character does not need. An unknown tag never stops anything: the acting then
follows the words.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from characteranimator.config import CameraPlace
from characteranimator.performance.directions import DIRECTIONS
from characteranimator.performance.moves import MOVE_GROUPS
from characteranimator.script import BASE_POSE, CAMERA_PREFIX, TAG, whole_tags

POSES_GROUP = "Poses"
DIRECTIONS_GROUP = "Camera and eyes"
CAMERAS_GROUP = "Your cameras"
OWN_GROUP = "From the character's file"
# Heading -> mood tag -> what you see, in the order the list of tags shows them.
MOOD_GROUPS: dict[str, dict[str, str]] = {
    "Calm and steady": {
        BASE_POSE: "No set mood: the face follows the words",
        "calm": "A relaxed, neutral face",
        "neutral": "Same as calm",
        "serious": "Lowered brows, closed lips and a level look",
    },
    "Bright and warm": {
        "happy": "Smiling, with lively brows",
        "excited": "A big smile, high brows and wide eyes",
        "laugh": "The widest smile, eyes creased, head back",
        "playful": "A lopsided grin, one eye half shut, head tilted",
        "hopeful": "Raised inner brows and a small smile, chin up",
        "tender": "A soft smile and soft eyes, head tilted",
        "proud": "Chin up, chest out and a contained smile",
    },
    "Sly and doubting": {
        "smug": "A crooked smile and one raised brow",
        "cunning": "Narrow eyes and a sly smile, chin down",
        "skeptical": "One brow high, lips pressed, leaning back",
        "suspicious": "Eyes narrowed to slits, looking from the side",
        "confused": "Uneven brows, pursed lips, head tilted",
    },
    "Startled and uneasy": {
        "surprised": "Raised brows and wide eyes",
        "shocked": "Eyes and brows as wide as they go, pulling back",
        "worried": "Inner brows high, mouth tense, shoulders up",
        "embarrassed": "An awkward smile, chin down, turning away",
        "cringe": "Stretched mouth, eyes squeezed, shoulders up",
    },
    "Low and cross": {
        "sad": "Worried brows and a drooping mouth",
        "disappointed": "Pressed lips turned down, shoulders sagging",
        "tired": "Heavy eyelids, head and shoulders hanging",
        "bored": "Half-shut eyes, mouth pulled aside, head tilted",
        "angry": "Lowered brows and a hard look",
        "disgusted": "Wrinkled nose and curled lip, pulling away",
    },
}


@dataclass(frozen=True)
class Tag:
    name: str
    kind: str  # "mood", "move" or "pose"
    description: str
    group: str  # the heading it is listed under
    place: CameraPlace | None = None  # where the camera of this tag stands


@dataclass(frozen=True)
class UnknownTag:
    name: str
    line: int


def _mood_tags() -> list[Tag]:
    return [
        Tag(name, "mood", description, group)
        for group, moods in MOOD_GROUPS.items()
        for name, description in moods.items()
    ]


def _move_tags() -> list[Tag]:
    return [
        Tag(move.name, "move", move.about, group)
        for group, moves in MOVE_GROUPS.items()
        for move in moves
    ]


def direction_tags() -> list[Tag]:
    """Tags for the camera and the eyes."""
    return [Tag(name, "move", about, DIRECTIONS_GROUP) for name, about in DIRECTIONS.items()]


def camera_tags(places: Mapping[str, CameraPlace]) -> list[Tag]:
    """Tags for the cameras that have a name."""
    about = "The camera goes here and stays, whatever the moods and moves are"
    return [
        Tag(f"{CAMERA_PREFIX}{name}", "move", about, CAMERAS_GROUP, place)
        for name, place in places.items()
    ]


def own_tags(names: Iterable[str]) -> list[Tag]:
    """Tags for the animations inside a character's file."""
    return [
        Tag(name, "move", "An animation from this character's own file", OWN_GROUP)
        for name in names
    ]


def usable_tags(poses: Iterable[str] = ()) -> list[Tag]:
    """Every tag that does something: moods, moves, then the puppet's own `poses` if given."""
    tags = [*_mood_tags(), *_move_tags()]
    known = {tag.name for tag in tags}
    return tags + [
        Tag(p, "pose", "A pose of the 2D puppet", POSES_GROUP) for p in poses if p not in known
    ]


def unknown_tags(
    script: str, poses: Iterable[str] = (), more: Iterable[Tag] = ()
) -> list[UnknownTag]:
    """The tags in a script that nothing answers to, with the line each one is on.

    `more` are the cameras and the animations of the character's own file.
    """
    all_tags = (*usable_tags(poses), *direction_tags(), *more)
    known = {tag.name.lower() for tag in all_tags}
    return [
        UnknownTag(name, number)
        for number, line in enumerate(whole_tags(script).splitlines(), start=1)
        for name in (" ".join(tag.split()) for tag in TAG.findall(line))
        if name.lower() not in known
    ]
