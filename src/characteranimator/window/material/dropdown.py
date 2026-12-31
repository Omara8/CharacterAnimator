"""The Material 3 drop-down list, still Qt's own kind underneath."""

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPaintEvent, QWheelEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QListView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)
from shiboken6 import isValid

from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.menu import (
    ICON,
    LINE_HEIGHT,
    PADDING,
    SIDE,
    make_see_through,
    paint_surface,
)
from characteranimator.window.material.motion import Curve, Motion, Speed
from characteranimator.window.material.outline import Outline
from characteranimator.window.material.painting import (
    Follower,
    content_colour,
    smooth_painter,
    tint,
    words_width,
)
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import BAR_ROOM, GlidingBar

MOST_LINES = 8
DISTANCE = 4  # between the box and its open list
GAP = 12
NARROWEST = 96
WIDEST = 480
IS_HEADING = Qt.ItemDataRole.UserRole + 1
OPENING_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)
BOX_ROOM = """
QComboBox {
    background: transparent; min-width: 0; padding: 0; border: 0; combobox-popup: 0;
}
"""
LIST_ROOM = "QListView { background: transparent; border: 0; padding: 0; }"


class _Lines(QStyledItemDelegate):
    """Paints the lines of an open list. The chosen one has its own colour and a tick."""

    def __init__(self, box: QComboBox, fade: Motion):
        super().__init__(box)
        self._box = box
        self._fade = fade

    def sizeHint(
        self, _option: QStyleOptionViewItem, line: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        width = words_width(str(line.data()), Type.BODY)
        return QSize(width + 2 * SIDE + GAP + ICON, LINE_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        line: QModelIndex | QPersistentModelIndex,
    ) -> None:
        area = QRectF(option.rect)
        if line.data(IS_HEADING):
            self._paint_heading(painter, area, str(line.data()))
            return
        chosen = line.row() == self._box.currentIndex()
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        words = scheme.ON_SECONDARY_CONTAINER if chosen else scheme.ON_SURFACE
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._fade.now)
        if chosen:
            painter.fillRect(area, QColor(scheme.SECONDARY_CONTAINER))
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(area, tint(words, scheme.PRESSED))
        colour = content_colour(words, enabled)
        room = area.adjusted(SIDE, 0, -SIDE - ICON - GAP, 0)
        draw_words(painter, room, str(line.data()), Type.BODY, colour)
        if chosen:
            top = area.center().y() - ICON / 2
            sign = QRectF(area.right() - SIDE - ICON, top, ICON, ICON)
            draw_drawing(painter, sign, Drawing.TICK, colour)
        painter.restore()

    def _paint_heading(self, painter: QPainter, area: QRectF, words: str) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._fade.now)
        room = area.adjusted(SIDE, 0, -SIDE, 0)
        draw_words(painter, room, words, Type.LABEL, QColor(scheme.PRIMARY))
        painter.restore()


class _Popup(QObject):
    """Gives Qt's own list window round corners and lets it fade in."""

    def __init__(self, box: QComboBox):
        super().__init__(box)
        self._box = box
        self._view = QListView()
        self._view.setStyleSheet(LIST_ROOM)
        self._view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._view.setVerticalScrollBar(GlidingBar())
        self._fade = Motion(self, self._redraw, Speed.QUICK, Curve.ENTER)
        box.setView(self._view)
        box.setItemDelegate(_Lines(box, self._fade))
        self._window = self._view.window()
        self._window.setFrameShape(QFrame.Shape.NoFrame)
        self._window.layout().setContentsMargins(1, PADDING, 1, PADDING)
        make_see_through(self._window)
        self._window.installEventFilter(self)

    @property
    def is_open(self) -> bool:
        return self._window.isVisible()

    def place(self, field: QRect) -> None:
        """Below the field, or above it when there is no room; as wide as the longest line."""
        box = self._box
        screen = box.screen().availableGeometry()
        lines = min(box.count(), box.maxVisibleItems())
        width = max(self._view.sizeHintForColumn(0) + BAR_ROOM + 2, field.width())
        area = QRect(0, 0, min(width, screen.width()), lines * LINE_HEIGHT + 2 * PADDING)
        area.moveTopLeft(box.mapToGlobal(field.bottomLeft()) + QPoint(0, DISTANCE))
        if area.bottom() > screen.bottom():
            area.moveBottom(box.mapToGlobal(field.topLeft()).y() - DISTANCE)
        area.moveTop(max(area.top(), screen.top()))
        area.moveRight(min(area.right(), screen.right()))
        area.moveLeft(max(area.left(), screen.left()))
        self._window.setGeometry(area)
        self._window.layout().activate()
        first = max(box.currentIndex() - lines // 2, 0)  # the chosen line is in the middle
        self._view.verticalScrollBar().setValue(first * LINE_HEIGHT)

    def eventFilter(self, window: QObject, event: QEvent) -> bool:
        match event.type():
            case QEvent.Type.Paint:
                painter = smooth_painter(self._window)
                painter.setOpacity(self._fade.now)
                paint_surface(painter, self._window)
                return True
            case QEvent.Type.Show:
                self._fade.jump_to(0)
                self._fade.glide_to(1)
                self._box.update()
            case QEvent.Type.Hide if isValid(self._box):  # not while the box is thrown away
                self._fade.stop()
                self._box.update()
        return super().eventFilter(window, event)

    def _redraw(self, _value: float) -> None:
        self._window.update()
        self._view.viewport().update()


class Dropdown(QComboBox):
    """A list that opens when pressed. `label` floats in the line of its box."""

    def __init__(self, label: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setStyleSheet(BOX_ROOM)
        self.ensurePolished()  # Qt's list window reads the style only once, when it is made
        self.setAccessibleName(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMaxVisibleItems(MOST_LINES)
        self._outline = Outline(self, label)
        self._turn = Follower(self)
        self._popup = _Popup(self)
        for change in ("rowsInserted", "rowsRemoved", "dataChanged", "modelReset"):
            getattr(self.model(), change).connect(self.updateGeometry)

    def add_heading(self, words: str) -> None:
        """A line above a group of others, which cannot be chosen."""
        self.addItem(words)
        line = self.model().item(self.count() - 1)
        line.setData(True, IS_HEADING)
        line.setEnabled(False)

    def sizeHint(self) -> QSize:
        words = (words_width(self.itemText(line), Type.BODY) for line in range(self.count()))
        widest = max(self._outline.label_width, *words, 0)
        width = min(max(widest + 2 * SIDE + GAP + ICON, NARROWEST), WIDEST)
        return QSize(width, self._outline.height)

    def minimumSizeHint(self) -> QSize:
        return QSize(NARROWEST, self._outline.height)

    def showPopup(self) -> None:
        super().showPopup()
        if self._popup.is_open:  # an empty list does not open
            self._popup.place(self._outline.box().toRect())

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in OPENING_KEYS:
            self.showPopup()
        else:
            super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Scrolling the page must never change a choice."""
        event.ignore()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = smooth_painter(self)
        is_open, enabled = self._popup.is_open, self.isEnabled()
        words = self.currentText()
        self._outline.paint(painter, SIDE, self.hasFocus() or is_open, bool(words))
        box = self._outline.box()
        room = box.adjusted(SIDE, 0, -SIDE - ICON - GAP, 0)
        draw_words(painter, room, words, Type.BODY, content_colour(scheme.ON_SURFACE, enabled))
        painter.translate(box.right() - SIDE - ICON / 2, box.center().y())
        painter.rotate(180 * self._turn.follow(float(is_open)))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        arrow = QRectF(-ICON / 2, -ICON / 2, ICON, ICON)
        colour = content_colour(scheme.ON_SURFACE_VARIANT, enabled)
        draw_drawing(painter, arrow, Drawing.DOWN, colour)
