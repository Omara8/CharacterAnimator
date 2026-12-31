"""The app's sign: someone behind a mask, and the voice that comes from it."""

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from characteranimator.window.material import scheme

SHARPNESS = 2  # drawn this many times larger, for screens set to more than 100 %
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SMALL = 40  # up to this many pixels fewer and thicker bars are drawn

# Everything below is in the drawing's own units: the tile is this wide and high.
TILE = 512
PERSON = QPointF(196, 196)  # the middle of the head
MASK = QPointF(186, 236)
MASK_SCALE, MASK_TILT = 1.02, -5


@dataclass(frozen=True)
class Bar:
    x: float
    height: float
    strength: float


@dataclass(frozen=True)
class Symbol:
    bars: tuple[Bar, ...]
    thickness: float
    middle: float  # the height of the middle of every bar
    zoom: float = 1  # how much larger the scene is drawn on the tile

    @property
    def area(self) -> QRectF:
        """What the mask and the bars take up."""
        left, top, bottom = 90, 118, 366
        return QRectF(left, top, self.bars[-1].x + self.thickness / 2 - left, bottom - top)


FULL = Symbol(
    (
        Bar(340, 52, 1),
        Bar(370, 112, 1),
        Bar(400, 66, 0.9),
        Bar(430, 92, 0.7),
        Bar(460, 36, 0.5),
    ),
    16,
    304,
)
SIMPLE = Symbol(
    (Bar(336, 74, 1), Bar(380, 150, 1), Bar(424, 88, 0.85)),
    26,
    304,
    1.16,
)

# The mask and its voice alone, without the person and the tile.
SIGN = Symbol((Bar(312, 96, 1), Bar(350, 208, 1), Bar(388, 128, 0.85), Bar(426, 64, 0.6)), 22, 242)


def symbol_for(size: float) -> Symbol:
    return SIMPLE if size <= SMALL else FULL


def paint_symbol(
    painter: QPainter, place: QRectF, symbol: Symbol, levels: Sequence[float], eye_open: float = 1
) -> None:
    """Fits the mask and its voice into `place`. `levels` says how loud each bar is, from 0 to 1."""
    area = symbol.area
    scale = min(place.width() / area.width(), place.height() / area.height())
    painter.save()
    painter.translate(place.center())
    painter.scale(scale, scale)
    painter.translate(-area.center())
    _paint_mask(painter, eye_open)
    _paint_voice(painter, symbol, levels)
    painter.restore()


def logo_image(size: int) -> QImage:
    """The whole picture on its tile, `size` pixels wide."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    symbol = symbol_for(size)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / TILE, size / TILE)
    _paint_tile(painter)
    # What is drawn from here on stays inside the tile without rough edges.
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    painter.save()
    painter.translate(TILE / 2, TILE / 2)
    painter.scale(symbol.zoom, symbol.zoom)
    painter.translate(-TILE / 2, -TILE / 2)
    _paint_person(painter)
    _paint_mask_shadow(painter)
    _paint_mask(painter, 1)
    _paint_voice(painter, symbol, [1] * len(symbol.bars))
    painter.restore()
    _paint_tile_edge(painter)
    painter.end()
    return image


def logo(size: int) -> QPixmap:
    """For showing in a window, sharp on any screen."""
    picture = QPixmap.fromImage(logo_image(size * SHARPNESS))
    picture.setDevicePixelRatio(SHARPNESS)
    return picture


def app_icon() -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(logo_image(size)))
    return icon


def _paint_tile(painter: QPainter) -> None:
    painter.fillPath(
        _tile(), _shaded(QRectF(0, 0, TILE, TILE), scheme.LOGO_TILE, scheme.LOGO_TILE_SHADE)
    )
    painter.save()
    painter.setClipPath(_tile())
    painter.translate(256, 40)
    painter.scale(1, 0.5)
    _paint_glow(painter, QPointF(0, 0), 270, 0.35)
    painter.restore()


def _paint_tile_edge(painter: QPainter) -> None:
    light = QLinearGradient(0, 0, 0, TILE)
    light.setColorAt(0, _clear("#ffffff", 0.45))
    light.setColorAt(1, _clear("#ffffff", 0.08))
    painter.strokePath(_tile(), QPen(light, 5))


def _tile() -> QPainterPath:
    path = QPainterPath(QPointF(256, 12))
    path.cubicTo(440, 12, 500, 72, 500, 256)
    path.cubicTo(500, 440, 440, 500, 256, 500)
    path.cubicTo(72, 500, 12, 440, 12, 256)
    path.cubicTo(12, 72, 72, 12, 256, 12)
    return path


def _paint_person(painter: QPainter) -> None:
    """Head and shoulders in the dark, with light on their edges."""
    painter.save()
    painter.translate(PERSON)
    _paint_glow(painter, QPointF(0, 0), 205, 0.4)
    body = QPainterPath(QPointF(-190, 330))
    body.cubicTo(-190, 190, -110, 160, -46, 142)
    body.lineTo(-46, 60)
    body.lineTo(46, 60)
    body.lineTo(46, 142)
    body.cubicTo(110, 160, 190, 190, 190, 330)
    painter.fillPath(body, QColor(scheme.LOGO_PERSON))
    head = QRectF(-104, -122, 208, 244)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(scheme.LOGO_PERSON))
    painter.drawEllipse(head)
    edges = QPainterPath()
    edges.arcMoveTo(head, 13)
    edges.arcTo(head, 13, 154)
    for side in (-1, 1):
        edges.moveTo(176 * side, 262)
        edges.cubicTo(166 * side, 200, 120 * side, 180, 76 * side, 166)
    painter.strokePath(edges, _round_pen(scheme.LOGO_PERSON_EDGE, 8))
    painter.restore()


def _paint_mask_shadow(painter: QPainter) -> None:
    """Soft at its edges: many faint lines of different widths, one over the other."""
    painter.save()
    painter.translate(8, 12)
    _place_mask(painter)
    for width in range(4, 37, 4):
        painter.strokePath(_mask(), _round_pen(_clear("#050818", 0.055), width))
    painter.restore()


def _paint_mask(painter: QPainter, eye_open: float) -> None:
    painter.save()
    _place_mask(painter)
    painter.fillPath(
        _mask(), _shaded(QRectF(-100, -112, 200, 236), scheme.LOGO_MASK, scheme.LOGO_MASK_SHADE)
    )
    painter.fillPath(_mask_side(), _clear(scheme.LOGO_MASK_SIDE, 0.55))
    brow = QPainterPath(QPointF(-80, -86))
    brow.cubicTo(-42, -110, 42, -110, 80, -86)
    painter.strokePath(brow, QPen(_clear(scheme.LOGO_MASK, 0.9), 5))
    for side in (-1, 1):
        painter.fillPath(_eye(side, eye_open), QColor(scheme.LOGO_PERSON))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(scheme.LOGO_PERSON))
    painter.drawEllipse(QPointF(0, 68), 24, 13)
    painter.restore()


def _place_mask(painter: QPainter) -> None:
    painter.translate(MASK)
    painter.rotate(MASK_TILT)
    painter.scale(MASK_SCALE, MASK_SCALE)


def _mask() -> QPainterPath:
    path = QPainterPath(QPointF(-86, -90))
    path.cubicTo(-44, -118, 44, -118, 86, -90)
    path.cubicTo(100, -8, 74, 78, 0, 124)
    path.cubicTo(-74, 78, -100, -8, -86, -90)
    return path


def _mask_side() -> QPainterPath:
    """The half that is turned away from the light, along the nose."""
    path = QPainterPath(QPointF(0, -111))
    path.cubicTo(32, -112, 62, -106, 86, -90)
    path.cubicTo(100, -8, 74, 78, 0, 124)
    path.cubicTo(10, 80, 16, 60, 0, 40)
    path.cubicTo(20, 30, 12, 0, 6, -40)
    path.closeSubpath()
    return path


def _eye(side: int, eye_open: float) -> QPainterPath:
    """`side` is -1 for the left eye and 1 for the right one."""
    middle, opened = -28, max(0.12, eye_open)

    def height(y: float) -> float:
        return middle + (y - middle) * opened

    path = QPainterPath(QPointF(66 * side, middle))
    path.cubicTo(52 * side, height(-52), 26 * side, height(-50), 14 * side, height(-26))
    path.cubicTo(30 * side, height(-14), 52 * side, height(-14), 66 * side, middle)
    return path


def _paint_voice(painter: QPainter, symbol: Symbol, levels: Sequence[float]) -> None:
    width = symbol.thickness
    painter.setPen(Qt.PenStyle.NoPen)
    for bar, level in zip(symbol.bars, levels, strict=True):
        height = max(width, bar.height * level)
        painter.setBrush(_clear(scheme.LOGO_VOICE, bar.strength))
        painter.drawRoundedRect(
            QRectF(bar.x - width / 2, symbol.middle - height / 2, width, height),
            width / 2,
            width / 2,
        )


def _paint_glow(painter: QPainter, middle: QPointF, radius: float, strength: float) -> None:
    glow = QRadialGradient(middle, radius)
    for place, part in ((0, 1), (0.6, 0.97), (0.72, 0.8), (0.83, 0.5), (0.92, 0.18), (1, 0)):
        glow.setColorAt(place, _clear(scheme.LOGO_GLOW, strength * part))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(middle, radius, radius)


def _round_pen(colour: str | QColor, width: float) -> QPen:
    return QPen(
        QColor(colour),
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


def _clear(colour: str, strength: float) -> QColor:
    """A colour that lets some of what is behind it through."""
    result = QColor(colour)
    result.setAlphaF(strength)
    return result


def _shaded(area: QRectF, light: str, dark: str) -> QLinearGradient:
    shade = QLinearGradient(area.topLeft(), area.bottomLeft())
    shade.setColorAt(0, QColor(light))
    shade.setColorAt(1, QColor(dark))
    return shade
