"""Reading any recording as the plain samples the recogniser and Rhubarb both work from."""

from pathlib import Path

import numpy as np
import soundfile

from characteranimator.core.stage import StageError
from characteranimator.core.temporary import work_folder
from characteranimator.core.tools import run_process

SAMPLE_RATE = 16000
DECODE_TIMEOUT_SECONDS = 600


def read_samples(ffmpeg: Path, recording: Path) -> np.ndarray:
    """The recording as one channel of 32-bit samples at `SAMPLE_RATE`."""
    with work_folder() as folder:
        decoded = Path(folder) / "decoded.wav"
        process = run_process(
            ffmpeg,
            *("-v", "error", "-i", str(recording), "-vn"),
            *("-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_f32le", str(decoded)),
            timeout=DECODE_TIMEOUT_SECONDS,
        )
        if process is None or process.returncode != 0:
            detail = process.stderr.strip() if process else "FFmpeg did not finish"
            raise StageError(f"Could not read {recording.name}: {detail}")
        samples, _ = soundfile.read(decoded, dtype="float32")
    return samples
