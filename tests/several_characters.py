"""A video with several characters whose voices are tones and whose films are text files."""

from contextlib import contextmanager
from threading import Event

import numpy as np
import soundfile

from characteranimator.app.engine import PipelineEngine, VideoMaker
from characteranimator.app.job_events import Job, JobRequest
from characteranimator.app.job_hooks import JobHooks
from characteranimator.app.layered_engine import LayeredEngine
from characteranimator.app.layered_videos import LayeredVideos
from characteranimator.app.line_voices import LineVoices
from characteranimator.app.stage_status import StageStatusReader
from characteranimator.app.video_file import read_details
from characteranimator.app.videos import VideoLibrary
from characteranimator.core.manifest import Manifest
from characteranimator.core.registry import Registry
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.voices.conversion import SAMPLE_RATE

LETTER_S = 0.1  # how long the tone is for each letter of a script
QUIET_S = 0.2  # around the tone
VIDEO = "Talk"

STEPS = Manifest.model_validate(
    {
        "sources": ["script.txt", "recording.wav"],
        "stages": [
            {
                "name": "voice",
                "tool": "voice",
                "optional_inputs": ["script.txt", "recording.wav"],
                "outputs": ["voice.wav"],
                "settings": ["voice"],
            },
            {"name": "film", "tool": "film", "inputs": ["voice.wav"], "outputs": ["film.txt"]},
        ],
    }
)


def write_tone(file, seconds):
    tone = 0.3 * np.sin(2 * np.pi * 220 * np.arange(round(seconds * SAMPLE_RATE)) / SAMPLE_RATE)
    quiet = np.zeros(round(QUIET_S * SAMPLE_RATE))
    soundfile.write(file, np.concatenate([quiet, tone, quiet]), SAMPLE_RATE, subtype="PCM_16")


class World:
    def __init__(self, folder):
        self.folder = folder
        self.spoken = []  # every text a voice was made for
        self.filmed = []  # the layers, in the order in which they were filmed
        self.fails = set()  # layers that cannot be filmed
        self.events = []
        self.stop = Event()
        self.stop_after = None  # how many spoken texts until the user presses Stop
        self.awake_times = 0
        registry = self._registry()
        status = StageStatusReader(lambda _character: STEPS, registry)
        self.videos = VideoLibrary(folder / "videos", self._read_status)
        self.layered = LayeredVideos(
            self.videos, lambda layer: status.read(self.context(layer)), str.title
        )
        layers = LayeredEngine(
            self.layered,
            VideoMaker(lambda _character: STEPS, registry),
            self.context,
            LineVoices(lambda _character: STEPS, registry, self._awake),
            rest_s=0,
        )
        self.engine = PipelineEngine(
            lambda _character: STEPS,
            registry,
            lambda video: self.context(self.videos.folder(video)),
            layers,
        )

    def start(self, *characters, script=""):
        for character in characters:
            place = self.folder / "puppets" / character
            place.mkdir(parents=True, exist_ok=True)
            (place / "model.glb").write_bytes(b"glTF")
        self.layered.create(VIDEO, list(characters))
        self.videos.save_script(VIDEO, script)

    def make(self, **wishes):
        self.events.clear()
        self.stop.clear()
        request = JobRequest(VIDEO, **wishes)
        return self.engine.run(request, JobHooks(Job(1, request), self.events.append, self.stop))

    def layer(self, name):
        return self.layered.layers(VIDEO).folder(name)

    def context(self, folder):
        details = read_details(folder)
        character = self.folder / "puppets" / details.character if details.character else None
        config = {"voice": details.overrides.get("voice", {})}
        return StageContext(folder, self.folder, config, {}, character)

    def _read_status(self, folder):
        return self.layered.stages(folder) if read_details(folder).kind == "layered" else []

    @contextmanager
    def _awake(self, _folder, _log, _check_stop):
        self.awake_times += 1
        yield

    def _registry(self):
        world = self

        class Voice(Stage):
            def run(self, context):
                recording = context.video_dir / "recording.wav"
                target = context.video_dir / "voice.wav"
                if recording.is_file():
                    target.write_bytes(recording.read_bytes())
                    return StageResult()
                text = (context.video_dir / "script.txt").read_text(encoding="utf-8")
                world.spoken.append(text)
                write_tone(target, LETTER_S * len(text))
                if len(world.spoken) == world.stop_after:
                    world.stop.set()
                return StageResult()

        class Film(Stage):
            def run(self, context):
                if context.video_dir.name in world.fails:
                    raise StageError("no light", "Turn it on")
                world.filmed.append(context.video_dir.name)
                (context.video_dir / "film.txt").write_text("film", encoding="utf-8")
                return StageResult()

        registry = Registry()
        registry.register("voice", Voice)
        registry.register("film", Film)
        return registry
