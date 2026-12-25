"""Empty files that look like an AI folder with the voice engine and a voice model in it."""

from characteranimator.ai_folder import HELPER, AiFolder
from characteranimator.voices.speaking_models import MODELS


def install_engine(path) -> AiFolder:
    folder = AiFolder(path)
    (folder.packages / "torch").mkdir(parents=True)
    folder.python.parent.mkdir(parents=True, exist_ok=True)
    folder.python.touch()
    return folder


def install_model(folder: AiFolder, name="omnivoice") -> None:
    model = next(model for model in MODELS if model.id == name)
    for file in (*model.files, f"{HELPER}/{model.package}/__init__.py"):
        target = folder.model(name) / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
