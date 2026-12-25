"""Speaks text with a voice model. Runs in the voice engine's own Python, not in the app's.

The app starts it, writes one request per line (JSON) and reads one answer per line. It ends when
its input closes, so it never outlives the app. Everything else it prints goes to its log.
"""

import base64
import json
import os
import sys
from abc import ABC, abstractmethod
from pathlib import Path


def _own_output():
    """The pipe to the app. Libraries that print to the usual output write to the log instead."""
    pipe = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)
    return pipe


def _best_device() -> tuple[str, str]:
    """PyTorch's name for the fastest place to run a model on this computer, and ours."""
    import torch

    if torch.cuda.is_available():
        return "cuda", "graphics card"
    if torch.backends.mps.is_available():
        return "mps", "graphics card"
    return "cpu", "processor"


QWEN_BYTES_PER_LINE = 1_700_000_000  # memory for one line of usual length, with room to spare


class Speaker(ABC):
    """One voice model. A subclass loads it into `_model`."""

    def __init__(self):
        self._sample = None  # the one in `_prompt`
        self._prompt = None

    def speak(self, request: dict) -> dict:
        import torch

        prompt = self._prompt_for(request["sample"], request["sample_text"])
        torch.manual_seed(request["seed"])  # the same number gives the same take
        texts = request["texts"][: self._lines_at_once()]
        try:
            sounds, sample_rate = self._make(texts, request, prompt)
        except torch.OutOfMemoryError:
            if len(texts) == 1:
                raise
            sounds = None
        if sounds is None:  # outside `except`, which would keep the memory in use
            torch.cuda.empty_cache()
            sounds, sample_rate = self._make(texts[:1], request, prompt)
        return {
            "sounds": [
                base64.b64encode(sound.astype("<f4").tobytes()).decode("ascii") for sound in sounds
            ],
            "sample_rate": sample_rate,
        }

    def _lines_at_once(self) -> int:
        return 1

    def _prompt_for(self, sample: str, words: str):
        """What the model needs to know about a voice, worked out once for all lines."""
        if self._sample != (sample, words):
            self._prompt = self._model.create_voice_clone_prompt(ref_audio=sample, ref_text=words)
            self._sample = (sample, words)
        return self._prompt

    @abstractmethod
    def _make(self, texts: list[str], request: dict, prompt) -> tuple:
        """The sound of each text as an array of one channel, and their sample rate."""


class OmniVoiceSpeaker(Speaker):
    def __init__(self, folder: Path, device: str):
        import torch
        from omnivoice import OmniVoice

        super().__init__()
        self._model = OmniVoice.from_pretrained(
            str(folder),
            device_map=device,
            dtype=torch.float16 if device == "cuda" else torch.float32,
        )

    def _make(self, texts: list[str], request: dict, prompt) -> tuple:
        audio = self._model.generate(
            text=texts[0],
            language=request["language"],
            speed=request["speed"],
            voice_clone_prompt=prompt,
            num_step=request["steps"],
            guidance_scale=2.0,
            denoise=True,
            postprocess_output=True,
        )[0]
        return [audio.squeeze(0).float().cpu().numpy()], self._model.sampling_rate


class QwenSpeaker(Speaker):
    """It has no setting for the speed or for the number of steps."""

    def __init__(self, folder: Path, device: str):
        import torch
        from qwen_tts import Qwen3TTSModel

        super().__init__()
        self._model = Qwen3TTSModel.from_pretrained(
            str(folder),
            device_map=device,
            dtype=torch.bfloat16 if device == "cuda" else torch.float32,
        )

    def _lines_at_once(self) -> int:
        """Several lines take hardly longer than one, but each needs memory of its own."""
        import torch

        if not torch.cuda.is_available():
            return 1
        free, _ = torch.cuda.mem_get_info()
        unused = torch.cuda.memory_reserved() - torch.cuda.memory_allocated()
        return max(1, int((free + unused) / QWEN_BYTES_PER_LINE))

    def _make(self, texts: list[str], request: dict, prompt) -> tuple:
        return self._model.generate_voice_clone(
            text=texts,
            language=[request["language"]] * len(texts),
            voice_clone_prompt=prompt * len(texts),
        )


SPEAKERS = {"qwen3_tts": QwenSpeaker, "omnivoice": OmniVoiceSpeaker}  # by config.json's model_type


def load_speaker(folder: Path) -> tuple[Speaker, str]:
    """The model in this folder, and where it runs."""
    kind = json.loads((folder / "config.json").read_text(encoding="utf-8"))["model_type"]
    # Before the engine's own packages, which may hold other versions.
    sys.path.insert(0, str(folder / "helper"))
    device, where = _best_device()
    return SPEAKERS[kind](folder, device), where


def _answer(work) -> dict:
    try:
        return work()
    except Exception as error:  # noqa: BLE001 (the app shows it, whatever it is)
        import traceback

        traceback.print_exc()
        return {"error": str(error) or type(error).__name__}


def main() -> None:
    output = _own_output()

    def send(answer: dict) -> None:
        output.write(json.dumps(answer) + "\n")
        output.flush()

    speaker = None

    def load() -> dict:
        nonlocal speaker
        speaker, where = load_speaker(Path(sys.argv[1]))
        return {"ready": where}

    send(_answer(load))
    if speaker is None:
        return
    for line in sys.stdin.buffer:
        request = json.loads(line)
        send(_answer(lambda request=request: speaker.speak(request)))


if __name__ == "__main__":
    main()
