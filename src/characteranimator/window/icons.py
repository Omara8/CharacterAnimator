"""The app's small line drawings, painted in any colour and sharp on any screen."""

from enum import Enum

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

SHARPNESS = 2  # drawn this many times larger, for screens set to more than 100 %


class Drawing(Enum):
    PERSON = '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c0-4 3-6 7-6s7 2 7 6"/>'
    VIDEO = '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9.5v5l4.5-2.5z"/>'
    PULSE = '<path d="M3 12h4l2.5-6 4 12L16 12h5"/>'
    TICK = '<path d="M5 12.5l4.5 4.5L19 7.5"/>'
    TICK_RING = '<circle cx="12" cy="12" r="9.5"/><path d="M7.5 12.5l3 3 6-6.5"/>'
    CROSS_RING = '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>'
    WARNING = '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17.2v.1"/>'
    DASH_RING = '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'
    CLOCK = '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'
    SLIDERS = (
        '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/>'
        '<circle cx="16" cy="7" r="2.6"/><circle cx="8" cy="17" r="2.6"/>'
    )
    UPLOAD = '<path d="M12 16V5M7 10l5-5 5 5M4 19h16"/>'
    DOWNLOAD = '<path d="M12 4v11M7 10l5 5 5-5M4 19h16"/>'
    PLUS = '<path d="M12 5v14M5 12h14"/>'
    CROSS = '<path d="M6 6l12 12M18 6L6 18"/>'
    BACK = '<path d="M20 12H5M11 6l-6 6 6 6"/>'
    DOWN = '<path d="M6 9.5l6 6 6-6"/>'
    SEARCH = '<circle cx="11" cy="11" r="6"/><path d="M15.5 15.5L20 20"/>'
    MORE = '<path d="M12 5.5v.1M12 12v.1M12 18.5v.1"/>'
    PLAY = '<path d="M8 5.5v13l10.5-6.5z"/>'
    PAUSE = '<path d="M8.5 6v12M15.5 6v12"/>'
    STOP = '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5"/>'
    AGAIN = '<path d="M19 12a7 7 0 1 1-2.2-5.1M19 4v4h-4"/>'
    UNDO = '<path d="M9 14L4.5 9.5 9 5M5 9.5h9a5 5 0 0 1 0 10h-3"/>'
    PENCIL = '<path d="M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"/>'
    COPY = (
        '<rect x="9" y="9" width="11" height="11" rx="2"/>'
        '<path d="M15 9V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3"/>'
    )
    TRASH = '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 12.5h8L17 7M10.5 11v5M13.5 11v5"/>'
    FOLDER = '<path d="M3.5 18V6h6l2 2.5h9V18z"/>'
    OPEN_OUT = '<path d="M13 5h6v6M19 5l-8 8M10 6H5v13h13v-5"/>'
    FULL_SCREEN = '<path d="M4.5 9V4.5H9M15 4.5h4.5V9M19.5 15v4.5H15M9 19.5H4.5V15"/>'
    LEAVE_FULL_SCREEN = '<path d="M9 4.5V9H4.5M19.5 9H15V4.5M15 19.5V15h4.5M4.5 15H9v4.5"/>'
    MICROPHONE = (
        '<rect x="9" y="3.5" width="6" height="10.5" rx="3"/>'
        '<path d="M6 11.5a6 6 0 0 0 12 0M12 17.5V21"/>'
    )
    SPEAKER = (
        '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>'
    )
    KEYBOARD = (
        '<rect x="3" y="6" width="18" height="12" rx="2"/>'
        '<path d="M7 10v.1M10.5 10v.1M14 10v.1M17 10v.1M8 14.5h8"/>'
    )
    WAVES = '<path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/>'
    PAGE = '<path d="M6 3.5h8l4 4V20.5H6zM9 11h6M9 15h6"/>'
    PALETTE = (
        '<path d="M12 4a8 8 0 1 0 0 16c1.6 0 2-1 1.5-2-.6-1.4.2-2.5 1.7-2.5H17a3 3 0 0 0 3-3C20 '
        '7.5 16.5 4 12 4z"/><path d="M8 11.5v.1M11 8v.1M15.5 9v.1"/>'
    )
    CLAPPER = '<path d="M4 10h16v9H4zM4 10l1-4.5L20 4l.4 3L4 10M9.5 5.2l2 3.6M14.5 4.6l2 3.4"/>'


def picture(drawing: Drawing, colour: str, size: int, thickness: float = 2.2) -> QPixmap:
    return _paint(
        f'<g fill="none" stroke="{colour}" stroke-width="{thickness}" stroke-linecap="round" '
        f'stroke-linejoin="round">{drawing.value}</g>',
        size,
    )


def _paint(shapes: str, size: int) -> QPixmap:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{shapes}</svg>'
    image = QPixmap(size * SHARPNESS, size * SHARPNESS)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(image.rect()))
    painter.end()
    image.setDevicePixelRatio(SHARPNESS)
    return image
