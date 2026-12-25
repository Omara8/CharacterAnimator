"""The picture of a tag: a face for a mood, a figure for a move. Each can also be played."""

from typing import Protocol

import numpy as np
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter

from characteranimator.config import CameraPlace, ViewSettings
from characteranimator.figure.maths import smooth_step
from characteranimator.performance.directions import CAMERA, CLOSE, SCREEN, WIDE
from characteranimator.performance.mood_bearing import BEARINGS, UPRIGHT
from characteranimator.performance.mood_faces import MOOD_FACES
from characteranimator.performance.moods import TAG_MOODS
from characteranimator.performance.moves import move_named
from characteranimator.performance.tags import DIRECTIONS_GROUP, OWN_GROUP, Tag
from characteranimator.window.face_drawing import draw_face, draw_open_face
from characteranimator.window.figure import body, bust, fill
from characteranimator.window.figure_drawing import FigureDrawing
from characteranimator.window.icons import Drawing, picture
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded
from characteranimator.window.move_acting import MoveActing
from characteranimator.window.view_pictures import PLAN_HEIGHT, PLAN_WIDTH, PlanDrawing

OWN_MOVE_SIGN = 48  # pixels
FACE_WAITS_S, FACE_CHANGES_S, FACE_STAYS_S = 0.3, 0.45, 1.4


class TagPicture(Protocol):
    seconds: float  # how long it takes to play

    def draw_still(self, painter: QPainter, area: QRectF, ground: str) -> None:
        """The one moment that tells what the tag does. `ground` is the colour behind it."""

    def draw_moment(self, painter: QPainter, area: QRectF, ground: str, seconds: float) -> None:
        """How it looks this long after it began."""


class MoodPicture:
    """Plays from a plain face to the mood and back."""

    seconds = FACE_WAITS_S + 2 * FACE_CHANGES_S + FACE_STAYS_S

    def __init__(self, tag: str):
        mood = TAG_MOODS[tag]
        self._face = MOOD_FACES[mood]
        self._tilt = float(np.degrees(BEARINGS.get(mood, UPRIGHT).head_tilt))

    def draw_still(self, painter: QPainter, area: QRectF, _ground: str) -> None:
        draw_face(painter, area, self._face, tilt=self._tilt)

    def draw_moment(self, painter: QPainter, area: QRectF, _ground: str, seconds: float) -> None:
        since = seconds - FACE_WAITS_S
        left = since - FACE_CHANGES_S - FACE_STAYS_S
        part = float(smooth_step(since / FACE_CHANGES_S) - smooth_step(left / FACE_CHANGES_S))
        draw_face(painter, area, self._face, part, self._tilt * part)


class NoMoodPicture:
    """For the tag that lets the face follow the words. It has nothing to play."""

    seconds = 1.0

    def draw_still(self, painter: QPainter, area: QRectF, _ground: str) -> None:
        draw_open_face(painter, area)

    def draw_moment(self, painter: QPainter, area: QRectF, _ground: str, _seconds: float) -> None:
        draw_open_face(painter, area)


class MovePicture:
    """Plays the move once, from hanging arms to hanging arms."""

    def __init__(self, tag: str):
        move = move_named(tag)
        if move is None:
            raise ValueError(f"there is no move called {tag}")
        self._acting = MoveActing(move)
        self.seconds = self._acting.seconds

    def draw_still(self, painter: QPainter, area: QRectF, ground: str) -> None:
        acting, drawing = self._acting, FigureDrawing(painter, area, ground)
        drawing.draw(acting.still, acting.came_from)
        for side in acting.wagging:
            drawing.mark_wagging(acting.still.arms[side])
        if acting.shakes_head:
            drawing.mark_shaking(acting.still)

    def draw_moment(self, painter: QPainter, area: QRectF, ground: str, seconds: float) -> None:
        FigureDrawing(painter, area, ground).draw(self._acting.moment(seconds))


class OwnMovePicture:
    """For an animation in the character's own file, which only the character itself can show."""

    seconds = 1.0

    def draw_still(self, painter: QPainter, area: QRectF, _ground: str) -> None:
        sign = picture(Drawing.PLAY, scheme.PRIMARY, OWN_MOVE_SIGN)
        room = QRectF(0, 0, OWN_MOVE_SIGN, OWN_MOVE_SIGN)
        room.moveCenter(area.center())
        painter.drawPixmap(room.topLeft(), sign)

    def draw_moment(self, painter: QPainter, area: QRectF, ground: str, _seconds: float) -> None:
        self.draw_still(painter, area, ground)


class DirectionPicture:
    """The person as the camera shows it after the tag. It has nothing to play."""

    seconds = 1.0

    def __init__(self, tag: str):
        self._draw = {
            CAMERA: _draw_facing,
            SCREEN: _draw_aside,
            CLOSE: _draw_near,
            WIDE: _draw_whole,
        }[tag]

    def draw_still(self, painter: QPainter, area: QRectF, _ground: str) -> None:
        painter.save()
        painter.setClipRect(area)
        self._draw(painter, area)
        painter.restore()

    def draw_moment(self, painter: QPainter, area: QRectF, ground: str, _seconds: float) -> None:
        self.draw_still(painter, area, ground)


def _draw_facing(painter: QPainter, area: QRectF) -> None:
    fill(painter, bust(_part(area, 0.5, 0.2, 1.0)), scheme.PRIMARY)
    _draw_eyes(painter, area, 0.5)


def _draw_aside(painter: QPainter, area: QRectF) -> None:
    fill(painter, bust(_part(area, 0.36, 0.2, 1.0)), scheme.PRIMARY)
    _draw_eyes(painter, area, 0.41)
    screen = QRectF(0, 0, 0.07 * area.height(), 0.5 * area.height())
    screen.moveCenter(QPointF(area.left() + 0.86 * area.width(), area.center().y()))
    fill(painter, rounded(screen, 3), scheme.SECONDARY)


def _draw_near(painter: QPainter, area: QRectF) -> None:
    fill(painter, bust(_part(area, 0.5, 0.08, 1.7)), scheme.PRIMARY)


def _draw_whole(painter: QPainter, area: QRectF) -> None:
    fill(painter, body(_part(area, 0.5, 0.12, 0.94)), scheme.PRIMARY)


def _draw_eyes(painter: QPainter, area: QRectF, place: float) -> None:
    size = 0.05 * area.height()
    for side in (-1, 1):
        middle = area.left() + place * area.width() + side * 0.07 * area.height()
        eye = QRectF(middle - size / 2, area.top() + 0.34 * area.height(), size, size)
        fill(painter, rounded(eye, size / 2), scheme.ON_PRIMARY)


def _part(area: QRectF, place: float, top: float, bottom: float) -> QRectF:
    """Room for a person around `place`; all numbers are shares of the picture."""
    height = area.height()
    middle = area.left() + place * area.width()
    return QRectF(middle - height / 2, area.top() + top * height, height, (bottom - top) * height)


class PlacePicture:
    """Where the camera of a tag stands, seen from above. It has nothing to play."""

    seconds = 1.0

    def __init__(self, place: CameraPlace):
        self._plan = PlanDrawing(ViewSettings().seen_from(place))

    def draw_still(self, painter: QPainter, area: QRectF, _ground: str) -> None:
        size = min(area.width() / PLAN_WIDTH, area.height() / PLAN_HEIGHT)
        painter.save()
        painter.translate(area.center())
        painter.scale(size, size)
        painter.translate(-PLAN_WIDTH / 2, -PLAN_HEIGHT / 2)
        self._plan.paint(painter)
        painter.restore()

    def draw_moment(self, painter: QPainter, area: QRectF, ground: str, _seconds: float) -> None:
        self.draw_still(painter, area, ground)


def picture_of(tag: Tag) -> TagPicture:
    if tag.place:
        return PlacePicture(tag.place)
    if tag.group == DIRECTIONS_GROUP:
        return DirectionPicture(tag.name)
    if tag.group == OWN_GROUP:
        return OwnMovePicture()
    if tag.kind == "move":
        return MovePicture(tag.name)
    return MoodPicture(tag.name) if tag.name in TAG_MOODS else NoMoodPicture()
