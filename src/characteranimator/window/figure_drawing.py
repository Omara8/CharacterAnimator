"""Paints a posed figure, seen from a little to one side so that a hand held forward shows."""

from collections.abc import Sequence

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF

from characteranimator.figure.maths import euler
from characteranimator.window.figure_pose import ArmPose, FigurePose
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import mix

VIEW = euler(0.10, 0, 0) @ euler(0, -0.27, 0)
EYE_DISTANCE = 2.8  # metres: near things look a little larger
WIDE, HIGH = 1.44, 1.09  # metres that fit into a picture
TOP = 0.54  # what is at the upper edge, above the shoulders
ASIDE = 0.03  # to the right, because hands held forward are seen on the left
BODY, SLEEVE, SKIN = scheme.INVERSE_PRIMARY, scheme.PRIMARY, scheme.ON_PRIMARY_CONTAINER
BODY_THICK, NECK_THICK = 0.055, 0.042  # half the thickness, in metres
SHOULDER_THICK, ELBOW_THICK, WRIST_THICK = 0.048, 0.040, 0.030
PALM_THICK, FINGER_THICK = 0.024, 0.0125
SKULL_WIDE, SKULL_HIGH = 0.094, 0.116
EYE_SIZE = 0.0135
GAP = 0.012  # the dark edge that keeps one part apart from what is behind it
BEHIND_THE_BACK = -0.08
GHOST = 0.35  # how visible the place is that a hand comes from
SWING_NEAR, SWING_FAR = 22, 44  # degrees beside a swinging hand where its marks are
NOD_SPAN = 24
MARK_THICK = 0.014


class FigureDrawing:
    """One picture of figures: metres become pixels inside `area`."""

    def __init__(self, painter: QPainter, area: QRectF, ground: str):
        self._painter = painter
        self._ground = QColor(ground)
        self._scale = min(area.width() / WIDE, area.height() / HIGH)
        self._origin = area.topLeft() + QPointF(
            area.width() / 2 + ASIDE * self._scale, TOP * self._scale
        )

    def draw(self, figure: FigurePose, came_from: Sequence[ArmPose] = ()) -> None:
        """`came_from` are arms where they were before: they show the way a hand went."""
        arms = sorted(figure.arms.values(), key=lambda arm: _depth(arm.wrist))
        painted = [*((arm, GHOST) for arm in came_from), *((arm, 1.0) for arm in arms)]
        for layer, then in enumerate((self._trunk, self._head, None)):
            for arm, strength in painted:
                if _layer(arm, figure) == layer:
                    self._arm(arm, strength)
            if then:
                then(figure)
            if layer == 0:
                self._shoulders_of_hidden_arms(arms, figure)

    def mark_wagging(self, arm: ArmPose) -> None:
        """A curved line on either side of a hand that swings to and fro."""
        wrist = self._point(arm.wrist)
        tips = [self._point(finger[-1]) - wrist for finger in arm.fingers]
        way = max(tips, key=_length)
        heading = np.degrees(np.arctan2(-way.y(), way.x()))
        for side in (-1, 1):
            ends = heading + side * SWING_NEAR, heading + side * SWING_FAR
            self._mark(wrist, _length(way), *ends)

    def mark_shaking(self, figure: FigurePose) -> None:
        """The same beside a head that is shaken."""
        for heading in (0, 180):
            reach = SKULL_HIGH * 1.15 * self._scale
            self._mark(self._point(figure.skull), reach, heading - NOD_SPAN, heading + NOD_SPAN)

    def _mark(self, centre: QPointF, reach: float, start: float, end: float) -> None:
        line = QPainterPath()
        around = QRectF(centre.x() - reach, centre.y() - reach, 2 * reach, 2 * reach)
        line.arcMoveTo(around, start)
        line.arcTo(around, start, end - start)
        self._painter.strokePath(
            line, _round_pen(QColor(scheme.SECONDARY), self._scale * MARK_THICK)
        )

    def _point(self, place: np.ndarray) -> QPointF:
        x, y, z = VIEW @ place
        near = EYE_DISTANCE / (EYE_DISTANCE - z) * self._scale
        return self._origin + QPointF(x * near, -y * near)

    def _thick(self, place: np.ndarray, metres: float) -> float:
        return metres * self._scale * EYE_DISTANCE / (EYE_DISTANCE - (VIEW @ place)[2])

    def _fill(self, shape: QPainterPath, colour: str, strength: float = 1) -> None:
        self._painter.strokePath(shape, QPen(self._ground, 2 * GAP * self._scale))
        self._painter.fillPath(shape, mix(self._ground, QColor(colour), strength))

    def _trunk(self, figure: FigurePose) -> None:
        shoulders = [figure.arms[side].shoulder for side in sorted(figure.arms)]
        corners = QPolygonF([self._point(p) for p in (*shoulders, *figure.waist)])
        block = QPainterPath()
        block.addPolygon(corners)
        block.closeSubpath()
        pen = _round_pen(QColor(BODY), 2 * BODY_THICK * self._scale)
        self._painter.strokePath(block, pen)
        self._painter.fillPath(block, QColor(BODY))
        neck = self._limb(figure.neck, NECK_THICK * 1.25, figure.skull, NECK_THICK)
        self._painter.fillPath(neck, QColor(SKIN))

    def _head(self, figure: FigurePose) -> None:
        up = self._point(figure.skull + figure.head[:, 1] * 0.1) - self._point(figure.skull)
        skull = QPainterPath()
        skull.addEllipse(QPointF(), SKULL_WIDE * self._scale, SKULL_HIGH * self._scale)
        painter = self._painter
        painter.save()
        painter.translate(self._point(figure.skull))
        painter.rotate(np.degrees(np.arctan2(up.x(), -up.y())))
        self._fill(skull, SKIN)
        painter.restore()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(scheme.ON_PRIMARY))
        size = EYE_SIZE * self._scale
        for eye in figure.eyes:
            painter.drawEllipse(self._point(eye), size, size * 1.3)
        mouth = QPainterPath(self._point(figure.mouth[0]))
        mouth.quadTo(self._point(figure.mouth[1]), self._point(figure.mouth[2]))
        painter.strokePath(mouth, _round_pen(QColor(scheme.ON_PRIMARY), size))

    def _arm(self, arm: ArmPose, strength: float = 1) -> None:
        lower = self._limb(arm.elbow, ELBOW_THICK, arm.wrist, WRIST_THICK)
        self._fill(self._upper_arm(arm).united(lower), SLEEVE, strength)
        self._hand(arm, mix(self._ground, QColor(SKIN), strength))

    def _shoulders_of_hidden_arms(self, arms: Sequence[ArmPose], figure: FigurePose) -> None:
        """An arm held behind the back still hangs from the front of its shoulder."""
        for arm in arms:
            if _layer(arm, figure) == 0:
                self._fill(self._upper_arm(arm), SLEEVE)

    def _upper_arm(self, arm: ArmPose) -> QPainterPath:
        return self._limb(arm.shoulder, SHOULDER_THICK, arm.elbow, ELBOW_THICK)

    def _hand(self, arm: ArmPose, skin: QColor) -> None:
        first, last = arm.knuckles
        palm = self._limb(arm.wrist, PALM_THICK, first, PALM_THICK * 0.8)
        palm = palm.united(self._limb(arm.wrist, PALM_THICK, last, PALM_THICK * 0.8))
        palm = palm.united(self._limb(first, PALM_THICK * 0.8, last, PALM_THICK * 0.8))
        fingers = QPainterPath()
        for finger in arm.fingers:
            fingers.addPolygon(QPolygonF([self._point(joint) for joint in finger]))
        painter = self._painter
        thick = 2 * self._thick(arm.wrist, FINGER_THICK)
        edge = 2 * GAP * self._scale
        painter.strokePath(fingers, _round_pen(self._ground, thick + edge))
        painter.strokePath(palm, QPen(self._ground, edge))
        painter.strokePath(fingers, _round_pen(skin, thick))
        painter.fillPath(palm, skin)

    def _limb(
        self, start: np.ndarray, start_thick: float, end: np.ndarray, end_thick: float
    ) -> QPainterPath:
        """Two circles and everything between them."""
        a, b = self._point(start), self._point(end)
        ra, rb = self._thick(start, start_thick), self._thick(end, end_thick)
        shape = QPainterPath()
        shape.setFillRule(Qt.FillRule.WindingFill)
        shape.addEllipse(a, ra, ra)
        shape.addEllipse(b, rb, rb)
        length = _length(b - a)
        if length <= abs(ra - rb):
            return shape.simplified()
        way = (b - a) / length
        aside = QPointF(-way.y(), way.x())
        between = QPainterPath()
        between.addPolygon(
            QPolygonF([a + aside * ra, b + aside * rb, b - aside * rb, a - aside * ra])
        )
        between.closeSubpath()
        return shape.simplified().united(between)


def _depth(place: np.ndarray) -> float:
    """How near a place is to the one who looks."""
    return float((VIEW @ place)[2])


def _layer(arm: ArmPose, figure: FigurePose) -> int:
    """0 is behind the body, 1 behind the head, 2 in front of both."""
    if arm.wrist[2] < BEHIND_THE_BACK:
        return 0
    return 1 if _depth(arm.wrist) < _depth(figure.skull) else 2


def _round_pen(colour: QColor, width: float) -> QPen:
    return QPen(
        colour,
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


def _length(way: QPointF) -> float:
    return float(np.hypot(way.x(), way.y()))
