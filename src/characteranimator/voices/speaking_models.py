"""The voice models the engine can run, and whether they are in the AI folder."""

from dataclasses import dataclass

from characteranimator.ai_folder import HELPER, AiFolder
from characteranimator.voices.engine import VoiceModel
from characteranimator.voices.licences import licence_for


@dataclass(frozen=True)
class SpeakingModel:
    id: str  # its folder's name in the AI folder
    name: str
    package: str  # the Python package that runs it, in its helper folder
    files: tuple[str, ...]
    languages: tuple[str, ...] | None = None  # None = more than are worth listing
    sets_speed: bool = True


QWEN = SpeakingModel(
    id="qwen3-tts-1.7b",
    name="Qwen3-TTS 1.7B",
    package="qwen_tts",
    files=(
        "config.json",
        "generation_config.json",
        "merges.txt",
        "model.safetensors",
        "preprocessor_config.json",
        "tokenizer_config.json",
        "vocab.json",
        "speech_tokenizer/config.json",
        "speech_tokenizer/model.safetensors",
        "speech_tokenizer/preprocessor_config.json",
    ),
    languages=(
        "Chinese",
        "English",
        "French",
        "German",
        "Italian",
        "Japanese",
        "Korean",
        "Portuguese",
        "Russian",
        "Spanish",
    ),
    sets_speed=False,
)
OMNIVOICE = SpeakingModel(
    id="omnivoice",
    name="OmniVoice",
    package="omnivoice",
    files=(
        "config.json",
        "model.safetensors",
        "tokenizer.json",
        "tokenizer_config.json",
        "audio_tokenizer/config.json",
        "audio_tokenizer/model.safetensors",
        "audio_tokenizer/preprocessor_config.json",
    ),
)
MODELS = (QWEN, OMNIVOICE)


def speaking_models(folder: AiFolder) -> list[VoiceModel]:
    """Every model the engine can run. The first complete one is used when none is chosen."""
    models = []
    for model in MODELS:
        place = folder.model(model.id)
        needed = (*model.files, f"{HELPER}/{model.package}/__init__.py")
        missing = [file for file in needed if not (place / file).is_file()]
        models.append(
            VoiceModel(
                id=model.id,
                name=model.name,
                licence=licence_for(model.id),
                available=not missing,
                is_default=not missing and not any(other.is_default for other in models),
                can_copy_voices=True,
                note=f"{missing[0]} is not in {place}" if missing else "",
                languages=model.languages,
                sets_speed=model.sets_speed,
            )
        )
    return models
