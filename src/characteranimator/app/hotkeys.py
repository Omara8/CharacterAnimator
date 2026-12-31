"""The hotkeys a user has: their names, their sets, and what changes about them."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from characteranimator.app.errors import AppError
from characteranimator.app.hotkey_settings import Action, Hotkey, HotkeySettings
from characteranimator.app.key_names import Keys, read_keys
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.config import camera_places
from characteranimator.sound.effects import NORMAL

SETTING = "hotkeys"
REMINDER = "Quick reminder"
GROUNDS = {"clear": "none", "green": "green", "blue": "blue"}

LIVE, VOICE, MOVES, MOODS = "Live", "Voice", "Moves", "Moods and camera"
# Heading -> the actions under it, in the order the page shows them.
GROUPS: dict[str, tuple[Action, ...]] = {
    LIVE: ("live", "character", "face", "straight"),
    VOICE: ("mute", "preset"),
    MOVES: ("move",),
    MOODS: ("mood", "camera", "ground"),
}
REMINDER_GROUPS: dict[str, tuple[Action, ...]] = {
    "Live": ("live", "character", "face", "straight", "mute"),
    "Voice": ("preset",),
    "Moves": ("move",),
    "Mood": ("mood",),
    "Camera": ("camera",),
    "Background": ("ground",),
}
# Always on the page, also while they have no keys.
FIXED = (
    Hotkey(action="live"),
    Hotkey(action="character"),
    Hotkey(action="face"),
    Hotkey(action="straight"),
    Hotkey(action="mute"),
    Hotkey(action="preset", value=NORMAL),
)
# What those do: on the page, and in the narrow reminder.
FIXED_NAMES: dict[tuple[Action, str | None], tuple[str, str]] = {
    ("live", None): ("Start or stop", "Start or stop"),
    ("character", None): ("Next character", "Character"),
    ("face", None): ("Start or stop copying me", "Copy me"),
    ("straight", None): ("Fix where the character looks", "Look straight"),
    ("mute", None): ("Mute, on or off", "Mute"),
    ("preset", NORMAL): ("Normal voice", "Normal"),
}
PREFIXES: dict[Action, str] = {
    "character": "Character: ",
    "preset": "Preset: ",
    "mood": "Mood: ",
    "camera": "Camera: ",
    "ground": "Background: ",
}


@dataclass(frozen=True)
class Known:
    """What a hotkey can point at now: its id, and the name people see."""

    presets: Mapping[str, str] = field(default_factory=dict)
    characters: Mapping[str, str] = field(default_factory=dict)
    cameras: Mapping[str, str] = field(default_factory=dict)

    def name(self, hotkey: Hotkey) -> str | None:
        """Of what it points at. None when that is no longer there."""
        value = hotkey.value or ""
        lists: dict[Action, Mapping[str, str]] = {
            "preset": self.presets,
            "character": self.characters,
            "camera": self.cameras,
            "ground": GROUNDS,
        }
        if hotkey.action in lists:
            return lists[hotkey.action].get(value)
        return value or None


def known_now(settings: SettingsStore, characters: Mapping[str, str]) -> Known:
    """`characters` are the 3D ones: id -> name."""
    return Known(
        presets={preset.id: preset.name for preset in PresetLibrary(settings).all()},
        characters=characters,
        cameras={name: name for name in camera_places(settings.load())},
    )


def is_fixed(hotkey: Hotkey) -> bool:
    return (hotkey.action, hotkey.value) in FIXED_NAMES


def is_gone(hotkey: Hotkey, known: Known) -> bool:
    """Whether the character, preset or camera of it was removed."""
    return not is_fixed(hotkey) and known.name(hotkey) is None


def full_name(hotkey: Hotkey, known: Known) -> str:
    if is_fixed(hotkey):
        return FIXED_NAMES[hotkey.action, hotkey.value][0]
    name = known.name(hotkey) or hotkey.value or "?"
    prefix = PREFIXES.get(hotkey.action, "")
    return f"{prefix}{name}" if prefix else _capital(name)


def short_name(hotkey: Hotkey, known: Known) -> str | None:
    """For the reminder. None when there is nothing left to do for it."""
    if is_fixed(hotkey):
        return FIXED_NAMES[hotkey.action, hotkey.value][1]
    name = known.name(hotkey)
    return _capital(name) if name else None


def _capital(name: str) -> str:
    return name[:1].upper() + name[1:]


def grouped(hotkeys: list[Hotkey]) -> dict[str, list[Hotkey]]:
    """Heading -> its hotkeys. The fixed ones are always there, and come first."""
    missing = [
        fixed
        for fixed in FIXED
        if not any((one.action, one.value) == (fixed.action, fixed.value) for one in hotkeys)
    ]
    order = {(one.action, one.value): place for place, one in enumerate(FIXED)}
    everything = sorted(
        [*missing, *hotkeys], key=lambda one: order.get((one.action, one.value), len(order))
    )
    return {
        title: [one for action in actions for one in everything if one.action == action]
        for title, actions in GROUPS.items()
    }


def wanted_keys(settings: HotkeySettings) -> dict[Keys, Hotkey | None]:
    """Every key to listen to, and what it is for: None is the reminder.

    Of two hotkeys with the same keys the first one counts.
    """
    wanted: dict[Keys, Hotkey | None] = {}
    for hotkey in settings.in_use:
        if keys := read_keys(hotkey.keys):
            wanted.setdefault(keys, hotkey)
    if keys := read_keys(settings.reminder.keys):
        wanted.setdefault(keys, None)
    return wanted


def used_twice(settings: HotkeySettings) -> set[Keys]:
    every = [*(hotkey.keys for hotkey in settings.in_use), settings.reminder.keys]
    counted = Counter(keys for words in every if (keys := read_keys(words)))
    return {keys for keys, times in counted.items() if times > 1}


@dataclass(frozen=True)
class Reminder:
    """What the slim list says."""

    shared: str  # the keys to hold for most lines, for example "Ctrl + Alt"; empty when none
    groups: dict[str, list[tuple[str, str]]]  # heading -> what it does, and its key


def reminder_of(settings: HotkeySettings, known: Known) -> Reminder:
    """Only hotkeys that have keys, and something left to do."""
    lines = [
        (hotkey.action, name, keys)
        for keys, hotkey in wanted_keys(settings).items()
        if hotkey and (name := short_name(hotkey, known))
    ]
    most = Counter(keys.held for _action, _name, keys in lines).most_common(1)
    shared = most[0][0] if most else ()
    groups = {
        title: [
            (name, keys.key if keys.held == shared else str(keys))
            for action, name, keys in lines
            if action in actions
        ]
        for title, actions in REMINDER_GROUPS.items()
    }
    return Reminder(" + ".join(shared), {title: some for title, some in groups.items() if some})


class HotkeyLibrary:
    """Every change is saved at once. Raises AppError when that is refused."""

    def __init__(self, settings: SettingsStore):
        self._settings = settings

    @property
    def now(self) -> HotkeySettings:
        return self._settings.effective().hotkeys

    def turn(self, on: bool) -> None:
        self._change(on=on)

    def change_reminder(self, **changes: Any) -> None:
        """`keys`, `side` or `see_through`."""
        if keys := changes.get("keys"):
            self._refuse_used(keys, REMINDER)
        self._change(reminder=self.now.reminder.model_dump() | changes)

    def set_keys(self, hotkey: Hotkey, keys: str | None) -> None:
        """Gives a hotkey of the set in use other keys, or none. A missing one is added."""
        if keys:
            self._refuse_used(keys, hotkey)
        changed = hotkey.model_copy(update={"keys": keys})
        before = self.now.in_use
        if hotkey in before:
            self._save_set([changed if one == hotkey else one for one in before])
        else:
            self._save_set([*before, changed])

    def add(self, hotkey: Hotkey) -> None:
        """Does nothing when the set has one that does the same."""
        before = self.now.in_use
        if not any((one.action, one.value) == (hotkey.action, hotkey.value) for one in before):
            self._save_set([*before, hotkey])

    def remove(self, hotkey: Hotkey) -> None:
        self._save_set([one for one in self.now.in_use if one != hotkey])

    def use_set(self, name: str) -> None:
        if name not in self.now.sets:
            raise AppError("This set of keys is no longer there", "Choose another one")
        self._change(current=name)

    def add_set(self, name: str) -> None:
        """A copy of the set in use, which is used from then on."""
        name = self._free_name(name)
        self._change(current=name, sets={**self._sets(), name: _plain(self.now.in_use)})

    def rename_set(self, name: str) -> None:
        """The set in use."""
        old = self.now.current
        if name.strip() == old:
            return
        name = self._free_name(name, besides=old)
        sets = {name if one == old else one: hotkeys for one, hotkeys in self._sets().items()}
        self._change(current=name, sets=sets)

    def remove_set(self) -> None:
        """The set in use. The first one that is left takes its place."""
        now = self.now
        left = {name: hotkeys for name, hotkeys in self._sets().items() if name != now.current}
        if not left:
            raise AppError("This is the only set of keys", "Add another one first")
        self._change(current=next(iter(left)), sets=left)

    def _refuse_used(self, keys: str, by: Hotkey | str) -> None:
        """`by` may have these keys already."""
        wanted = read_keys(keys)
        now = self.now
        others: list[tuple[Hotkey | str, str | None]] = [
            *((one, one.keys) for one in now.in_use),
            (REMINDER, now.reminder.keys),
        ]
        for other, its_keys in others:
            if other != by and wanted == read_keys(its_keys):
                name = other if isinstance(other, str) else full_name(other, self._known())
                raise AppError(f"{keys} is already used by “{name}”", "Press other keys")

    def _known(self) -> Known:
        return known_now(self._settings, {})

    def _free_name(self, name: str, besides: str | None = None) -> str:
        wanted = name.strip()
        if not wanted:
            raise AppError("A set of keys needs a name")
        taken = {one.casefold() for one in self.now.sets if one != besides}
        if wanted.casefold() in taken:
            raise AppError(f"There is already a set called “{wanted}”", "Choose another name")
        return wanted

    def _sets(self) -> dict[str, list[dict]]:
        return {name: _plain(hotkeys) for name, hotkeys in self.now.sets.items()}

    def _save_set(self, hotkeys: list[Hotkey]) -> None:
        now = self.now
        self._change(sets={**self._sets(), now.current: _plain(hotkeys)})

    def _change(self, **changes: Any) -> None:
        """The whole section is replaced, so that what was removed is really gone."""
        self._settings.save({**self._settings.load(), SETTING: self.now.model_dump() | changes})


def _plain(hotkeys: list[Hotkey]) -> list[dict]:
    return [hotkey.model_dump() for hotkey in hotkeys]
