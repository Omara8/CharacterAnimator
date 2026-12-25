"""A character's portrait with rounded corners. It fades in when it has been drawn."""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, smooth_painter, type_font
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.pictures import scaled_to_height


class PortraitPicture(QWidget):
    """The picture keeps its size; a narrower place only shows less of its sides."""

    def __init__(self, height: int):
        super().__init__()
        self._image = QImage()
        self._picture = QPixmap()
        self._words = ""
        self._strength = Motion(self, lambda _value: self.update(), Speed.MEDIUM)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.wait()

    @property
    def has_picture(self) -> bool:
        return not self._picture.isNull()

    def fitter(self) -> Callable[[QImage], QImage]:
        """Makes a picture the size `show_fitted` wants. It may run outside the window's thread."""
        return partial(scaled_to_height, height=self.height(), ratio=self.devicePixelRatioF())

    def show_fitted(self, image: QImage) -> None:
        """The same picture again changes nothing."""
        if image == self._image:
            return
        is_first = not self.has_picture
        self._image, self._picture = image, QPixmap.fromImage(image)
        self._describe("")
        if is_first and self.isVisible():
            self._strength.jump_to(0)
            self._strength.glide_to(1)
        else:
            self._strength.jump_to(1)

    def wait(self) -> None:
        self._show_words("Drawing…")

    def show_failure(self) -> None:
        self._show_words("No picture")

    def sizeHint(self) -> QSize:
        return QSize(self.height(), self.height())

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        area = QRectF(self.rect())
        shape = rounded(area, Corner.SMALL)
        painter.fillPath(shape, QColor(scheme.SURFACE_CONTAINER_HIGH))
        if self._words:
            painter.setFont(type_font(Type.BODY))
            painter.setPen(QColor(scheme.ON_SURFACE_VARIANT))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self._words)
            return
        painter.setClipPath(shape)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self._strength.now)
        size = self._picture.deviceIndependentSize()
        left = round((area.width() - size.width()) / 2)
        painter.drawPixmap(QPointF(left, 0), self._picture)

    def _show_words(self, words: str) -> None:
        self._image, self._picture = QImage(), QPixmap()
        self._describe(words)

    def _describe(self, words: str) -> None:
        self._words = words
        self.setAccessibleName(words or "Portrait")
        self.update()
