"""Checks for the voice engine and its voice models in the AI folder."""

from characteranimator.ai_folder import AiFolder
from characteranimator.doctor.status import CheckResult, Status, Step, fix_by_hand
from characteranimator.voices.speaking_models import speaking_models

LABEL = "Voice engine (makes a voice from a script)"
DETAIL = (
    "Optional: your own recording always works without it. This check does not make a test voice."
)
FIX_FOLDER = fix_by_hand(
    "Set ai_folder in config.yaml to the folder that has the voice engine in it"
)
FIX_MODEL = "Put every file of a voice model back in its folder, then check again"


def check_voice_engine(folder: AiFolder) -> CheckResult:
    """An engine that is not running is ready too: the app starts it when a video needs it."""
    if not folder.has_engine:
        note = f"there is no voice engine in {folder.path}"
        engine = Step("Installed", Status.MISSING, note)
        return CheckResult(LABEL, Status.MISSING, False, "", DETAIL, FIX_FOLDER, (engine,))
    engine = Step("Installed", Status.READY, str(folder.engine))
    models = speaking_models(folder)
    ready = [model.name for model in models if model.available]
    if ready:
        model = Step("A voice model is ready", Status.READY, ", ".join(ready))
    else:
        note = "; ".join(f"{model.name}: {model.note}" for model in models)
        model = Step("A voice model is ready", Status.NOT_FULLY_READY, note)
    fix = "" if ready else FIX_MODEL
    return CheckResult(LABEL, model.status, False, str(folder.path), DETAIL, fix, (engine, model))
