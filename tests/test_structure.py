"""The parts of the app only depend on each other in one direction."""

import ast
from collections import defaultdict
from pathlib import Path

import characteranimator

ROOT = Path(characteranimator.__file__).parent
ENTRY = "programs/start.py"  # starts whichever part was asked for


def part_of(module: str) -> str:
    """The folder of a module, or the module itself when it is in none."""
    return module.split(".")[1]


def uses() -> dict[str, set[str]]:
    found = defaultdict(set)
    for file in ROOT.rglob("*.py"):
        inside = file.relative_to(ROOT)
        if inside.as_posix() == ENTRY:
            continue
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom) or not (node.module or "").startswith(
                "characteranimator"
            ):
                continue
            modules = (
                [node.module]
                if "." in node.module
                else [f"{node.module}.{name.name}" for name in node.names]
            )
            found[Path(inside.parts[0]).stem].update(part_of(module) for module in modules)
    return found


def test_no_two_parts_need_each_other():
    parts = uses()
    assert parts["window"] >= {"app", "service"}
    pairs = {
        tuple(sorted((one, other)))
        for one, others in parts.items()
        for other in others
        if one != other and one in parts.get(other, ())
    }
    assert not pairs
