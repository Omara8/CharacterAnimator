"""Turns chosen pictures into a finished 2D puppet in the character library."""

from collections.abc import Callable, Mapping
from pathlib import Path

import numpy as np
from PIL import Image

from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.puppet_parts import BODY, SIDES, Part, PartKind
from characteranimator.app.puppet_pictures import Backdrop, PuppetPicture, obstacles
from characteranimator.app.puppet_rig_maker import Placed, make_rig
from characteranimator.character_kind import RIG_FILE
from characteranimator.core.temporary import work_folder
from characteranimator.puppet.keyer import figure_area, key_pixels

PICTURE_FOLDER = "pictures"
FAINTEST = 8  # below this a pixel is not seen, so it does not count as part of the figure

ProgressListener = Callable[[int, int], object]  # pictures done, pictures in all


class PuppetMaker:
    def __init__(self, library: CharacterLibrary):
        self._library = library

    def make(
        self,
        name: str,
        chosen: Mapping[PuppetPicture, Part],
        body: str,
        on_progress: ProgressListener,
    ) -> Character:
        """The original pictures are only read. Takes a second or two for each picture."""
        problems = obstacles(chosen, body)
        if problems or not chosen:
            raise AppError(" ".join(problems) or "No pictures are chosen yet")
        with work_folder() as place:
            folder = Path(place) / "puppet"
            (folder / PICTURE_FOLDER).mkdir(parents=True)
            placed: dict[Part, Placed] = {}
            for number, (picture, part) in enumerate(chosen.items(), start=1):
                placed[part] = _cut_out(picture, folder, f"{PICTURE_FOLDER}/{number:02}.png")
                on_progress(number, len(chosen))
            _refuse_misplaced(placed, chosen)
            rig = make_rig(placed, next(iter(chosen)).size, body)
            words = rig.model_dump_json(indent=2, exclude_none=True)
            (folder / RIG_FILE).write_text(words, encoding="utf-8")
            return self._library.add_puppet(folder, name)


def _cut_out(picture: PuppetPicture, folder: Path, image: str) -> Placed:
    """Remove the background, keep the part that shows something, and note where it was."""
    top, left = 0, 0
    try:
        with Image.open(picture.file) as source:
            pixels = np.asarray(source.convert("RGBA"))
        if picture.backdrop is Backdrop.KEY:
            colours = pixels[:, :, :3].astype(np.float32)
            down, across = figure_area(colours)
            top, left = down.start or 0, across.start or 0
            pixels, _ = key_pixels(colours[down, across], picture.file.name)
    except (OSError, ValueError) as error:
        raise AppError(
            f"The background of {picture.file.name} could not be removed",
            "Use a picture with one flat green background",
        ) from error
    shown = pixels[:, :, 3] >= FAINTEST
    if not shown.any():
        raise AppError(f"Nothing is left of {picture.file.name} without its background")
    rows, columns = np.flatnonzero(shown.any(1)), np.flatnonzero(shown.any(0))
    # One see-through pixel is kept around the part, where the picture has room for it.
    first_row, first_column = max(rows[0] - 1, 0), max(columns[0] - 1, 0)
    cut = pixels[first_row : rows[-1] + 2, first_column : columns[-1] + 2]
    top, left = top + int(first_row), left + int(first_column)
    Image.fromarray(cut, "RGBA").save(folder / image)
    return Placed(image, left, top, cut.shape[1], cut.shape[0])


def _refuse_misplaced(placed: Mapping[Part, Placed], chosen: Mapping[PuppetPicture, Part]) -> None:
    files = {part: picture.file.name for picture, part in chosen.items()}
    body = placed[BODY]
    for part, place in placed.items():
        if part.kind is PartKind.HEAD and _covers(place, body):
            raise AppError(
                f"{files[part]} shows the whole figure, not only the head",
                "Every picture must hold one part, in the place it has on the whole figure",
            )
    for kind in (PartKind.UPPER_ARM, PartKind.FOREARM, PartKind.HAND):
        left, right = (
            next((p for q, p in placed.items() if (q.kind, q.side) == (kind, side)), None)
            for side in SIDES
        )
        if left and right and left.point(0.5, 0.5)[0] > right.point(0.5, 0.5)[0]:
            raise AppError(
                f"Left and right are swapped for: {kind.value.lower()}",
                "Left means the left side of the picture, not the character's own left",
            )


def _covers(outer: Placed, inner: Placed) -> bool:
    return (
        outer.x <= inner.x + inner.width * 0.1
        and outer.y <= inner.y + inner.height * 0.1
        and outer.x + outer.width >= inner.x + inner.width * 0.9
        and outer.y + outer.height >= inner.y + inner.height * 0.9
    )
