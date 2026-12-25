"""What a check of a character found."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    level: str  # "error" stops the character from being used, "warning" does not
    message: str
    fix: str = ""
