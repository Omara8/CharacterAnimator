"""Mouth shapes from Rhubarb, run on several pieces of the recording at once."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import psutil
import soundfile

from characteranimator.core.stage import StageError
from characteranimator.core.temporary import work_folder
from characteranimator.core.tools import run_process
from characteranimator.transcribing.samples import SAMPLE_RATE
from characteranimator.transcribing.silence import Span, measure_level, split_at_silences
from characteranimator.transcribing.timing import TimedWord

LONGEST_PIECE_S = 15.0
PIECE_TIMEOUT_SECONDS = 600
CLOSED_MOUTH = "X"


def find_mouth_cues(
    rhubarb: Path, samples: np.ndarray, words: list[TimedWord], language: str
) -> list[dict]:
    """Rhubarb's `mouthCues` for the whole recording, with a closed mouth in the silences."""
    pieces = split_at_silences(measure_level(samples, SAMPLE_RATE), LONGEST_PIECE_S)
    recogniser = "pocketSphinx" if language == "en" else "phonetic"

    def cues_for(piece: Span) -> list[dict]:
        sound = piece.cut(samples, SAMPLE_RATE)
        return _run_rhubarb(rhubarb, sound, _dialog(words, piece), recogniser)

    with ThreadPoolExecutor(max_workers=psutil.cpu_count(logical=False) or 1) as pool:
        cues = list(pool.map(cues_for, pieces))
    return merge_cues(pieces, cues, len(samples) / SAMPLE_RATE)


def merge_cues(pieces: list[Span], cues: list[list[dict]], duration: float) -> list[dict]:
    """One list of cues without holes: each piece's cues moved into place, silence between."""
    merged: list[dict] = []
    position = 0.0
    for piece, piece_cues in zip(pieces, cues, strict=True):
        merged.append(_cue(position, piece.start, CLOSED_MOUTH))
        for cue in piece_cues:
            end = min(piece.start + cue["end"], piece.end)
            merged.append(_cue(piece.start + cue["start"], end, cue["value"]))
        position = piece.end
    merged.append(_cue(position, duration, CLOSED_MOUTH))
    return [cue for cue in merged if cue["end"] > cue["start"]]


def _cue(start: float, end: float, value: str) -> dict:
    return {"start": round(start, 2), "end": round(end, 2), "value": value}


def _dialog(words: list[TimedWord], piece: Span) -> str:
    """The words spoken during the piece, which help Rhubarb hear them."""
    return " ".join(w.word for w in words if piece.start <= (w.start + w.end) / 2 < piece.end)


def _run_rhubarb(rhubarb: Path, samples: np.ndarray, dialog: str, recogniser: str) -> list[dict]:
    with work_folder() as folder:
        sound_file = Path(folder) / "piece.wav"
        dialog_file = Path(folder) / "dialog.txt"
        cues_file = Path(folder) / "cues.json"
        soundfile.write(sound_file, samples, SAMPLE_RATE, subtype="PCM_16")
        dialog_file.write_text(dialog, encoding="utf-8")
        process = run_process(
            rhubarb,
            *("-q", "-f", "json", "-r", recogniser, "--extendedShapes", "GHX", "--threads", "1"),
            *("-d", str(dialog_file), "-o", str(cues_file), str(sound_file)),
            timeout=PIECE_TIMEOUT_SECONDS,
        )
        if process is None or process.returncode != 0 or not cues_file.is_file():
            detail = process.stderr.strip() if process else "Rhubarb did not finish"
            raise StageError(f"Rhubarb failed: {detail}")
        return json.loads(cues_file.read_text(encoding="utf-8"))["mouthCues"]
