"""The speech models in the AI folder, and which one to use. Nothing is ever downloaded."""

import json
from dataclasses import dataclass
from pathlib import Path

from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError

ENGLISH_ONLY = "English only"
MANY_LANGUAGES = "about 100 languages"
# Whisper models that know more than English have more entries than this in their vocabulary.
ENGLISH_VOCABULARY_SIZE = 51864

WEIGHTS_FILE = "model.bin"
NEEDED_FILES = (WEIGHTS_FILE, "config.json", "tokenizer.json")  # a missing one is downloaded
# Other models share the weights file name. Only Whisper has this in its config.json.
WHISPER_CONFIG_KEY = "suppress_ids_begin"

FIX_NO_MODEL = (
    "Choose the folder for AI models in the settings (ai_folder in config.yaml), or the folder of "
    "any faster-whisper speech model (speech.model), for example Systran/faster-whisper-small"
)


@dataclass(frozen=True)
class SpeechModel:
    name: str
    folder: Path
    size_bytes: int
    languages: str

    @property
    def size_gb(self) -> float:
        return self.size_bytes / 1e9

    def understands(self, language: str | None) -> bool:
        return self.languages == MANY_LANGUAGES or language in (None, "en")

    def is_called(self, name: str) -> bool:
        """Whether `name` is the full name, the short one ("large-v3") or a path to either."""
        full = self.name.casefold()
        short = full.replace("faster-", "").replace("whisper-", "")
        return Path(name).name.casefold() in (full, short)


def find_models(folder: Path) -> list[SpeechModel]:
    """Every speech model in this folder, each in its own, largest (most accurate) first."""
    models = [model for each in folder.glob("*/") if (model := _read_model(each.name, each))]
    return sorted(models, key=lambda m: (m.size_bytes, m.languages == MANY_LANGUAGES), reverse=True)


def choose_model(settings: SpeechSettings, folder: Path) -> SpeechModel:
    """The model named in the settings, or else the largest one that knows the language."""
    if settings.model:
        model = _named_model(settings.model, folder)
        if not model.understands(settings.language):
            raise StageError(
                f"The speech model {model.name} only knows English, "
                f"but the language is set to '{settings.language}'",
                "Choose another speech model or language in the settings",
            )
        return model
    for model in find_models(folder):
        if model.understands(settings.language):
            return model
    raise StageError(f"No speech model that can be used was found in {folder}", FIX_NO_MODEL)


def _named_model(name: str, folder: Path) -> SpeechModel:
    if in_folder := _read_model(Path(name).name, Path(name)):
        return in_folder
    models = find_models(folder)
    for model in models:
        if model.is_called(name):
            return model
    fix = FIX_NO_MODEL
    if models:
        fix = f"Choose one of these in the settings: {', '.join(model.name for model in models)}"
    raise StageError(f"The speech model '{name}' was not found in {folder}", fix)


def _read_model(name: str, folder: Path) -> SpeechModel | None:
    """The faster-whisper model in this folder, or None if it is anything else or incomplete."""
    weights, config = folder / WEIGHTS_FILE, folder / "config.json"
    vocabulary = next(folder.glob("vocabulary.*"), None)
    if not (vocabulary and all((folder / file).is_file() for file in NEEDED_FILES)):
        return None
    try:
        if WHISPER_CONFIG_KEY not in json.loads(config.read_text(encoding="utf-8")):
            return None
        vocabulary_size = _vocabulary_size(vocabulary)
    except (OSError, ValueError):
        return None
    languages = MANY_LANGUAGES if vocabulary_size > ENGLISH_VOCABULARY_SIZE else ENGLISH_ONLY
    return SpeechModel(name, folder, weights.stat().st_size, languages)


def _vocabulary_size(file: Path) -> int:
    text = file.read_text(encoding="utf-8")
    return len(json.loads(text)) if file.suffix == ".json" else text.count("\n")
