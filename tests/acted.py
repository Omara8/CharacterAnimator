"""Acts out one move on a test character and measures whether a real body could do it."""

from dataclasses import dataclass
from functools import cached_property

import numpy as np

from characteranimator.figure.character import Character
from characteranimator.figure.maths import between, unit
from characteranimator.performance.body import BodySolver
from characteranimator.performance.camera import CameraPath
from characteranimator.performance.choreography import Choreographer
from characteranimator.performance.face import FaceCurves
from characteranimator.performance.footsteps import plan_ground
from characteranimator.performance.hands import FINGERS, PALM
from characteranimator.performance.moves import Move
from characteranimator.performance.plan import Plan, PlannedMove, Relax, Stance, Walk

FPS = 30
WORD_S = 1.0
HELD_S = 1.0  # how long the last pose is held before the hands go down
AFTER_S = 0.8
SIDES = {"Left": 1, "Right": -1}
SEGMENTS = (("LowerArm", "Hand"), ("Hand", "Middle3"))
SAMPLES = np.linspace(0, 1, 7)
DOWN, FORWARD = np.array([0.0, -1.0, 0.0]), np.array([0.0, 0.0, 1.0])


@dataclass(frozen=True)
class Egg:
    """The solid part of the body that follows one bone."""

    bone: int
    centre: np.ndarray
    half: np.ndarray

    def depth(self, points: np.ndarray, places: np.ndarray, turns: np.ndarray, rest: np.ndarray):
        """How far points are inside, in metres; negative is outside. One row per frame."""
        away = points - places[:, self.bone, None]
        local = np.einsum("fji,fpj->fpi", turns[:, self.bone], away) + rest[self.bone]
        share = np.linalg.norm((local - self.centre) / self.half, axis=2)
        return (1 - share) * self.half.min()


def eggs_of(character: Character, *bones: str) -> list[Egg]:
    skeleton, eggs = character.skeleton, []
    for bone in (skeleton.index[name] for name in bones):
        points = np.vstack([part.position[part.main_bone() == bone] for part in character.parts])
        low, high = points.min(0), points.max(0)
        eggs.append(Egg(bone, (low + high) / 2, (high - low) / 2))
    return eggs


@dataclass(frozen=True)
class Acted:
    """Where every bone is on every frame of a move."""

    character: Character
    places: np.ndarray
    turns: np.ndarray
    wanted: dict[int, np.ndarray]  # the hands as the choreography asks for them

    def _at(self, bone: str) -> np.ndarray:
        return self.places[:, self.character.skeleton.index[bone]]

    def _along(self, side: str) -> np.ndarray:
        """Points down the forearm and the hand."""
        return np.concatenate(
            [
                self._at(side + a)[:, None] * (1 - SAMPLES[:, None])
                + self._at(side + b)[:, None] * SAMPLES[:, None]
                for a, b in SEGMENTS
            ],
            axis=1,
        )

    def depth_in(self, eggs: list[Egg]) -> float:
        """How deep a forearm or a hand goes into the body at worst; negative stays outside."""
        rest = self.character.skeleton.rest
        arms = np.concatenate([self._along(side) for side in SIDES], axis=1)
        return max(float(egg.depth(arms, self.places, self.turns, rest).max()) for egg in eggs)

    @cached_property
    def between_arms(self) -> float:
        """The smallest distance between the two forearms and hands, bone to bone."""
        left, right = self._along("Left"), self._along("Right")
        return float(np.linalg.norm(left[:, :, None] - right[:, None], axis=3).min())

    @cached_property
    def top_speed(self) -> float:
        """Of either wrist, in metres per second."""
        wrists = np.stack([self._at(f"{side}Hand") for side in SIDES])
        return float(np.linalg.norm(np.diff(wrists, axis=1), axis=2).max()) * FPS

    def shoulder_spins(self) -> np.ndarray:
        """How far each upper arm is rolled: + brings the forearm in, - takes it out and up."""
        chest = self.turns[:, self.character.skeleton.index["UpperChest"]]
        spins = []
        for side, sign in SIDES.items():
            shoulder, elbow, wrist = (self._at(side + b) for b in ("UpperArm", "LowerArm", "Hand"))
            upper = np.einsum("fji,fj->fi", chest, elbow - shoulder)
            lower = np.einsum("fji,fj->fi", chest, wrist - elbow)
            spins.append(
                [_spin(unit(a), unit(b)) * -sign for a, b in zip(upper, lower, strict=True)]
            )
        return np.array(spins)

    def hand_ways(self, frame: int, side: str) -> tuple[np.ndarray, np.ndarray]:
        """Which way the fingers point and the palm faces."""
        skeleton = self.character.skeleton
        wrist = skeleton.at(f"{side}Hand")
        fingers = unit(skeleton.at(f"{side}Middle1") - wrist)
        across = skeleton.at(f"{side}Little1") - skeleton.at(f"{side}Index1")
        palm = unit(-SIDES[side] * np.cross(fingers, across))
        turn = self.turns[frame, skeleton.index[f"{side}Hand"]]
        return turn @ fingers, turn @ palm

    def wrist_bend(self, frame: int, side: str) -> tuple[float, float]:
        """In radians: the whole angle at the wrist, and the part towards thumb or little finger."""
        fingers, palm = self.hand_ways(frame, side)
        forearm = unit(self._at(f"{side}Hand")[frame] - self._at(f"{side}LowerArm")[frame])
        whole = float(np.arccos(np.clip(fingers @ forearm, -1, 1)))
        return whole, abs(_sideways(fingers, forearm, palm))

    def wrist_strain(self, frame: int, side: str) -> tuple[float, float]:
        """How far the hand is from the pose asked for, in radians: fingers, then palm.

        The arm stops a hand at the end of what a forearm and a wrist can do, so a pose that asks
        for more comes out as something else.
        """
        chest = self.turns[frame, self.character.skeleton.index["UpperChest"]]
        numbers, outward = self.wanted[SIDES[side]][frame], [SIDES[side], 1, 1]
        fingers, palm = (unit(chest @ (numbers[part] * outward)) for part in (FINGERS, PALM))
        palm = unit(palm - fingers * (palm @ fingers))
        return tuple(
            float(np.arccos(np.clip(wanted @ real, -1, 1)))
            for wanted, real in zip((fingers, palm), self.hand_ways(frame, side), strict=True)
        )


def _sideways(hand: np.ndarray, forearm: np.ndarray, palm: np.ndarray) -> float:
    return float(np.arcsin(np.clip(forearm @ unit(np.cross(hand, palm)), -1, 1)))


def _spin(upper: np.ndarray, lower: np.ndarray) -> float:
    ahead = between(DOWN, upper) @ FORWARD
    bent = unit(lower - upper * (lower @ upper))
    return float(np.arctan2(np.cross(ahead, bent) @ upper, ahead @ bent))


def last_key_s(move: Move) -> float:
    return max(key.at for key in move.hands)


def act_out(character: Character, move: Move, *, size: float = 1.0, mirrored: bool = False):
    """From hands hanging down, through the move, to hands hanging down again."""
    ends = WORD_S + last_key_s(move) + HELD_S
    plan = Plan(
        fps=FPS,
        duration=ends + AFTER_S,
        lead_s=0,
        seed=1,
        moves=[PlannedMove(move.name, WORD_S, None, size, mirrored, "", "")],
        relaxes=[Relax(0.0, "rest", "rest"), Relax(ends, "rest", "rest")],
        stances=[Stance(0.0, 0, 0, 0, 0, 0, 0)],
    )
    frames = plan.frames
    ahead = np.tile([0.0, 1.5, 4.0], (frames, 1))
    choreography = Choreographer(
        plan,
        plan_ground([Walk(0.0, 0.0, 0.0)], frames, FPS),
        CameraPath(ahead, ahead * [1, 1, 0], np.full(frames, 30.0)),
        FaceCurves({}, np.zeros((frames, 2)), np.zeros(frames)),
        looked_at=ahead,
    ).compose(np.zeros(frames), has_mouth_shapes=True)
    solver = BodySolver(character.skeleton, character.proportions, choreography)
    places, turns = [], []
    for i in range(frames):
        posed = solver.pose(i)
        posed.follow_the_rest()
        places.append(posed.place)
        turns.append(posed.turn)
    return Acted(character, np.array(places), np.array(turns), choreography.hands)
