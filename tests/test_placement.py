import numpy as np
import pytest

from characteranimator.config import PerformanceSettings
from characteranimator.figure.placement import placement_for

WIDTH, HEIGHT = 1920, 1080


def framed(**settings):
    """A solid white picture, put into the frame."""
    placement = placement_for(PerformanceSettings(**settings), WIDTH, HEIGHT)
    width, height = placement.picture_size
    frame = placement.place(b"\xff" * (width * height * 4))
    return np.frombuffer(frame, np.uint8).reshape(HEIGHT, WIDTH, 4)


def placed(**settings):
    """The frame's transparency."""
    return framed(**settings)[..., 3]


@pytest.mark.parametrize(
    ("corner", "row", "column"),
    [("top left", 0, 0), ("top right", 0, -1), ("bottom left", -1, 0), ("bottom right", -1, -1)],
)
def test_the_box_touches_its_own_corner_and_no_other(corner, row, column):
    alpha = placed(corner=corner)
    corners = {(r, c): alpha[r, c] for r in (0, -1) for c in (0, -1)}
    assert corners.pop((row, column)) == 255
    assert not any(corners.values())


def test_the_box_has_the_height_that_was_asked_for():
    rows = np.flatnonzero(placed(corner="bottom right", corner_size=0.3).any(axis=1))
    assert (rows[0], rows[-1]) == (HEIGHT - 324, HEIGHT - 1)


def test_a_cut_body_fades_out_only_where_it_would_hang_in_the_air():
    hanging = placed(corner="top left", body="torso")[:, 0]
    assert 0 < hanging[431] < 30 < 250 < hanging[300]
    assert set(placed(corner="top left", body="full")[:432, 0]) == {255}
    assert set(placed(corner="bottom left", body="torso")[-432:, 0]) == {255}


@pytest.mark.parametrize(("name", "colour"), [("green", (0, 255, 0)), ("blue", (0, 0, 255))])
def test_on_a_plain_background_the_rest_of_the_frame_has_its_colour(name, colour):
    frame = framed(corner="top left", body="torso", background=name)
    assert (frame[..., 3] == 255).all()
    assert (frame[-1] == (*colour, 255)).all() and (frame[0, -1] == (*colour, 255)).all()
    assert (frame[300, 0] == 255).all()
    unlit = colour.index(0)  # white fades into the colour, so this part goes from 255 to 0
    assert 0 < frame[400, 0, unlit] < 255 and frame[431, 0, unlit] < 30


def test_without_a_corner_the_picture_fills_the_frame():
    assert placed().all()
    assert (framed(background="green") == 255).all()
