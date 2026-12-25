"""A character drawn straight into a target, and the parts that work on the graphics card."""

import io
from dataclasses import replace

import moderngl
import numpy as np
import pytest
from PIL import Image

from characteranimator.figure.backdrop import Backdrop
from characteranimator.figure.character import load_character
from characteranimator.figure.face_points import FacePoints
from characteranimator.figure.meshes import Finish, Paint, Part, Shape
from characteranimator.figure.microphone import mesh_of, stand_for
from characteranimator.figure.packed_parts import PackedParts
from characteranimator.figure.performance_file import FrameState
from characteranimator.figure.renderer import FigureRenderer
from characteranimator.figure.view import FigureView
from people import CAST, write_person

WIDTH, HEIGHT = 320, 240
CLEAR, GREEN = (0.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 1.0)
MADE = ("buffer", "texture", "depth_texture", "renderbuffer", "depth_renderbuffer")
MADE_FROM_THOSE = ("framebuffer", "program", "vertex_array")


@pytest.fixture(scope="module")
def character(tmp_path_factory):
    return load_character(write_person(tmp_path_factory.mktemp("view") / "a.glb", CAST["grown-up"]))


@pytest.fixture
def view(gpu, character):
    made = FigureView(gpu, character, WIDTH, HEIGHT)
    yield made
    made.release()


def close_up(character, **shapes) -> FrameState:
    return FrameState(
        bones=np.tile(np.eye(3, 4), (len(character.skeleton), 1, 1)),
        shapes=shapes,
        eye=np.array([0.2, 1.6, 1.4]),
        target=np.array([0.0, 1.5, 0.0]),
        lens=30.0,
        root=np.zeros(3),
        feet=np.zeros((2, 3)),
    )


def picture(gpu, view, state, ground, microphone=0) -> np.ndarray:
    """Top row first."""
    target = gpu.simple_framebuffer((WIDTH, HEIGHT), 4)
    view.draw(state, target, ground, microphone)
    return _rows(target.read(components=4))[::-1]


def _rows(data: bytes) -> np.ndarray:
    return np.frombuffer(data, "u1").reshape(HEIGHT, WIDTH, 4).astype(int)


@pytest.mark.parametrize("microphone", [0, 1])
def test_the_window_shows_the_same_picture_as_the_video(gpu, view, character, microphone):
    state = close_up(character, jawOpen=0.8)
    renderer = FigureRenderer(
        gpu, character, WIDTH, HEIGHT, backdrop=Backdrop.GREEN, microphone=microphone
    )
    filmed = _rows(renderer.render(state))
    renderer.release()
    shown = picture(gpu, view, state, GREEN, microphone)
    assert not np.array_equal(shown, shown[::-1])  # so upside down would be noticed
    assert np.abs(shown - filmed).mean() < 0.5  # only edges may differ, by a sample


def test_see_through_edges_are_already_mixed(gpu, view, character):
    state = close_up(character)
    clear, green = (picture(gpu, view, state, ground) for ground in (CLEAR, GREEN))
    alpha = clear[..., 3:]
    assert (alpha == 0).any() and (alpha == 255).any() and ((alpha > 0) & (alpha < 255)).any()
    assert (clear[..., :3] <= alpha).all()
    laid_over_green = clear + (255 - alpha) * np.array(GREEN)
    assert np.abs(laid_over_green - green).max() <= 1


def test_settings_left_behind_by_others_do_not_matter(gpu, view, character):
    state = close_up(character, eyeBlinkLeft=1.0)
    expected = picture(gpu, view, state, CLEAR)
    gpu.enable_only(moderngl.BLEND | moderngl.CULL_FACE | moderngl.PROGRAM_POINT_SIZE)
    gpu.blend_func = moderngl.ZERO, moderngl.ONE
    gpu.front_face = "cw"
    assert np.array_equal(picture(gpu, view, state, CLEAR), expected)


def test_the_microphone_comes_from_the_side_that_was_asked_for(gpu, view, character):
    state = replace(close_up(character), eye=np.array([0.0, 1.5, 3.0]))
    without, left, right = (picture(gpu, view, state, CLEAR, side) for side in (0, 1, -1))
    middle = WIDTH // 2
    # The character's own left is at the right of a picture from the front.
    for shown, near, far in ((left, right_half, left_half), (right, left_half, right_half)):
        changed = np.abs(shown - without).sum(axis=(0, 2))
        assert near(changed, middle).sum() > 5 * far(changed, middle).sum()


def left_half(columns, middle):
    return columns[:middle]


def right_half(columns, middle):
    return columns[middle:]


@pytest.mark.parametrize("side", [1, -1])
def test_the_microphone_is_below_the_eyes_and_ahead_of_the_face(character, side):
    stand = stand_for(character, side)
    eyes = character.skeleton.at("Head") + character.proportions.eyes
    assert stand.tip[1] < eyes[1] - 0.05 and stand.tip[2] > eyes[2] + 0.05
    assert stand.post_top[0] * side > 0.4
    points, triangles = mesh_of(stand)
    assert triangles.max() == len(points) - 1
    assert points[:, 1].min() == pytest.approx(0, abs=1e-6)
    assert np.linalg.norm(points[:, 3:6], axis=1) == pytest.approx(1, abs=1e-5)


def test_only_shapes_in_use_change_the_face(gpu, view, character):
    rest, unused, talking = (
        picture(gpu, view, close_up(character, **shapes), CLEAR)
        for shapes in ({}, {"jawOpen": 0.0, "not in this model": 1.0}, {"jawOpen": 1.0})
    )
    assert np.array_equal(rest, unused)
    assert not np.array_equal(rest, talking)


def test_releasing_gives_everything_back(gpu, character, monkeypatch):
    made = []

    def noting(make):
        def noted(*args, **kwargs):
            made.append(make(*args, **kwargs))
            return made[-1]

        return noted

    for name in (*MADE, *MADE_FROM_THOSE):
        monkeypatch.setattr(moderngl.Context, name, noting(getattr(moderngl.Context, name)))
    view = FigureView(gpu, character, WIDTH, HEIGHT)
    monkeypatch.undo()
    picture(gpu, view, close_up(character, jawOpen=1.0), CLEAR, microphone=1)
    view.release()
    assert len(made) > len(MADE)
    assert all(isinstance(thing.mglo, moderngl.InvalidObject) for thing in made)


def _part(points: int, shapes: dict[str, Shape], paint: Paint) -> Part:
    rng = np.random.default_rng(points)
    return Part(
        name="",
        position=rng.normal(size=(points, 3)).astype("f4"),
        normal=rng.normal(size=(points, 3)).astype("f4"),
        uv=np.zeros((points, 2), "f4"),
        joint=np.zeros((points, 4), int),
        weight=np.zeros((points, 4), "f4"),
        triangles=np.arange(points, dtype="u4"),
        finish=Finish(),
        paint=paint,
        shapes=shapes,
    )


def test_hundreds_of_shapes_add_up_on_the_right_points(gpu):
    rng = np.random.default_rng(1)

    def shape(points: int, turns: bool) -> Shape:
        rows = np.flatnonzero(rng.random(points) < 0.3)
        move, turn = rng.normal(size=(2, len(rows), 3)).astype("f4")
        return Shape(rows, move, turn if turns else None)

    sizes = 1500, 900  # more than one line of the pictures
    parts = [
        _part(size, {f"shape {i}": shape(size, i % 2 == 0) for i in range(300)}, Paint())
        for size in sizes
    ]
    amounts = {f"shape {i}": i / 300 for i in range(0, 300, 5)}
    position = np.vstack([part.position for part in parts])
    normal = np.vstack([part.normal for part in parts])
    for part, start in zip(parts, (0, sizes[0]), strict=True):
        for name, amount in amounts.items():
            its = part.shapes[name]
            position[its.rows + start] += its.move * amount
            if its.turn is not None:
                normal[its.rows + start] += its.turn * amount

    face = FacePoints(gpu, parts)
    face.update({"shape 1": 1.0})  # must be gone in the next picture
    face.update(amounts)
    drawn = [np.frombuffer(p.read(), "f4").reshape(-1, 4)[: sum(sizes), :3] for p in face._pictures]
    face.release()
    assert np.allclose(drawn[0], position, atol=1e-5)
    assert np.allclose(drawn[1], normal, atol=1e-5)


def test_packed_parts_still_hold_their_own_points():
    outline, cut_out = Paint(unlit=True), Paint(cutout=True, base_texture=0)
    no_move = Shape(np.arange(1), np.zeros((1, 3), "f4"), None)
    parts = [
        _part(3, {}, outline),
        _part(6, {}, cut_out),
        _part(9, {"smile": no_move}, Paint()),
        _part(12, {}, Paint()),
    ]
    packed = PackedParts(parts)
    for part, its in zip(parts, packed.parts, strict=True):
        corners = packed.triangles[its.first : its.first + its.corners]
        assert np.array_equal(packed.points[corners, :3], part.position)
    assert packed.shaped_points == 9
    assert packed.solid_corners == 9 + 12  # neither the outline nor what needs its picture
    assert packed.cut_out_casters == [packed.parts[1]]


def test_a_smaller_shadow_looks_nearly_the_same(gpu, character):
    pictures = []
    for size in (4096, 2048):
        view = FigureView(gpu, character, WIDTH, HEIGHT, shadow_size=size)
        pictures.append(picture(gpu, view, close_up(character), GREEN))
        view.release()
    assert np.abs(pictures[0] - pictures[1]).mean() < 0.5


def test_a_character_of_outlines_only_still_casts_a_shadow():
    packed = PackedParts([_part(3, {}, Paint(unlit=True))])
    assert packed.solid_corners == 3


def test_every_cast_member_can_be_drawn(gpu, tmp_path):
    for name, person in CAST.items():
        character = load_character(write_person(tmp_path / f"{name}.glb", person))
        view = FigureView(gpu, character, WIDTH, HEIGHT)
        state = replace(close_up(character), eye=np.array([0.0, 0.9, 4.5]))
        assert picture(gpu, view, state, CLEAR)[..., 3].any(), name
        view.release()


class OnePicture:
    """Stands in for the model file: its only picture has the same bump everywhere."""

    def __init__(self, bump: np.ndarray):
        color = tuple(np.round((bump * 0.5 + 0.5) * 255).astype(int))
        file = io.BytesIO()
        Image.new("RGB", (4, 4), color).save(file, "PNG")
        self._image = file.getvalue()

    def image_bytes(self, _texture: int) -> bytes:
        return self._image


def wall(normal, uv, paint) -> Part:
    """A flat wall in front of the camera of `close_up`."""
    position = np.array([[-1, 0.5, 0], [1, 0.5, 0], [1, 2.5, 0], [-1, 2.5, 0]], "f4")
    return Part(
        name="wall",
        position=position,
        normal=np.tile(np.array(normal, "f4"), (4, 1)),
        uv=np.array(uv, "f4"),
        joint=np.zeros((4, 4), int),
        weight=np.tile(np.eye(1, 4, dtype="f4"), (4, 1)),
        triangles=np.array([0, 1, 2, 0, 2, 3], "u4"),
        finish=Finish(),
        paint=paint,
    )


GREY = Paint(base_color=(0.2, 0.2, 0.2, 1.0))
UPRIGHT = [[0, 1], [1, 1], [1, 0], [0, 0]]  # the first row of the picture is at the top
MIRRORED = [[1, 1], [0, 1], [0, 0], [1, 0]]


@pytest.mark.parametrize("video", [False, True])
@pytest.mark.parametrize(("uv", "side"), [(UPRIGHT, 1), (MIRRORED, -1)])
def test_small_bumps_catch_the_light_like_a_surface_that_is_really_tilted(
    gpu, character, uv, side, video
):
    bump = np.array([0.35, -0.5, 0.0])
    bump[2] = np.sqrt(1 - bump @ bump)

    def drawn(normal, paint) -> np.ndarray:
        one = replace(character, glb=OnePicture(bump), parts=[wall(normal, uv, paint)])
        if video:
            made = FigureRenderer(gpu, one, WIDTH, HEIGHT, backdrop=Backdrop.GREEN)
            shown = _rows(made.render(close_up(character)))
        else:
            made = FigureView(gpu, one, WIDTH, HEIGHT)
            shown = picture(gpu, made, close_up(character), GREEN)
        made.release()
        return shown[60:180, 80:240, :3]

    flat = drawn((0, 0, 1), GREY)
    bumpy = drawn((0, 0, 1), replace(GREY, relief_texture=0))
    tilted = drawn((bump[0] * side, bump[1], bump[2]), GREY)
    assert np.abs(bumpy - tilted).max() <= 3
    assert np.abs(bumpy - flat).max() > 10


def test_bumps_without_a_place_on_the_picture_change_nothing(gpu, character):
    nowhere = np.zeros((4, 2))
    pictures = []
    for paint in (GREY, replace(GREY, relief_texture=0)):
        bump = OnePicture(np.array([0.6, 0.0, 0.8]))
        one = replace(character, glb=bump, parts=[wall((0, 0, 1), nowhere, paint)])
        made = FigureView(gpu, one, WIDTH, HEIGHT)
        pictures.append(picture(gpu, made, close_up(character), GREEN))
        made.release()
    assert np.array_equal(*pictures)
