"""Works out every frame of a planned performance, several stretches at once."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import pairwise

import numpy as np

from characteranimator.figure.character import Character
from characteranimator.figure.performance_file import Performance
from characteranimator.figure.proportions import Proportions
from characteranimator.figure.skeleton import Skeleton
from characteranimator.performance.body import BodySolver
from characteranimator.performance.camera import film
from characteranimator.performance.choreography import Choreographer, Choreography
from characteranimator.performance.cloth import Cloth
from characteranimator.performance.emphasis import nods_and_brows
from characteranimator.performance.face import FaceActor
from characteranimator.performance.face_shapes import can_talk, fit_to_model
from characteranimator.performance.footsteps import LEFT, RIGHT, plan_ground
from characteranimator.performance.looking import looked_at
from characteranimator.performance.own_clips import ClipLayer, Run, in_turn
from characteranimator.performance.plan import Plan
from characteranimator.performance.posed import Posed
from characteranimator.performance.speech import Speech

WARM_UP_S = 4.0  # each stretch starts this much early, so cloth and wrists agree where they meet
SHORTEST_STRETCH_S = 12.0
MOST_WORKERS = 6


def _choreograph(
    plan: Plan, speech: Speech, cues: list[dict], character: Character
) -> Choreography:
    time = np.arange(plan.frames) / plan.fps
    nod, brow = nods_and_brows(speech, time, np.random.default_rng(plan.seed + 6))
    ground = plan_ground(plan.walks, plan.frames, plan.fps)
    size = character.proportions
    root = ground.root * size.leg
    camera = film(plan, root, size)
    spots = looked_at(plan.looks, camera.eye, root, size, plan.fps)
    face = FaceActor(speech, plan, cues, brow).act()
    return Choreographer(plan, ground, camera, face, spots).compose(
        nod, has_mouth_shapes=can_talk(character.shape_names())
    )


def _stretch(
    skeleton: Skeleton,
    size: Proportions,
    moves: Choreography,
    clips: ClipLayer,
    first: int,
    last: int,
) -> np.ndarray:
    warm = max(first - round(WARM_UP_S * moves.fps), 0)
    solver, cloth = BodySolver(skeleton, size, moves), Cloth(skeleton, size, moves.fps)
    ground = moves.ground

    def pose(i: int) -> tuple[Posed, np.ndarray | None]:
        posed = solver.pose(i)
        spot, facing = ground.root[i] * size.leg, ground.facing[i]
        return posed, clips.dress(posed, i / moves.fps, spot, facing)

    cloth.settle(*pose(warm))
    bones = np.empty((last - first, len(skeleton), 3, 4), "f4")
    for i in range(warm, last):
        posed, bends = pose(i)
        cloth.step(posed, bends)
        posed.follow_the_rest()
        if i >= first:
            bones[i - first] = posed.matrices()
    return bones


def worker_count(frames: int, fps: int) -> int:
    most_useful = max(1, int(frames / fps / SHORTEST_STRETCH_S))
    return min(most_useful, MOST_WORKERS, max(1, (os.cpu_count() or 2) // 2))


def _bones(character: Character, moves: Choreography, clips: ClipLayer) -> np.ndarray:
    """Every bone on every frame, worked out by several processes side by side."""
    skeleton, size = character.skeleton, character.proportions
    workers = worker_count(len(moves), moves.fps)
    if workers == 1:
        return _stretch(skeleton, size, moves, clips, 0, len(moves))
    edges = np.linspace(0, len(moves), workers + 1).astype(int).tolist()
    with ProcessPoolExecutor(workers, multiprocessing.get_context("spawn")) as pool:
        jobs = [
            pool.submit(_stretch, skeleton, size, moves, clips, first, last)
            for first, last in pairwise(edges)
        ]
        return np.concatenate([job.result() for job in jobs])


def _own_clips(plan: Plan, character: Character) -> ClipLayer:
    asked = [(character.clips.named(planned.name), planned) for planned in plan.clips]
    unknown = [planned.name for clip, planned in asked if clip is None]
    if unknown:
        raise ValueError(f"the character has no animation called {unknown[0]}")
    runs = in_turn([Run.whole(clip, planned.time) for clip, planned in asked])
    return ClipLayer(character.skeleton, character.clips, runs)


def _with_clips(
    shapes: dict[str, np.ndarray], clips: ClipLayer, plan: Plan
) -> dict[str, np.ndarray]:
    """The app's face, and wherever a clip does more with it, the clip's."""
    shapes = {name: values.copy() for name, values in shapes.items()}
    for i in range(plan.frames if clips.runs else 0):
        for name, value in clips.shapes(i / plan.fps).items():
            curve = shapes.setdefault(name, np.zeros(plan.frames))
            curve[i] = max(curve[i], value)
    return shapes


def perform(plan: Plan, speech: Speech, cues: list[dict], character: Character) -> Performance:
    clips = _own_clips(plan, character)
    moves = _choreograph(plan, speech, cues, character)
    if clips.breathes:
        moves = replace(moves, breath=np.zeros(len(moves)))
    shapes = _with_clips(fit_to_model(moves.face.shapes, character.shape_names()), clips, plan)
    names = sorted(name for name, values in shapes.items() if values.max() > 1e-3)
    values = [shapes[name] for name in names]
    leg, ground = character.proportions.leg, moves.ground
    return Performance(
        fps=plan.fps,
        bones=_bones(character, moves, clips),
        shape_names=np.array(names, dtype=str),
        shape_values=np.stack(values, 1) if values else np.zeros((plan.frames, 0)),
        eye=moves.camera.eye,
        target=moves.camera.target,
        lens=moves.camera.lens,
        root=ground.root * leg,
        feet=np.stack([ground.feet[LEFT].place, ground.feet[RIGHT].place], axis=1) * leg,
    )
