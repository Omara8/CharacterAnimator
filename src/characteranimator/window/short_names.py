"""Shortens the names that people give, so that a long one never pushes the words around it away."""

LONGEST = 32


def shortened(name: str, longest: int = LONGEST) -> str:
    return name if len(name) <= longest else f"{name[: longest - 1]}…"
