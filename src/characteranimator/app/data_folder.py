"""The folder with the user's settings and characters, made the first time it is needed."""

from pathlib import Path

from characteranimator.app.errors import AppError

CHARACTERS_FOLDER = "puppets"


def ready_characters_folder(project_root: Path) -> Path:
    """The folder of the characters. It and the data folder around it are made when missing."""
    folder = project_root / CHARACTERS_FOLDER
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise AppError(
            f"Could not make the folder {folder}: {error.strerror or error}",
            "Check that there is free space and that you may write there",
        ) from error
    return folder
