"""A whole puppet in every pose it has, drawn the way it is in a video."""

import numpy as np
import pytest

from characteranimator.config import OutputSettings
from characteranimator.puppet.curves import rest_curves
from characteranimator.puppet.renderer import PuppetRenderer
from characteranimator.puppet.rig import load_rig
from synthetic import make_synthetic_puppet

SETTINGS = OutputSettings(width=400, height=300)


@pytest.fixture
def folder(tmp_path):
    return make_synthetic_puppet(tmp_path / "puppet")


@pytest.fixture
def puppet(gpu, folder):
    rig = load_rig(folder)
    renderer = PuppetRenderer(gpu, folder, rig, SETTINGS)
    yield rig, renderer
    renderer.release()


def alpha(renderer, rig, pose, mouth, only_nodes=None):
    state = rest_curves(rig, pose, 60, 1, np.array([mouth])).state(0)
    data = renderer.render(state, only_nodes)
    return np.frombuffer(data, dtype=np.uint8).reshape(SETTINGS.height, SETTINGS.width, 4)[:, :, 3]


def test_every_image_the_rig_names_exists(folder):
    assert all((folder / sprite.image).is_file() for sprite in load_rig(folder).sprites.values())


def test_body_height_is_the_same_in_every_pose_and_mouth_state(puppet):
    rig, renderer = puppet
    torso = {rig.roles["torso"]}
    heights = []
    for pose in rig.poses:
        for mouth in (0.0, 0.5, 1.0):
            rows = np.nonzero(alpha(renderer, rig, pose, mouth, torso).any(axis=1))[0]
            heights.append(rows.max() - rows.min() + 1)
    assert max(heights) - min(heights) <= 0.02 * max(heights)


def test_the_rest_figure_is_ninety_percent_of_the_frame_high(puppet):
    rig, renderer = puppet
    rows = np.nonzero(alpha(renderer, rig, "base", 0.0).any(axis=1))[0]
    assert rows.max() - rows.min() + 1 == pytest.approx(0.9 * SETTINGS.height, abs=2)


def test_no_pose_reaches_the_edge_of_the_frame(puppet):
    rig, renderer = puppet
    for pose in rig.poses:
        mask = alpha(renderer, rig, pose, 1.0)
        assert mask[0].max() == mask[-1].max() == mask[:, 0].max() == mask[:, -1].max() == 0, pose
