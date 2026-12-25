"""How the things that can be downloaded are described: their size, state and progress."""

from characteranimator.downloads.items import Item, ItemStatus, Progress, State
from characteranimator.window.theme import Tone

KILOBYTE, MEGABYTE, GIGABYTE = 1024, 1024**2, 1024**3


def size_words(size: int) -> str:
    if size >= GIGABYTE:
        return f"{size / GIGABYTE:.1f} GB"
    if size >= MEGABYTE:
        return f"{size / MEGABYTE:.0f} MB"
    return f"{max(1, round(size / KILOBYTE))} KB" if size else "0 MB"


def download_words(items: list[Item]) -> str:
    """What a button says that downloads these."""
    return f"Download {size_words(sum(item.download_bytes for item in items))}"


def disk_words(items: list[Item]) -> str:
    return f"{size_words(sum(item.disk_bytes for item in items))} on the drive"


def state_look(status: ItemStatus) -> tuple[str, Tone]:
    """The word and the colour for a state. Something optional is never shown as an alarm."""
    match status.state:
        case State.READY:
            return "Ready", Tone.GOOD
        case State.UPDATE:
            return "Update available", Tone.ACTIVE
        case State.INCOMPLETE:
            return "Not complete", Tone.WARNING
    return ("Missing", Tone.BAD) if status.item.required else ("Not downloaded", Tone.QUIET)


def is_here(status: ItemStatus) -> bool:
    return status.state in (State.READY, State.UPDATE)


def progress_words(progress: Progress, name: str) -> str:
    """Such as "Downloading FFmpeg: 40 MB of 90 MB"."""
    what = f"{progress.step} {name}".strip()
    if not progress.total_bytes:
        return what
    done = size_words(min(progress.done_bytes, progress.total_bytes))
    return f"{what}: {done} of {size_words(progress.total_bytes)}"
