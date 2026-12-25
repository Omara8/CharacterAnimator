"""The one folder for all AI files: the voice engine, and one folder for each model."""

import sys
from dataclasses import dataclass
from pathlib import Path

SETTING = "ai_folder"
USUAL_NAME = "AI Models"  # in the project folder, until the user chooses another place
ENGINE = "engine"
ENGINE_PYTHON = "python3.11"  # the name of its program and of its folder, except on Windows
HELPER = "helper"  # in a model's folder: the Python packages that only this model needs


@dataclass(frozen=True)
class AiFolder:
    path: Path

    @property
    def engine(self) -> Path:
        return self.path / ENGINE

    @property
    def python(self) -> Path:
        """The voice engine has a Python of its own, because its packages do not fit the app's."""
        if sys.platform == "win32":
            return self.engine / "python.exe"
        return self.engine / "bin" / ENGINE_PYTHON

    @property
    def packages(self) -> Path:
        if sys.platform == "win32":
            return self.engine / "Lib" / "site-packages"
        return self.engine / "lib" / ENGINE_PYTHON / "site-packages"

    @property
    def card_libraries(self) -> Path:
        """NVIDIA's files, which hearing the words needs too. On Windows they are all in this
        folder, on Linux each library has a folder of its own in it, and macOS has none."""
        if sys.platform.startswith("linux"):
            return self.packages / "nvidia"
        return self.packages / "torch" / "lib"

    @property
    def cache(self) -> Path:
        """Where the engine's libraries may keep files, so that they never use another drive."""
        return self.path / "cache"

    @property
    def has_engine(self) -> bool:
        return self.python.is_file() and (self.packages / "torch").is_dir()

    def model(self, name: str) -> Path:
        return self.path / name


def ai_folder(config: dict, project_root: Path) -> AiFolder:
    """The folder the user chose in the settings. A relative path starts at the project folder."""
    return AiFolder((project_root / (config.get(SETTING) or USUAL_NAME)).resolve())
