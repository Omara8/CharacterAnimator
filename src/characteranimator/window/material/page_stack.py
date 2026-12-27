"""Pages on top of each other. Changing page slides and fades from one to the next."""

from PySide6.QtCore import QEvent, QPoint, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent, QPixmap, QRegion, QResizeEvent
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.scroll import ScrollArea

SLIDE = 32  # pixels
HAND_OVER = 0.3  # the old page is gone at this part of the way; then the new one appears


class PageStack(QStackedWidget):
    """The new page is the current one at once; only pictures of the two pages move.

    It asks for the room of the page in sight only, so a tall page never stretches the others.
    """

    def __init__(self, background: str = scheme.SURFACE):
        """`background` is the colour behind the pages."""
        super().__init__()
        self._background = QColor(background)
        self._curtain = _Curtain(self, self._background)
        self.currentChanged.connect(self._curtain.drop)
        self.currentChanged.connect(lambda _index: self.updateGeometry())

    @property
    def is_moving(self) -> bool:
        return self._curtain.isVisible()

    def show_page(self, page: QWidget, glide: bool = True) -> None:
        """Go to `page`. `glide=False`: it simply appears, for a page that shows a video."""
        old = self.currentWidget()
        if page is old:
            return
        if not (glide and old and Motion.is_on and self.isVisible() and not self.size().isEmpty()):
            self.setCurrentWidget(page)
            return
        forward = self.indexOf(page) > self.currentIndex()
        leaving = self._curtain.picture() if self.is_moving else self._picture_of(old)
        self.setCurrentWidget(page)
        _settle_sizes()
        self._curtain.play(leaving, self._picture_of(page), forward)

    def hasHeightForWidth(self) -> bool:
        return False

    def sizeHint(self) -> QSize:
        """No more than it needs; whoever has room to spare gives it more."""
        return self.minimumSizeHint()

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return _least_size(page, self.width()) if page else QSize()

    def resizeEvent(self, event: QResizeEvent) -> None:
        self._curtain.drop()
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()  # words that wrap need another height now
        super().resizeEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        self._curtain.drop()
        super().hideEvent(event)

    def _picture_of(self, page: QWidget) -> QPixmap:
        result = _blank(self, self._background)
        page.render(result, page.pos(), QRegion(), QWidget.RenderFlag.DrawChildren)
        return result


class PageRoom(ScrollArea):
    """The place of a page stack in a window. It scrolls when a page needs more than there is."""

    def __init__(self, pages: PageStack):
        super().__init__(pages)
        pages.currentChanged.connect(self._start_at_the_top)

    def _start_at_the_top(self, _index: int) -> None:
        for bar in (self.verticalScrollBar(), self.horizontalScrollBar()):
            bar.setValue(0)


class _Curtain(QWidget):
    """Covers the pages while their pictures move, and lets the mouse through."""

    def __init__(self, stack: QStackedWidget, background: QColor):
        super().__init__(stack)
        self._background = background
        self._leaving, self._arriving = QPixmap(), QPixmap()
        self._direction = 1
        self._motion = Motion(self, lambda _value: self.update(), Speed.MEDIUM)
        self._motion.finished.connect(self.drop)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def play(self, leaving: QPixmap, arriving: QPixmap, forward: bool) -> None:
        self._leaving, self._arriving = leaving, arriving
        self._direction = 1 if forward else -1
        self.setGeometry(self.parentWidget().rect())
        self._motion.jump_to(0)
        self.show()
        self.raise_()
        self._motion.glide_to(1)

    def drop(self) -> None:
        """Uncover the live page."""
        self._motion.stop()
        self.hide()
        self._leaving, self._arriving = QPixmap(), QPixmap()

    def picture(self) -> QPixmap:
        """What it shows right now, so that the next movement can start from it."""
        result = _blank(self, self._background)
        self.render(result, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        return result

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._background)
        way = self._motion.now
        offset = SLIDE * self._direction
        if way < HAND_OVER:
            painter.setOpacity(1 - way / HAND_OVER)
            painter.drawPixmap(QPointF(-offset * way, 0), self._leaving)
        else:
            painter.setOpacity((way - HAND_OVER) / (1 - HAND_OVER))
            painter.drawPixmap(QPointF(offset * (1 - way), 0), self._arriving)


def _least_size(page: QWidget, width: int) -> QSize:
    """The smallest size that shows all of `page` when it can be this wide."""
    least = page.minimumSizeHint().expandedTo(page.minimumSize())
    layout = page.layout()
    if layout and layout.hasHeightForWidth():
        height = layout.totalMinimumHeightForWidth(max(width, least.width()))
        least.setHeight(max(least.height(), height))
    return least


def _settle_sizes() -> None:
    """Carry out the layout changes that wait. A resize while the curtain opens leaves it stuck."""
    QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)


def _blank(widget: QWidget, colour: QColor) -> QPixmap:
    ratio = widget.devicePixelRatioF()
    result = QPixmap(widget.size() * ratio)
    result.setDevicePixelRatio(ratio)
    result.fill(colour)
    return result
