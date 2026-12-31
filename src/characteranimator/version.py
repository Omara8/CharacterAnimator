"""The version of the app."""

import tomllib
from importlib import metadata

from characteranimator.places import SOURCE_ROOT

APP = "characteranimator"


def app_version() -> str:
    """From the source folder its own file is asked: what is installed may be from an older one."""
    project = SOURCE_ROOT / "pyproject.toml"
    if project.is_file():
        return tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
    return metadata.version(APP)
