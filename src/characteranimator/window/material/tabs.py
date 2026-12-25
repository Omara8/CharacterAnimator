"""Tabs with a line that glides to the chosen one."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QSizePolicy, QWidget

from characteranimator.window.material import scheme
from characteranimator.window.material.motion import Motion, Speed
from characteranimator.window.material.painting import rounded, words_width
from characteranimator.window.material.pressable import (
    Pressable,
    draw_words,
    pill,
)
from characteranimator.window.material.scheme import Corner, Type

HEIGHT = 48
SIDE = 20
LINE = 3
RING_INSET = 4.0


class Tab(Pressable):
    def __init__(self, words: str):
        super().__init__(words, scheme.ON_SURFACE)
        self.setCheckable(True)
        self.setAutoDefault(False)

    def sizeHint(self) -> QSize:
        return QSize(2 * SIDE + words_width(self.text(), Type.LABEL), HEIGHT)

    def paintEvent(self, _event: QPaintEvent) -> None:
        with self._painter() as painter:
            area = QRectF(self.rect())
            self._layer.paint(painter, rounded(area, 0))
            draw_words(
                painter,
                area,
                self.text(),
                Type.LABEL,
                self._content_colour(scheme.ON_SURFACE_VARIANT, scheme.PRIMARY),
                Qt.AlignmentFlag.AlignHCenter,
            )
            inner = area.adjusted(RING_INSET, RING_INSET, -RING_INSET, -RING_INSET)
            self._layer.paint_focus_ring(painter, rounded(inner, Corner.SMALL))


class Tabs(QWidget):
    """The first tab is chosen at the start."""

    picked = Signal(int)

    def __init__(self, titles: list[str]):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._group = QButtonGroup(self)
        self._left = Motion(self, self._redraw, Speed.MEDIUM)
        self._right = Motion(self, self._redraw, Speed.MEDIUM)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for index, title in enumerate(titles):
            tab = self._new_tab(title, index)
            self._group.addButton(tab, index)
            layout.addWidget(tab)
        layout.addStretch(1)
        self.choose(0)
        self._group.idToggled.connect(self._follow)
        self._group.idClicked.connect(self.picked)

    def _new_tab(self, title: str, _index: int) -> Tab:
        return Tab(title)

    def choose(self, index: int) -> None:
        """Show a tab as chosen, without telling anyone."""
        self._group.button(index).setChecked(True)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._jump()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._jump()

    def paintEvent(self, _event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            bottom = self.height()
            painter.fillRect(0, bottom - 1, self.width(), 1, QColor(scheme.OUTLINE_VARIANT))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setClipRect(self.rect())
            line = QRectF(self._left.now, bottom - LINE, self._right.now - self._left.now, 2 * LINE)
            painter.fillPath(pill(line), QColor(scheme.PRIMARY))

    def _ends(self) -> tuple[int, int]:
        """Where the line starts and stops: right under what the chosen tab shows."""
        place = self._group.checkedButton().geometry()
        return place.left() + SIDE, place.right() + 1 - SIDE

    def _follow(self, _index: int, chosen: bool) -> None:
        if not chosen:
            return
        if not self.isVisible():
            self._jump()
            return
        left, right = self._ends()
        self._left.glide_to(left)
        self._right.glide_to(right)

    def _jump(self) -> None:
        left, right = self._ends()
        self._left.jump_to(left)
        self._right.jump_to(right)

    def _redraw(self, _value: float) -> None:
        self.update()
