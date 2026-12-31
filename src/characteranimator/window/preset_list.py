"""The voice presets to choose from: as a drop-down list, and as a plain list to click."""

from collections.abc import Collection

from PySide6.QtCore import QRectF, QSize, Signal
from PySide6.QtGui import QColor, QPainter, QShowEvent
from PySide6.QtWidgets import QButtonGroup, QSizePolicy, QWidget

from characteranimator.app.voice_presets import PresetEntry, PresetLibrary
from characteranimator.sound.effects import NORMAL
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look, Paints, RoundedButton
from characteranimator.window.material.card import Card
from characteranimator.window.material.dropdown import Dropdown
from characteranimator.window.material.painting import rounded, words_width
from characteranimator.window.material.pressable import draw_drawing, draw_words
from characteranimator.window.material.scheme import Corner, Type
from characteranimator.window.material.scroll import ScrollArea
from characteranimator.window.widgets import button, column, empty, row, text

NORMAL_WORDS = "Normal voice"
REGULAR = "Regular voice"
CUSTOM, DEFAULT = "Custom modulated voices", "Default modulated voices"
GONE_WORDS = "No longer there"
NOT_SAVED = "Not saved yet"
MOST_LINES = 16  # of the open drop-down list, with its headings
LINE_HEIGHT = 48
NARROWEST_LINE = 140
SIDE, DRAWING, GAP = 16, 18, 12
DOT = 8


class PresetChoice(Dropdown):
    """Every voice preset, in groups. It reads them again whenever it comes into sight."""

    picked = Signal(str)  # the id of a preset, `NORMAL` for none

    def __init__(self, presets: PresetLibrary, label: str = "Voice preset"):
        super().__init__(label)
        self._presets = presets
        self._chosen = NORMAL
        self.setMaxVisibleItems(MOST_LINES)
        self.activated.connect(self._pick)
        self.refresh()

    def refresh(self) -> None:
        """Offer what is there now. The chosen one stays chosen."""
        self.clear()
        presets = self._presets.all()
        self._add_group(REGULAR, [(NORMAL_WORDS, NORMAL)])
        self._add_group(CUSTOM, [(one.name, one.id) for one in presets if not one.is_ready_made])
        self._add_group(DEFAULT, [(one.name, one.id) for one in presets if one.is_ready_made])
        self._show_chosen()

    def choose(self, preset_id: str | None) -> None:
        """Show a preset as chosen, without telling anyone. None is the normal voice."""
        self._chosen = preset_id or NORMAL
        self._show_chosen()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def _add_group(self, heading: str, lines: list[tuple[str, str]]) -> None:
        """`lines` are names and ids. A group without any is left out."""
        if lines:
            self.add_heading(heading)
        for name, preset_id in lines:
            self.addItem(name, preset_id)

    def _show_chosen(self) -> None:
        if self.findData(self._chosen) < 0:
            self.addItem(GONE_WORDS, self._chosen)
        self.setCurrentIndex(self.findData(self._chosen))

    def _pick(self, _line: int) -> None:
        self._chosen = self.currentData()
        self.refresh()
        self.picked.emit(self._chosen)


class PresetLine(RoundedButton):
    """One preset. A dot at its end says that its changes are not saved yet."""

    def __init__(self, name: str):
        super().__init__(name.replace("&", "&&"), Paints("", scheme.ON_SURFACE), Corner.MEDIUM)
        self._is_unsaved = False
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_unsaved(self, is_unsaved: bool) -> None:
        self._is_unsaved = is_unsaved
        self.setAccessibleDescription(NOT_SAVED if is_unsaved else "")
        self.update()

    def sizeHint(self) -> QSize:
        words = words_width(self.text(), Type.LABEL)
        return QSize(2 * SIDE + DRAWING + 2 * GAP + words + DOT, LINE_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(NARROWEST_LINE, LINE_HEIGHT)

    def _paint_content(self, painter: QPainter, area: QRectF) -> None:
        colour = self._content_colour(scheme.ON_SURFACE, scheme.ON_SECONDARY_CONTAINER)
        middle = area.center().y()
        sign = QRectF(SIDE, middle - DRAWING / 2, DRAWING, DRAWING)
        draw_drawing(painter, sign, Drawing.WAVES, colour)
        words = area.adjusted(SIDE + DRAWING + GAP, 0, -SIDE - DOT - GAP, 0)
        draw_words(painter, words, self.text(), Type.LABEL, colour)
        if self._is_unsaved:
            dot = QRectF(area.right() - SIDE - DOT, middle - DOT / 2, DOT, DOT)
            painter.fillPath(rounded(dot, DOT / 2), QColor(scheme.PRIMARY))


class PresetList(Card):
    """The ready-made presets, then the user's own, and a button for a new one."""

    picked = Signal(str)
    new_wanted = Signal()

    def __init__(self):
        super().__init__(column())
        self._names: list[tuple[str, str]] = []
        self._lines: dict[str, PresetLine] = {}
        self._group = QButtonGroup(self)
        self._ready, self._own = column(gap=2), column(gap=2)
        content = column(text(DEFAULT, "section"), gap=8)
        content.addLayout(self._ready)
        content.addSpacing(8)
        content.addWidget(text(CUSTOM, "section"))
        content.addLayout(self._own)
        new = button("New preset", self.new_wanted.emit, Look.TONAL, Drawing.PLUS)
        content.addLayout(row(new, None))
        content.addStretch(1)
        self.layout().addWidget(ScrollArea(content))

    def offer(self, presets: list[PresetEntry]) -> None:
        names = [(preset.id, preset.name) for preset in presets]
        if names == self._names:
            return
        self._names = names
        self._lines = {}
        for part in (self._ready, self._own):
            empty(part)
        for preset in presets:
            part = self._ready if preset.is_ready_made else self._own
            part.addWidget(self._line_for(preset))

    def choose(self, preset_id: str) -> None:
        """Show one as chosen, without telling anyone."""
        self._lines[preset_id].setChecked(True)

    def mark_unsaved(self, preset_ids: Collection[str]) -> None:
        for preset_id, line in self._lines.items():
            line.set_unsaved(preset_id in preset_ids)

    def _line_for(self, preset: PresetEntry) -> QWidget:
        line = PresetLine(preset.name)
        line.clicked.connect(lambda _checked: self.picked.emit(preset.id))
        self._group.addButton(line)
        self._lines[preset.id] = line
        return line
