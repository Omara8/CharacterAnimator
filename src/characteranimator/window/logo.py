"""The app's sign: half a ball mask whose other half is a voice."""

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
    QPixmap,
    QTransform,
)

from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded

SHARPNESS = 2  # drawn this many times larger, for screens set to more than 100 %
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
TILE_CORNER = 0.23
SMALL = 40  # up to this many pixels fewer and thicker bars are drawn

# Everything below is in the drawing's own units.
MIDDLE = 46  # the height of the eye, and the middle of every bar
LEFT, TOP, BOTTOM = 6, 19, 73
EYE = QPointF(29, 45)
EYE_WIDTH, EYE_HEIGHT, EYE_TILT = 11.5, 6.4, 8


@dataclass(frozen=True)
class Bar:
    x: float
    height: float
    colour: str


@dataclass(frozen=True)
class Symbol:
    bars: tuple[Bar, ...]
    thickness: float

    @property
    def area(self) -> QRectF:
        right = self.bars[-1].x + self.thickness / 2
        return QRectF(LEFT, TOP, right - LEFT, BOTTOM - TOP)


FULL = Symbol(
    (
        Bar(59, 30, scheme.LOGO_VOICE),
        Bar(70.5, 54, scheme.LOGO_VOICE),
        Bar(82, 28, scheme.LOGO_VOICE_FAR),
        Bar(93.5, 12, scheme.LOGO_VOICE_FAR),
    ),
    7.4,
)
SIMPLE = Symbol(
    (Bar(62, 46, scheme.LOGO_VOICE), Bar(78.5, 22, scheme.LOGO_VOICE_FAR)),
    11,
)


def symbol_for(size: float) -> Symbol:
    return SIMPLE if size <= SMALL else FULL


def paint_symbol(
    painter: QPainter, place: QRectF, symbol: Symbol, levels: Sequence[float], eye_open: float = 1
) -> None:
    """Fits the symbol into `place`. `levels` says how loud each bar is, from 0 to 1."""
    area = symbol.area
    scale = min(place.width() / area.width(), place.height() / area.height())
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.translate(place.center())
    painter.scale(scale, scale)
    painter.translate(-area.center())
    painter.setBrush(_shaded(QRectF(LEFT, TOP, 44, 50), scheme.LOGO_MASK, scheme.LOGO_MASK_SHADE))
    painter.drawPath(_mask(eye_open))
    width = symbol.thickness
    for bar, level in zip(symbol.bars, levels, strict=True):
        height = max(width, bar.height * level)
        painter.setBrush(QColor(bar.colour))
        painter.drawRoundedRect(
            QRectF(bar.x - width / 2, MIDDLE - height / 2, width, height), width / 2, width / 2
        )
    painter.restore()


def logo_image(size: int) -> QImage:
    """The symbol on its tile, `size` pixels wide."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    tile = QRectF(image.rect())
    painter.fillPath(
        rounded(tile, size * TILE_CORNER), _shaded(tile, scheme.LOGO_TILE, scheme.LOGO_TILE_SHADE)
    )
    symbol = symbol_for(size)
    edge = size * (0.13 if symbol is SIMPLE else 0.17)
    paint_symbol(painter, tile.adjusted(edge, edge, -edge, -edge), symbol, [1] * len(symbol.bars))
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


def _mask(eye_open: float) -> QPainterPath:
    path = QPainterPath(QPointF(6.4, 27.5))
    path.quadTo(5.6, 23.2, 10, 22.8)
    path.cubicTo(25, 21.2, 39, 24.6, 47.6, 31.2)
    path.quadTo(50, 33, 50, 36)
    path.lineTo(50, 52.6)
    path.quadTo(50, 55.2, 48.2, 57.2)
    path.cubicTo(44.6, 61.6, 43, 68.4, 34, 68.4)
    path.cubicTo(17, 68.4, 8.4, 48, 6.4, 27.5)
    return path.subtracted(_eye(eye_open))


def _eye(eye_open: float) -> QPainterPath:
    # The curve reaches half as far as the points that pull it.
    pull = 2 * EYE_HEIGHT * max(0.12, eye_open)
    lens = QPainterPath(QPointF(-EYE_WIDTH, 0))
    lens.quadTo(0, -pull, EYE_WIDTH, 0)
    lens.quadTo(0, pull, -EYE_WIDTH, 0)
    placed = QTransform().translate(EYE.x(), EYE.y()).rotate(EYE_TILT)
    return placed.map(lens)


def _shaded(area: QRectF, light: str, dark: str) -> QLinearGradient:
    shade = QLinearGradient(area.topLeft(), area.bottomRight())
    shade.setColorAt(0, QColor(light))
    shade.setColorAt(1, QColor(dark))
    return shade
