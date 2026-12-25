"""Loose cloth hangs from the body, keeps its length and stays out of the legs and the chest."""

import numpy as np
import pytest

from characteranimator.figure.character import load_character
from characteranimator.figure.maths import about
from characteranimator.figure.skeleton import Skeleton
from characteranimator.performance.cloth import CAPE, HAIR, SCARF, SKIRT, Cloth, kind_of
from characteranimator.performance.posed import Hanging, Posed
from people import Person, write_person

FPS = 30
# name -> (what it hangs from, where it starts from there, the step to each next bone, bones)
LOOSE = {
    "skirt a": ("LeftUpperLeg", (-0.03, 0.0, 0.14), (0.0, -0.12, 0.0), 4),
    "skirt b": ("LeftUpperLeg", (0.03, 0.0, 0.14), (0.0, -0.12, 0.0), 4),
    "scarf": ("UpperChest", (0.04, 0.05, 0.13), (0.0, -0.1, 0.0), 2),
    "cape": ("UpperChest", (0.0, 0.1, -0.15), (0.0, -0.15, -0.01), 5),
    "hair": ("Head", (0.0, 0.1, -0.1), (0.0, -0.07, -0.01), 3),
}
KINDS = {"skirt a": SKIRT, "skirt b": SKIRT, "scarf": SCARF, "cape": CAPE, "hair": HAIR}


@pytest.fixture(scope="module")
def character(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("cloth") / "p.glb", Person()))


def dressed(body: Skeleton, *pieces: str) -> Skeleton:
    names, parent, rest, chains = [*body.names], [*body.parent], [*body.rest], []
    for piece in pieces:
        holder, start, step, count = LOOSE[piece]
        chain = list(range(len(names), len(names) + count))
        names += [f"{piece} {i}" for i in range(count)]
        parent += [body.index[holder], *chain[:-1]]
        rest += [body.at(holder) + start + np.multiply(step, i) for i in range(count)]
        chains.append(chain)
    return Skeleton(
        names, parent, list(range(len(names))), np.array(rest), body.index, body.nodes, chains
    )


def swung(skeleton: Skeleton, size, frames: int = 40) -> list[Posed]:
    """The left thigh is lifted to the front, step by step, while the body moves aside."""
    cloth, hanging, poses = Cloth(skeleton, size, FPS), Hanging(skeleton), []
    loose = {bone for chain in skeleton.chains for bone in chain}
    for i in range(-1, frames):
        posed = Posed(hanging)
        share = max(i, 0) / frames
        posed.set("Hips", skeleton.at("Hips") + [0.3 * share, 0, 0], np.eye(3))
        posed.hang("LeftUpperLeg", about(np.array([-1.0, 0, 0]), share))
        for bone, name in enumerate(skeleton.names):
            if bone not in loose and name not in ("Hips", "LeftUpperLeg"):
                posed.hang_bones(np.array([bone]), np.eye(3)[None])
        if i < 0:
            cloth.settle(posed)
        else:
            cloth.step(posed)
            poses.append(posed)
    return poses


def test_every_piece_is_told_apart(character):
    skeleton = dressed(character.skeleton, *LOOSE)
    assert [kind_of(skeleton, chain) for chain in skeleton.chains] == list(KINDS.values())


def test_cloth_starts_where_it_is_fixed_and_reaches_no_further_than_its_length(character):
    skeleton = dressed(character.skeleton, *LOOSE)
    for posed in swung(skeleton, character.proportions):
        for chain in skeleton.chains:
            holder = skeleton.parent[chain[0]]
            fixed = skeleton.rest[chain[0]] - skeleton.rest[holder]
            assert np.allclose(
                posed.place[chain[0]], posed.place[holder] + posed.turn[holder] @ fixed
            )
            drawn = np.linalg.norm(np.diff(skeleton.rest[chain], axis=0), axis=1).sum()
            assert np.linalg.norm(posed.place[chain[-1]] - posed.place[chain[0]]) < drawn * 1.1


def test_a_lifted_leg_pushes_the_skirt_ahead(character):
    size = character.proportions
    skeleton = dressed(character.skeleton, "skirt a")
    posed = swung(skeleton, size)[-1]
    hip, knee = posed.spot("LeftUpperLeg"), posed.spot("LeftLowerLeg")
    for spot in posed.place[skeleton.chains[0][1:]]:
        share = np.clip((spot - hip) @ (knee - hip) / ((knee - hip) @ (knee - hip)), 0, 1)
        assert np.linalg.norm(spot - hip - share * (knee - hip)) > size.thigh


def test_pieces_of_different_lengths_do_not_disturb_each_other(character):
    """They are worked out together, the short ones made as long as the longest."""
    together = dressed(character.skeleton, *LOOSE)
    last = swung(together, character.proportions)[-1]
    for pieces in (("skirt a", "skirt b"), ("scarf",), ("cape",), ("hair",)):
        alone = dressed(character.skeleton, *pieces)
        posed = swung(alone, character.proportions)[-1]
        for bone in np.concatenate(alone.chains):
            same = together.names.index(alone.names[bone])
            assert np.allclose(posed.turn[bone], last.turn[same])
            assert np.allclose(posed.place[bone], last.place[same])


def test_a_character_without_loose_parts_needs_no_cloth(character):
    assert not character.skeleton.chains
    assert swung(character.skeleton, character.proportions, frames=2)
