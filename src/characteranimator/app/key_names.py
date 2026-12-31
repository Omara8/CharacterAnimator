"""Keys that are pressed together: how they are written, and which of them may be a hotkey."""

from collections.abc import Collection
from dataclasses import dataclass
from string import ascii_uppercase, digits

from characteranimator.app.errors import AppError

HELD = ("Ctrl", "Alt", "Shift")  # in the order in which they are written
# The key's name -> the number Windows has for it, whatever the language of the keyboard is.
CODES = {
    **{sign: ord(sign) for sign in ascii_uppercase + digits},
    **{f"Num {digit}": 0x60 + digit for digit in range(10)},
    # Windows keeps F12 for itself.
    **{f"F{number}": 0x6F + number for number in range(1, 25) if number != 12},
    "Page Up": 0x21,
    "Page Down": 0x22,
    "End": 0x23,
    "Home": 0x24,
    "Left": 0x25,
    "Up": 0x26,
    "Right": 0x27,
    "Down": 0x28,
    "Insert": 0x2D,
}
NAMES = {code: name for name, code in CODES.items()}
EXTRA_KEYS = {f"F{number}" for number in range(13, 25)}  # typed by nobody, sent by stream decks


@dataclass(frozen=True)
class Keys:
    held: tuple[str, ...]
    key: str

    def __str__(self) -> str:
        return "+".join((*self.held, self.key))

    @property
    def code(self) -> int:
        return CODES[self.key]

    @property
    def is_suited(self) -> bool:
        """Whether nobody presses them while typing, or to steer another program."""
        return self.key in EXTRA_KEYS or len(self.held) >= 2


def pressed_keys(code: int, held: Collection[str]) -> Keys:
    """Raises AppError when these keys cannot be a hotkey."""
    keys = Keys(tuple(name for name in HELD if name in held), NAMES.get(code, ""))
    if not keys.key or not keys.is_suited:
        raise AppError(
            "These keys cannot be a hotkey",
            "Hold two of Ctrl, Alt and Shift, and press a letter, a number or a function key",
        )
    return keys


def read_keys(words: str | None) -> Keys | None:
    """Keys as the settings have them, such as "Ctrl+Alt+K". None when they are not usable."""
    parts = [" ".join(part.split()).casefold() for part in (words or "").split("+")]
    known = {name.casefold(): name for name in (*HELD, *CODES)}
    if any(part not in known for part in parts):
        return None
    *held, key = (known[part] for part in parts)
    if key in HELD or any(name not in HELD for name in held):
        return None
    keys = Keys(tuple(name for name in HELD if name in held), key)
    return keys if keys.is_suited else None
