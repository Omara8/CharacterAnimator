"""Small JSON files that describe a character or a video, read and written as pydantic models."""

from pathlib import Path

from pydantic import BaseModel, ValidationError

from characteranimator.app.errors import AppError
from characteranimator.app.files import read_text, write_text_safely


def read_json[Model: BaseModel](path: Path, model: type[Model]) -> Model:
    """A missing file gives the model's defaults."""
    if not path.is_file():
        return model()
    try:
        return model.model_validate_json(read_text(path))
    except ValidationError as error:
        raise AppError(
            f"{path} is damaged, so it could not be read",
            "Correct the file in a text editor, or move it away to start with an empty one",
        ) from error


def write_json(path: Path, content: BaseModel) -> None:
    write_text_safely(path, content.model_dump_json(indent=2, exclude_none=True) + "\n")
