"""The acting stage: decides what a 3D character does with its body and face, frame by frame."""

import json
import math
from collections.abc import Iterable, Mapping
from pathlib import Path

import soundfile

from characteranimator.character_kind import MODEL_FILE
from characteranimator.config import (
    CameraPlace,
    PerformanceSettings,
    camera_places,
    output_settings,
    performance_settings,
)
from characteranimator.core.stage import Stage, StageContext, StageError, StageResult
from characteranimator.figure.character import Character, load_character
from characteranimator.figure.glb import ModelError
from characteranimator.performance.bake import perform
from characteranimator.performance.blocking import Blocking
from characteranimator.performance.choosing import GesturePlanner
from characteranimator.performance.looking import camera_looks, screen_looks
from characteranimator.performance.own_clips import moves_the_legs
from characteranimator.performance.planner import OwnMove, PerformancePlanner
from characteranimator.performance.shots import CameraCrew, CrewShots
from characteranimator.performance.speech import Speech, Word, read_speech
from characteranimator.performance.standpoint import Standpoint
from characteranimator.performance.tags import Tag, camera_tags, own_tags, unknown_tags
from characteranimator.performance.turning import TurningBlocking
from characteranimator.script import read_script

PLAN_FILE = "acting_plan.json"
PERFORMANCE_FILE = "performance.npz"
WALK_IN_LEAD_S, STANDING_LEAD_S, FINISHED_TAIL_S = 2.0, 0.5, 1.5


def _standpoint(settings: PerformanceSettings) -> Standpoint:
    return Standpoint(
        settings.body == "full",
        math.radians(settings.bearing),
        math.radians(settings.camera_height),
        settings.camera_zoom,
    )


def _planner(
    settings: PerformanceSettings, cameras: Mapping[str, CameraPlace]
) -> PerformancePlanner:
    seed, beside_screen = settings.seed, settings.looks_at == "screen"
    crew = CameraCrew(
        _standpoint(settings),
        settings.camera_moves,
        seed,
        beside_screen=beside_screen,
        named={name: _standpoint(settings.seen_from(place)) for name, place in cameras.items()},
    )
    roam = 0.0 if settings.stands_still else settings.roam
    blocking = Blocking(seed, roam=roam, walk_in=_walks_in(settings))
    if not beside_screen:
        blocking = TurningBlocking(blocking, crew, is_planted=settings.body == "torso")
    return PerformancePlanner(
        GesturePlanner(seed),
        blocking,
        CrewShots(crew, seed, follows=roam > 0 or _walks_in(settings)),
        screen_looks if beside_screen else camera_looks,
    )


def _walks_in(settings: PerformanceSettings) -> bool:
    return settings.walk_in and not settings.is_transparent and not settings.stands_still


def _silence_around(settings: PerformanceSettings) -> tuple[float, float]:
    """Seconds before and after the voice. A transparent video starts and ends with its voice."""
    if settings.is_transparent:
        return 0.0, 0.0
    return (WALK_IN_LEAD_S if _walks_in(settings) else STANDING_LEAD_S), FINISHED_TAIL_S


def _hear(video_dir: Path, fps: int, lead_s: float) -> Speech:
    words = json.loads((video_dir / "words.json").read_text(encoding="utf-8"))
    samples, rate = soundfile.read(video_dir / "voice.wav", dtype="float32")
    spoken = [Word(w["word"], w["start"], w["end"], w["tag"], w.get("camera", "")) for w in words]
    return read_speech(spoken, samples, rate, fps, lead_s)


def _own_moves(character: Character) -> list[OwnMove]:
    return [
        OwnMove(clip.name, clip.seconds, moves_the_legs(clip, character.skeleton))
        for clip in character.clips.moves
    ]


def _tag_warnings(script: str, more: Iterable[Tag]) -> list[str]:
    return [
        f"[{tag.name}] on line {tag.line} is not a mood, a move or a camera, so it was ignored"
        for tag in unknown_tags(script, more=more)
    ]


class Acting(Stage):
    requirements = ("python:soundfile",)

    def run(self, context: StageContext) -> StageResult:
        if context.puppet_dir is None:
            raise StageError("No character was chosen", "Choose a character for this video")
        settings = performance_settings(context.config)
        fps = output_settings(context.config).fps
        lead_s, tail_s = _silence_around(settings)
        speech = _hear(context.video_dir, fps, lead_s)
        try:
            character = load_character(context.puppet_dir / MODEL_FILE)
        except ModelError as error:
            raise StageError(str(error), error.fix) from error
        cameras = camera_places(context.config)
        plan = _planner(settings, cameras).plan(
            speech, lead_s=lead_s, tail_s=tail_s, seed=settings.seed, own=_own_moves(character)
        )
        plan.save(context.video_dir / PLAN_FILE)
        cues = json.loads((context.video_dir / "mouth_cues.json").read_text(encoding="utf-8"))
        context.log(f"acting: {len(plan.moves)} moves planned; working out {plan.frames} frames")
        performance = perform(plan, speech, cues["mouthCues"], character)
        performance.save(context.video_dir / PERFORMANCE_FILE)
        return StageResult(
            warnings=_tag_warnings(
                read_script(context.video_dir),
                [*camera_tags(cameras), *own_tags(character.clips.names)],
            ),
            metrics={
                "frames": len(performance),
                "moves": len(plan.moves),
                "different_moves": len({move.name for move in plan.moves}),
                "shots": len(plan.shots),
            },
        )
