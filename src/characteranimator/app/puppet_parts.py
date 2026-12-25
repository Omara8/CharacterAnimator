"""Which part of a 2D puppet a picture shows, told from its file name."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

CALM = "base"  # the mood used when a script sets none
CLOSED = "closed"
MOUTHS = {CLOSED: "mouth closed", "small": "mouth a little open", "medium": "mouth half open"}
MOUTHS |= {"wide": "mouth wide open"}
SIDES = {"L": "left", "R": "right"}


class PartKind(Enum):
    BODY = "Body"
    BACK = "Cape or back"
    UPPER_ARM = "Upper arm"
    FOREARM = "Forearm"
    HAND = "Hand"
    HEAD = "Head"
    BLINK = "Closed eyes"


@dataclass(frozen=True)
class Part:
    """`side` is the side of the picture. `variant` is a head's mood or a hand's shape."""

    kind: PartKind
    side: str = ""
    variant: str = ""
    mouth: str = ""

    @property
    def title(self) -> str:
        words = self.kind.value
        if self.side:
            words += f", {SIDES[self.side]} side"
        if self.variant:
            words += f", {'calm' if self.variant == CALM else self.variant}"
        if self.mouth:
            words += f", {MOUTHS[self.mouth]}"
        return words


BODY = Part(PartKind.BODY)
BACK = Part(PartKind.BACK)
BLINK = Part(PartKind.BLINK)
CALM_CLOSED = Part(PartKind.HEAD, variant=CALM, mouth=CLOSED)

# What anyone can choose by hand. Other moods and hand shapes come from file names.
COMMON_PARTS = (
    BODY,
    *(Part(PartKind.HEAD, variant=CALM, mouth=mouth) for mouth in MOUTHS),
    BLINK,
    BACK,
    *(
        Part(kind, side, "relaxed" if kind is PartKind.HAND else "")
        for kind in (PartKind.UPPER_ARM, PartKind.FOREARM, PartKind.HAND)
        for side in SIDES
    ),
)

PLAIN_NAMES = {
    **dict.fromkeys(("body", "torso", "torso legs"), BODY),
    **dict.fromkeys(("back", "back layer", "cape", "cape back"), BACK),
    **dict.fromkeys(("blink", "eyes closed", "closed eyes"), BLINK),
}
ARM = re.compile(r"(?P<part>upper arm|arm upper|forearm|lower arm|arm lower) (?P<side>l|r)")
HAND = re.compile(r"hand(?: (?P<shape>.+?))? (?P<side>l|r)")
HEAD = re.compile(r"head(?: (?P<mood>.+?))? (?P<mouth>closed|small|medium|wide|open)")
CALM_NAMES = ("base", "calm", "neutral", "normal")


def part_from_name(stem: str) -> Part | None:
    """The part a file name such as `head_happy_wide` or `03 forearm_L` stands for."""
    words = re.sub(r"[\W_]+", " ", stem).strip().lower()
    words = re.sub(r"^\d+ ", "", words)
    words = re.sub(r"\bleft\b", "l", re.sub(r"\bright\b", "r", words))
    if words in PLAIN_NAMES:
        return PLAIN_NAMES[words]
    if arm := ARM.fullmatch(words):
        kind = PartKind.UPPER_ARM if "upper" in arm["part"] else PartKind.FOREARM
        return Part(kind, arm["side"].upper())
    if hand := HAND.fullmatch(words):
        return Part(PartKind.HAND, hand["side"].upper(), hand["shape"] or "relaxed")
    if head := HEAD.fullmatch(words):
        mood = CALM if (head["mood"] or CALM) in CALM_NAMES else head["mood"]
        mouth = "wide" if head["mouth"] == "open" else head["mouth"]
        return Part(PartKind.HEAD, variant=mood, mouth=mouth)
    return None


@dataclass(frozen=True)
class Need:
    title: str
    met: bool
    required: bool
    note: str


def needs_of(parts: Iterable[Part]) -> list[Need]:
    """What a puppet must have, then what makes it better, and which of it is there."""
    present = set(parts)
    kinds = {part.kind for part in present}
    open_mouth = any(
        part.kind is PartKind.HEAD and part.variant == CALM and part.mouth != CLOSED
        for part in present
    )
    moods = {part.variant for part in present if part.kind is PartKind.HEAD} - {CALM}

    def pair(kind: PartKind) -> bool:
        return {part.side for part in present if part.kind is kind} == set(SIDES)

    return [
        Need("Body", BODY in present, True, "Without the head, arms and hands."),
        Need("Head, mouth closed", CALM_CLOSED in present, True, "Shown when nobody speaks."),
        Need("Head, mouth open", open_mouth, True, "At least one. Three look better."),
        Need("Closed eyes", BLINK in present, False, "Only the eyes. Without it, no blinking."),
        Need("Upper arms", pair(PartKind.UPPER_ARM), False, "Without them, no arm movement."),
        Need("Forearms", pair(PartKind.FOREARM), False, "Without them, the elbows do not bend."),
        Need("Hands", pair(PartKind.HAND), False, "Each hand shape is its own picture."),
        Need("Cape or back", PartKind.BACK in kinds, False, "Swings behind the body."),
        Need("Moods", bool(moods), False, "Heads for other moods: happy, angry, sad…"),
    ]


def unfinished_moods(parts: Iterable[Part]) -> list[str]:
    """Moods, apart from the calm one, that lack a closed mouth or an open one."""
    mouths: dict[str, set[str]] = {}
    for part in parts:
        if part.kind is PartKind.HEAD and part.variant != CALM:
            mouths.setdefault(part.variant, set()).add(part.mouth)
    return [mood for mood, has in mouths.items() if CLOSED not in has or len(has) < 2]
