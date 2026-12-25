"""The voice engine as a program without a window, started and stopped by this app."""

import json
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from characteranimator.ai_folder import AiFolder
from characteranimator.core.processes import NO_WINDOW
from characteranimator.core.temporary import temporary_file
from characteranimator.voices.engine import VoiceError

WORKER = Path(__file__).with_name("speaking_worker.py")
LOG_FILE = "voice-engine.log"
LOOK_AGAIN_SECONDS = 0.2
OFFLINE = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}  # read local files only


class SpeakingProcess:
    """It ends when its input closes, so it does not outlive this app, even after a crash."""

    def __init__(self, folder: AiFolder, model: str):
        self.log_file = temporary_file(LOG_FILE)
        with self.log_file.open("wb") as log:
            self._process = subprocess.Popen(
                [str(folder.python), "-I", "-X", "utf8", str(WORKER), str(folder.model(model))],
                cwd=folder.path,
                env=os.environ | OFFLINE | {"HF_HOME": str(folder.cache)},
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=log,
                creationflags=NO_WINDOW,
            )
        self._answers: SimpleQueue[bytes] = SimpleQueue()  # an empty one means that it ended
        Thread(target=self._read_answers, daemon=True).start()

    def send(self, request: dict) -> None:
        try:
            self._process.stdin.write(json.dumps(request).encode() + b"\n")
            self._process.stdin.flush()
        except OSError as error:
            raise self._ended() from error

    def answer(self, check_stop: Callable[[], None], longest: float) -> dict:
        """The next answer. Waits at most `longest` seconds, and gives up when asked to stop."""
        give_up_at = time.monotonic() + longest
        while True:
            check_stop()
            try:
                line = self._answers.get(timeout=LOOK_AGAIN_SECONDS)
            except Empty:
                if time.monotonic() > give_up_at:
                    raise VoiceError(
                        "The voice engine took too long", "Close other heavy programs and try again"
                    ) from None
                continue
            if not line.endswith(b"\n"):
                raise self._ended()
            return json.loads(line)

    def has_ended(self) -> bool:
        return self._process.poll() is not None

    def stop(self) -> None:
        """At once: it has nothing to save."""
        self._process.kill()
        self._process.wait()

    def _read_answers(self) -> None:
        for line in self._process.stdout:
            self._answers.put(line)
        self._answers.put(b"")

    def _ended(self) -> VoiceError:
        return VoiceError(
            "The voice engine stopped by itself",
            f"Try again. If it keeps happening, look in {self.log_file}",
        )
