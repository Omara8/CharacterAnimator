"""Checks for speech recognition: the model on this PC, and whether the graphics card is used."""

from characteranimator.ai_folder import AiFolder
from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError
from characteranimator.doctor.status import FIX_SYNC, CheckResult, Status
from characteranimator.transcribing.models import choose_model
from characteranimator.transcribing.processors import choose_processor

MODEL_LABEL = "Speech model (finds the words in a recording)"
ACCELERATION_LABEL = "Speech recognition on the graphics card"


def check_speech_model(settings: SpeechSettings, folder: AiFolder) -> CheckResult:
    try:
        model = choose_model(settings, folder.path)
    except StageError as error:
        return CheckResult(MODEL_LABEL, Status.MISSING, True, "", f"{error}.", error.fix)
    detail = f"{model.name}, {model.size_gb:.1f} GB, {model.languages}."
    return CheckResult(MODEL_LABEL, Status.READY, True, str(model.folder), detail)


def check_speech_acceleration(settings: SpeechSettings, folder: AiFolder) -> CheckResult:
    """Looks for the card and its libraries, without the wait of loading a model."""
    try:
        processor = choose_processor(settings.device, folder.card_libraries)
    except ImportError as error:
        return CheckResult(
            ACCELERATION_LABEL, Status.NOT_FULLY_READY, False, "", str(error), FIX_SYNC
        )
    if processor.is_card:
        detail = (
            f"{processor.reason} It will be used. If it cannot do the work (too little free "
            "memory, for example), the processor takes over."
        )
        return CheckResult(ACCELERATION_LABEL, Status.READY, False, "", detail)
    detail = f"{processor.reason} The processor will be used, which is slower but works."
    return CheckResult(ACCELERATION_LABEL, Status.NOT_FULLY_READY, False, "", detail)
