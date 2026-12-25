"""What can be downloaded, its state on this computer, and the progress of a download."""

from dataclasses import dataclass
from enum import Enum


class State(Enum):
    MISSING = "missing"
    INCOMPLETE = "incomplete"  # some files are there, for example after a stopped download
    READY = "ready"
    UPDATE = "update"  # ready, and a newer version can be downloaded


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    purpose: str  # one plain sentence for the user
    download_bytes: int
    disk_bytes: int  # when it is installed
    licence: str  # one plain sentence for the user
    needs_agreement: bool = False  # True = the licence limits what the user may do with it
    required: bool = False  # False = the app works without it
    needs: tuple[str, ...] = ()  # the ids of items that must be there too


@dataclass(frozen=True)
class ItemStatus:
    item: Item
    state: State
    note: str = ""  # why it is not ready


@dataclass(frozen=True)
class Progress:
    item_id: str
    step: str  # plain words for the user, such as "Downloading" or "Checking"
    done_bytes: int
    total_bytes: int
