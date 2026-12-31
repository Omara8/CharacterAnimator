"""Shows the live character inside the app, the way other programs receive it."""

from collections.abc import Callable

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QHideEvent,
    QImage,
    QPainter,
    QPaintEvent,
    QPixmap,
    QShowEvent,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.app.errors import AppError
from characteranimator.service.client import LiveState, Pixels
from characteranimator.window.background import Background
from characteranimator.window.material import scheme
from characteranimator.window.material.painting import rounded, type_font
from characteranimator.window.material.pressable import Pressable
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.widgets import column
from characteranimator.window.window_size import fit_to_screen

PICTURE_EVERY_MS = 66
SIZE = 380
SQUARE = 12  # of the pattern that stands for see-through
LARGE_SHARE, SMALLEST_SHARE = 0.5, 0.2  # of the free part of the screen
GROUND = scheme.SURFACE_CONTAINER_HIGHEST

NOT_LIVE = "Press Start to see your character"
COMING = "The picture comes up in a moment"
HIDDEN = "The character is hidden"
HOW_TO = "Press for the whole picture. It is smoother in Streamlabs and OBS than here."


class SmallPreview(Pressable):
    """The middle of the picture, where the character stands."""

    def __init__(self):
        super().__init__("Show the character larger", scheme.ON_SURFACE)
        self._image: QImage | None = None
        self._words = NOT_LIVE

    @property
    def image(self) -> QImage | None:
        return self._image

    def sizeHint(self) -> QSize:
        return QSize(SIZE, SIZE)

    def show_image(self, image: QImage | None, words: str) -> None:
        """`words` are shown while there is no picture."""
        self._image, self._words = image, words
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            area = QRectF(self.rect())
            shape = rounded(area, Corner.MEDIUM)
            painter.fillPath(shape, _see_through_pattern())
            if self._image:
                paint_rounded(painter, area, self._image, Corner.MEDIUM)
            else:
                painter.setFont(type_font(Type.BODY))
                painter.setPen(QColor(scheme.ON_SURFACE_VARIANT))
                painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self._words)
            self._layer.paint(painter, shape)
            ring = rounded(area.adjusted(1, 1, -1, -1), Corner.MEDIUM - 1)
            self._layer.paint_focus_ring(painter, ring)


class LargePreview(QWidget):
    """A window of its own, so that the settings can be changed beside it."""

    def __init__(self, parent: QWidget):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Live character")
        fit_to_screen(self, LARGE_SHARE, SMALLEST_SHARE)
        self._image: QImage | None = None

    def show_image(self, image: QImage | None) -> None:
        self._image = image
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor(GROUND))
            if self._image:
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                size = self._image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
                place = QRectF(0, 0, size.width(), size.height())
                place.moveCenter(QRectF(self.rect()).center())
                painter.drawImage(place, self._image)


class LivePreview(QWidget):
    """Asks for pictures only while someone can see them."""

    def __init__(self, background: Background, take_picture: Callable[[], Pixels | None]):
        """`take_picture` is slow and only called in the background."""
        super().__init__()
        self._small = SmallPreview()
        self._small.setToolTip(HOW_TO)
        self._small.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setLayout(column(self._small))
        self._background, self._take_picture = background, take_picture
        self._large = LargePreview(self)
        self._small.clicked.connect(self._enlarge)
        self._is_shown = False
        self._waiting_words = NOT_LIVE
        self._is_fetching = False
        self._timer = QTimer(self, interval=PICTURE_EVERY_MS)
        self._timer.timeout.connect(self._fetch)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._follow()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        if not event.spontaneous():
            self._large.hide()
        self._follow()

    def show_state(self, state: LiveState | None) -> None:
        self._is_shown = state is not None and state.shown
        self._waiting_words = _words_without_picture(state)
        self._follow()

    def _follow(self) -> None:
        if not (self._is_shown and self.isVisible()):
            self._timer.stop()
            self._show(None)
        elif not self._timer.isActive():
            self._show(None)
            self._timer.start()

    def _enlarge(self) -> None:
        self._large.show()
        self._large.raise_()
        self._large.activateWindow()

    def _fetch(self) -> None:
        if self._is_fetching or not (_is_on_screen(self) or _is_on_screen(self._large)):
            return
        self._is_fetching = True
        self._background.run(
            lambda: _as_image(self._take_picture), self._take, lambda _error: self._take(None)
        )

    def _take(self, image: QImage | None) -> None:
        self._is_fetching = False
        if self._timer.isActive():
            self._show(image)

    def _show(self, image: QImage | None) -> None:
        self._small.show_image(image, self._waiting_words)
        self._large.show_image(image)


def _words_without_picture(state: LiveState | None) -> str:
    if state is None:
        return NOT_LIVE
    return COMING if state.shown else HIDDEN


def _see_through_pattern() -> QBrush:
    """Squares in two shades, as picture editors show what is see-through."""
    tile = QPixmap(2 * SQUARE, 2 * SQUARE)
    tile.fill(QColor(scheme.SURFACE_CONTAINER_LOW))
    with QPainter(tile) as painter:
        for place in (0, SQUARE):
            painter.fillRect(place, place, SQUARE, SQUARE, QColor(scheme.SURFACE_CONTAINER_HIGH))
    return QBrush(tile)


def _is_on_screen(widget: QWidget) -> bool:
    """A widget in a minimized window still counts as visible for Qt."""
    return widget.isVisible() and not widget.window().isMinimized()


def _as_image(take_picture: Callable[[], Pixels | None]) -> QImage | None:
    """None while there is nobody to see or the service does not answer."""
    try:
        picture = take_picture()
    except AppError:
        return None
    if picture is None:
        return None
    kind = QImage.Format.Format_RGBA8888_Premultiplied
    image = QImage(picture.data, picture.width, picture.height, 4 * picture.width, kind)
    return image.copy()  # the first one only borrows the bytes
