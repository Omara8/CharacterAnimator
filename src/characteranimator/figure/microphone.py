"""A microphone on a stand beside the character, with an arm that brings it to the mouth."""

from dataclasses import dataclass

import moderngl
import numpy as np

from characteranimator.figure.character import Character
from characteranimator.figure.gpu_things import Belongings, column_major, shader
from characteranimator.figure.maths import UP, frame
from characteranimator.figure.performance_file import FrameState
from characteranimator.figure.proportions import MODEL_HEIGHT

AROUND = 24  # points around a tube
RINGS = 12  # of a ball, from pole to pole
Paint = tuple[float, float, float, float]  # colour in linear light, and how much it shines
METAL: Paint = (0.035, 0.037, 0.042, 0.45)
FOAM: Paint = (0.012, 0.012, 0.013, 0.02)
TUBE, JOINT, BODY, HEAD, FOOT = 0.011, 0.019, 0.021, 0.030, 0.13  # radii, metres
FOOT_THICK = 0.02
MOUTH_BELOW_EYES = 0.07
TIP = np.array([0.05, -0.095, 0.13])  # from the mouth, on a head of the usual size
HEAD_WAY = np.array([0.045, -0.032, 0.058])  # from the tip to the other end of the foam
BODY_WAY = np.array([0.045, -0.032, 0.058])  # and on to the joint with the arm
ELBOW = np.array([0.42, -0.10, 0.38])  # from the eyes, on a body of the usual height
POST_TOP = np.array([0.72, -0.34, 0.18])


@dataclass(frozen=True)
class Stand:
    """Where its parts meet, in metres. The character stands at the origin and faces +z."""

    tip: np.ndarray
    head_end: np.ndarray
    mount: np.ndarray
    elbow: np.ndarray
    post_top: np.ndarray
    foot: np.ndarray
    scale: float


def stand_for(character: Character, side: int) -> Stand:
    """`side` is 1 for the character's own left and -1 for its right."""
    size = character.proportions
    eyes = character.skeleton.at("Head") + size.eyes
    eyes = np.array([0.0, eyes[1], eyes[2]])
    tall, head = size.landmarks[-1] / MODEL_HEIGHT, size.head
    out = np.array([side, 1.0, 1.0])
    tip = eyes + (TIP - [0, MOUTH_BELOW_EYES, 0]) * out * head
    head_end = tip + HEAD_WAY * out * tall
    post_top = eyes + POST_TOP * out * tall
    return Stand(
        tip=tip,
        head_end=head_end,
        mount=head_end + BODY_WAY * out * tall,
        elbow=eyes + ELBOW * out * tall,
        post_top=post_top,
        foot=post_top * [1, 0, 1],
        scale=tall,
    )


def mesh_of(stand: Stand) -> tuple[np.ndarray, np.ndarray]:
    """One row per point: position, normal and paint. Then three point numbers per triangle."""
    scale = stand.scale
    foot_top = stand.foot + UP * FOOT_THICK * scale
    pieces = [
        _tube(stand.tip, stand.head_end, HEAD * scale, FOAM),
        _ball(stand.tip, HEAD * scale, FOAM),
        _ball(stand.head_end, HEAD * scale, FOAM),
        _tube(stand.head_end, stand.mount, BODY * scale, METAL),
        _ball(stand.mount, BODY * scale, METAL),
        _tube(stand.mount, stand.elbow, TUBE * scale, METAL),
        _ball(stand.elbow, JOINT * scale, METAL),
        _tube(stand.elbow, stand.post_top, TUBE * scale, METAL),
        _ball(stand.post_top, JOINT * scale, METAL),
        _tube(foot_top, stand.post_top, TUBE * scale, METAL),
        _tube(stand.foot, foot_top, FOOT * scale, METAL),
        _disc(foot_top, FOOT * scale, METAL),
    ]
    firsts = np.cumsum([0, *(len(points) for points, _ in pieces[:-1])])
    points = np.vstack([points for points, _ in pieces])
    triangles = np.vstack(
        [corners + first for (_, corners), first in zip(pieces, firsts, strict=True)]
    )
    return points.astype("f4"), triangles.astype("u4")


def _painted(positions: np.ndarray, normals: np.ndarray, paint: Paint) -> np.ndarray:
    return np.hstack([positions, normals, np.tile(paint, (len(positions), 1))])


def _circle(points: int) -> np.ndarray:
    """Directions around the x axis; the first one comes again at the end."""
    angles = np.linspace(0, 2 * np.pi, points + 1)
    return np.stack([np.zeros_like(angles), np.cos(angles), np.sin(angles)], axis=1)


def _between_rings(rings: int) -> np.ndarray:
    """Triangles that join each ring of points to the next one."""
    ring, place = (n.ravel() for n in np.mgrid[: rings - 1, :AROUND])
    here = ring * (AROUND + 1) + place
    above = here + AROUND + 1
    return np.vstack(
        [np.stack([here, here + 1, above], 1), np.stack([above, here + 1, above + 1], 1)]
    )


def _tube(start: np.ndarray, end: np.ndarray, radius: float, paint: Paint):
    along = end - start
    aside = np.eye(3)[np.argmin(np.abs(along))]
    normals = _circle(AROUND) @ frame(along, aside).T
    positions = np.vstack([start + normals * radius, end + normals * radius])
    return _painted(positions, np.vstack([normals, normals]), paint), _between_rings(2)


def _ball(middle: np.ndarray, radius: float, paint: Paint):
    lean = np.linspace(0, np.pi, RINGS + 1)[:, None, None]
    normals = (np.cos(lean) * [1.0, 0.0, 0.0] + np.sin(lean) * _circle(AROUND)).reshape(-1, 3)
    return _painted(middle + normals * radius, normals, paint), _between_rings(RINGS + 1)


def _disc(middle: np.ndarray, radius: float, paint: Paint):
    """Lies flat and faces up."""
    rim = _circle(AROUND)[:, [1, 0, 2]] * radius
    positions = middle + np.vstack([rim, np.zeros(3)])
    first = np.arange(AROUND)
    corners = np.stack([first, first + 1, np.full(AROUND, len(rim))], axis=1)
    return _painted(positions, np.tile(UP, (len(positions), 1)), paint), corners


class Microphone:
    """Draws into the framebuffer in use, which has the character and its depth in it."""

    def __init__(self, gpu: moderngl.Context, character: Character, side: int):
        self._gpu, self._own = gpu, Belongings()
        keep = self._own.keep
        self._program = keep(gpu.program(shader("microphone.vert"), shader("microphone.frag")))
        points, triangles = mesh_of(stand_for(character, side))
        content = (keep(gpu.buffer(points)), "3f 3f 4f", "position", "normal", "paint")
        numbers = keep(gpu.buffer(triangles))
        self._mesh = keep(gpu.vertex_array(self._program, [content], numbers))

    def draw(self, state: FrameState, view: np.ndarray) -> None:
        """Both sides of each triangle are drawn, so `view` may be upside down."""
        self._gpu.enable_only(moderngl.DEPTH_TEST)
        self._program["view_projection"].write(column_major(view))
        self._program["eye"].value = tuple(map(float, state.eye))
        self._mesh.render()

    def release(self) -> None:
        self._own.release()
