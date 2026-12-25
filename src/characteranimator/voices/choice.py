"""Turns the user's voice settings into a request the voice engine can carry out."""

from pathlib import Path

from characteranimator.config import VoiceSettings
from characteranimator.voices.engine import VoiceEngine, VoiceError, VoiceModel, VoiceRequest

FIX_PICK_VOICE = "Choose a sound file to copy the voice from in the settings"
FIX_PICK_MODEL = "Choose a voice model that is ready in the settings"
FIX_INSTALL_MODEL = "Download it in Settings, under Models, or choose another one"


def is_configured(settings: VoiceSettings) -> bool:
    return bool(settings.model or settings.voice or settings.sample)


def choose_model(settings: VoiceSettings, engine: VoiceEngine) -> VoiceModel:
    """The model the user asked for, or the voice engine's default."""
    models = engine.list_models()
    if settings.model:
        matches = [model for model in models if model.id == settings.model]
        problem = f"There is no voice model called '{settings.model}'"
    else:
        matches = [model for model in models if model.is_default]
        problem = "No voice model is chosen"
    if not matches:
        raise VoiceError(problem, FIX_PICK_MODEL)
    chosen = matches[0]
    if not chosen.available:
        raise VoiceError(
            f"The voice model {chosen.name} is not ready: {chosen.note}", FIX_INSTALL_MODEL
        )
    return chosen


def build_request(
    settings: VoiceSettings, model: VoiceModel, engine: VoiceEngine, base_folder: Path
) -> VoiceRequest:
    """Check the chosen voice and describe it. A relative sample path starts at `base_folder`."""
    _check_voice_fits(settings, model)
    _check_language(settings.language, model)
    if settings.voice and settings.voice not in {voice.id for voice in engine.list_voices()}:
        raise VoiceError(f"There is no saved voice called '{settings.voice}'", FIX_PICK_VOICE)
    sample = base_folder / settings.sample if settings.sample else None
    if sample and not sample.is_file():
        raise VoiceError(f"The voice sample was not found: {sample}", FIX_PICK_VOICE)
    return VoiceRequest(
        model=model.id,
        voice=settings.voice,
        sample=sample,
        sample_text=settings.sample_text if sample else None,
        language=settings.language,
        speed=settings.speed,
    )


def _check_language(language: str, model: VoiceModel) -> None:
    if model.languages is None:
        return
    if language.casefold() not in {known.casefold() for known in model.languages}:
        raise VoiceError(
            f"The voice model {model.name} does not speak {language}",
            f"Choose another voice model, or one of these languages: {', '.join(model.languages)}",
        )


def _check_voice_fits(settings: VoiceSettings, model: VoiceModel) -> None:
    if settings.voice and settings.sample:
        raise VoiceError(
            "Both a saved voice and a voice sample are chosen", "Keep only one of them"
        )
    has_voice = bool(settings.voice or settings.sample)
    if has_voice and model.can_copy_voices is False:
        raise VoiceError(
            f"The voice model {model.name} only has its own voices and cannot use yours",
            "Choose another voice model, or remove the saved voice or sample from the settings",
        )
    if not has_voice and model.can_copy_voices:
        raise VoiceError("No voice is chosen yet", FIX_PICK_VOICE)
