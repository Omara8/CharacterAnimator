"""Looks at the pictures chosen for a new 2D puppet and says what still stands in the way."""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import numpy as np
from PIL import Image

from characteranimator.app.puppet_parts import Part, needs_of, part_from_name, unfinished_moods
from characteranimator.puppet.check import MIN_CANVAS
from characteranimator.puppet.keyer import EXTENSIONS, has_flat_background

THUMBNAIL = (96, 96)
PIXEL_LIMIT = 8192 * 8192  # more than any video needs, and what one step can hold in memory


class Backdrop(Enum):
    CLEAR = "See-through"
    KEY = "Green screen"
    MIXED = "Not one flat green"
    BROKEN = "Cannot be opened"

    @property
    def usable(self) -> bool:
        return self in (Backdrop.CLEAR, Backdrop.KEY)


@dataclass(frozen=True)
class PuppetPicture:
    file: Path
    backdrop: Backdrop
    size: tuple[int, int] = (0, 0)
    thumbnail: Image.Image | None = field(default=None, compare=False)

    @property
    def suggested(self) -> Part | None:
        return part_from_name(self.file.stem) if self.backdrop.usable else None


def pictures_in(places: Iterable[Path]) -> list[Path]:
    """Every picture among some files and folders, without looking into deeper folders."""
    found = []
    for place in places:
        found += sorted(place.iterdir()) if place.is_dir() else [place]
    return [file for file in found if file.is_file() and file.suffix.lower() in EXTENSIONS]


def read_picture(file: Path) -> PuppetPicture:
    try:
        with Image.open(file) as image:
            if image.width * image.height > PIXEL_LIMIT:
                return PuppetPicture(file, Backdrop.BROKEN)
            picture = image.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        return PuppetPicture(file, Backdrop.BROKEN)
    thumbnail = picture.copy()
    thumbnail.thumbnail(THUMBNAIL)
    return PuppetPicture(file, _backdrop_of(picture), picture.size, thumbnail)


def is_see_through(picture: Image.Image) -> bool:
    return picture.getchannel("A").getextrema()[0] == 0


def _backdrop_of(picture: Image.Image) -> Backdrop:
    if is_see_through(picture):
        return Backdrop.CLEAR
    colours = np.asarray(picture.convert("RGB"), dtype=np.float32)
    return Backdrop.KEY if has_flat_background(colours) else Backdrop.MIXED


def obstacles(chosen: Mapping[PuppetPicture, Part], body: str) -> list[str]:
    """Why a puppet cannot be made of these pictures yet. `body` is "full" or "upper"."""
    if not chosen:
        return []
    parts = list(chosen.values())
    missing = [need.title.lower() for need in needs_of(parts) if need.required and not need.met]
    problems = [f"Still needed: {', '.join(missing)}."] if missing else []
    problems += [
        f"{count} pictures are set to “{part.title}”. Keep one."
        for part, count in Counter(parts).items()
        if count > 1
    ]
    problems += [
        f"The mood “{mood}” needs a closed mouth and at least one open mouth."
        for mood in unfinished_moods(parts)
    ]
    return problems + _size_problems(list(chosen), body)


def _size_problems(pictures: list[PuppetPicture], body: str) -> list[str]:
    common = Counter(picture.size for picture in pictures).most_common(1)[0][0]
    odd = [picture.file.name for picture in pictures if picture.size != common]
    problems = []
    if odd:
        problems.append(
            f"Every picture must be the same size, {common[0]} x {common[1]} like the others. "
            f"Different: {', '.join(odd)}."
        )
    least = MIN_CANVAS[body]
    if common[0] < least[0] or common[1] < least[1]:
        problems.append(
            f"The pictures are {common[0]} x {common[1]}. "
            f"They must be at least {least[0]} x {least[1]}."
        )
    return problems
