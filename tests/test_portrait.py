import numpy as np
import pytest

from characteranimator.portrait import draw_portrait
from people import Person, write_person
from synthetic import make_synthetic_puppet

pytestmark = pytest.mark.usefixtures("gpu")


def test_a_model_portrait_shows_a_head_on_nothing(tmp_path):
    alpha = np.asarray(draw_portrait(write_person(tmp_path / "ada.glb", Person())))[..., 3]
    assert alpha[240, 240] == 255
    assert alpha[0, 0] == 0


def test_a_puppet_portrait_shows_the_whole_figure(tmp_path):
    puppet = make_synthetic_puppet(tmp_path / "puppet")
    assert 0.05 < (np.asarray(draw_portrait(puppet))[..., 3] > 0).mean() < 0.9
