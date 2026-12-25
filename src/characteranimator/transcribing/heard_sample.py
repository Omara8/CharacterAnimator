"""What is said in a voice sample, for when the user did not write it down."""

from collections.abc import Callable
from pathlib import Path

from characteranimator.ai_folder import AiFolder
from characteranimator.config import SpeechSettings
from characteranimator.core.stage import StageError
from characteranimator.transcribing.samples import read_samples
from characteranimator.transcribing.transcriber import transcribe


def words_in_sample(
    ffmpeg: Path, sample: Path, settings: SpeechSettings, folder: AiFolder, log: Callable
) -> str:
    log("voice: listening to the voice sample, because its words are not in the settings")
    heard = transcribe(read_samples(ffmpeg, sample), settings, folder, log)
    if not heard.words:
        raise StageError("No words were heard in the voice sample", "Choose another sound file")
    return " ".join(word.text.strip() for word in heard.words)
