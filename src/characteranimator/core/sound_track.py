"""Whether a video file has sound in it, read from its table of contents without another program."""

from pathlib import Path

SIZE_BYTES, NAME_BYTES = 4, 4
LONG_SIZE_BYTES = 8  # follows the name when the size field holds 1
CONTENTS = b"moov"
SOUND = b"soun"  # how a track says that it holds sound


def has_sound_track(film: Path) -> bool:
    """For .mov and .mp4 files. False when the file is unfinished or not a video."""
    with film.open("rb") as stream:
        while len(header := stream.read(SIZE_BYTES + NAME_BYTES)) == SIZE_BYTES + NAME_BYTES:
            size, name = int.from_bytes(header[:SIZE_BYTES]), header[SIZE_BYTES:]
            if size == 1:
                size = int.from_bytes(stream.read(LONG_SIZE_BYTES)) - LONG_SIZE_BYTES
            rest = size - len(header)
            if rest < 0:  # the last part, without a size, or damage
                return False
            if name == CONTENTS:
                return SOUND in stream.read(rest)
            stream.seek(rest, 1)
    return False
