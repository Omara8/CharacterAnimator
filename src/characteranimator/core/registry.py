"""Maps the tool names used in the manifest to stage classes and reports what each one needs."""

import importlib.util
from pathlib import Path

from characteranimator.core.stage import Stage
from characteranimator.core.tools import ToolPathError, locate


class UnknownToolError(KeyError):
    pass


class Registry:
    def __init__(self) -> None:
        self._stages: dict[str, type[Stage]] = {}

    def register(self, tool: str, stage_class: type[Stage]) -> None:
        if tool in self._stages:
            raise ValueError(f"tool '{tool}' is already registered")
        self._stages[tool] = stage_class

    def get(self, tool: str) -> type[Stage]:
        try:
            return self._stages[tool]
        except KeyError:
            raise UnknownToolError(f"no stage is registered for tool '{tool}'") from None

    def missing_requirements(
        self, tool: str, tool_paths: dict[str, str], project_root: Path
    ) -> list[str]:
        """Describe each requirement of a tool that is not met right now."""
        missing = []
        for requirement in self.get(tool).requirements:
            kind, _, name = requirement.partition(":")
            if kind == "cmd":
                if not _command_available(name, tool_paths.get(name), project_root):
                    missing.append(f"the program '{name}'")
            elif kind == "python":
                if importlib.util.find_spec(name) is None:
                    missing.append(f"the Python module '{name}'")
            else:
                raise ValueError(f"unknown requirement '{requirement}' on tool '{tool}'")
        return missing


def _command_available(name: str, configured: str | None, project_root: Path) -> bool:
    try:
        return locate(name, configured, project_root) is not None
    except ToolPathError:
        return False
