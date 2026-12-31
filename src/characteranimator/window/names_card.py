"""Beside the script for all: who can speak, and the cues that fit their lines to each other."""

from PySide6.QtCore import QPoint, Signal

from characteranimator.app.shared_script import cue_tags
from characteranimator.window.folding import Fold, Notice
from characteranimator.window.icons import Drawing
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.card import Card
from characteranimator.window.material.menu import Menu
from characteranimator.window.settings_parts import ValueList
from characteranimator.window.short_names import shortened
from characteranimator.window.tag_list import WIDTH
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, text

LONGEST_CUE = 36
ABOUT = "Cues fit the lines to each other. The voices are measured first, so you never write times."


class NamesCard(Card):
    line_wanted = Signal(str)  # the name to write before it
    cue_wanted = Signal(str)  # with its brackets
    lines_moved = Signal(str, str)  # from a name nobody has to another one

    def __init__(self):
        self._names: list[str] = []
        self._nobody = ""
        self._who = ValueList({}, "Name")
        self._who.picked.connect(lambda _name: self._name_cues())
        self._start = button("New line with this name", self._ask_line, Look.TONAL, Drawing.PLUS)
        self._cues = [
            button("", lambda place=place: self._ask_cue(place), Look.TEXT) for place in range(4)
        ]
        self._problem = Notice(Tone.WARNING)
        self._give = button("Give the lines to…", self._offer_names, Look.TONAL)
        self._give_fold = Fold(self._give, gap=8)
        self._give_fold.set_open(False)
        layout = column(self._problem, self._give_fold, gap=0)
        layout.addWidget(self._who)
        layout.addSpacing(8)
        layout.addWidget(self._start)
        layout.addSpacing(12)
        layout.addWidget(text("Timing", "heading"))
        layout.addWidget(text(ABOUT, "muted", wrap=True))
        for cue in self._cues:
            layout.addWidget(cue)
        layout.addStretch(1)
        super().__init__(layout)
        layout.setContentsMargins(12, 12, 12, 8)
        self.setFixedWidth(WIDTH)

    def offer(self, names: list[str]) -> None:
        if names == self._names:
            return
        chosen = self._who.currentData()
        self._names = names
        self._who.offer({name: name for name in names})
        if chosen in names:
            self._who.choose(chosen, chosen)
        self._name_cues()

    def show_nobody(self, name: str) -> None:
        """A name in the script that no layer has. Empty when there is none."""
        self._nobody = name
        self._give_fold.set_open(bool(name and self._names))
        if name:
            self._problem.say(f"No layer is called “{shortened(name)}”.", Tone.WARNING)
        else:
            self._problem.leave()

    def _name_cues(self) -> None:
        name = self._who.currentData()
        for part in (self._start, *self._cues):
            part.setEnabled(name is not None)
        for cue, tag in zip(self._cues, cue_tags(name or "Name"), strict=True):
            cue.setText(shortened(tag.text, LONGEST_CUE).replace("&", "&&"))
            cue.setToolTip(tag.about)

    def _ask_line(self) -> None:
        self.line_wanted.emit(self._who.currentData())

    def _ask_cue(self, place: int) -> None:
        self.cue_wanted.emit(cue_tags(self._who.currentData())[place].text)

    def _offer_names(self) -> None:
        menu = Menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        nobody = self._nobody
        for name in self._names:
            menu.add(shortened(name), None, lambda name=name: self.lines_moved.emit(nobody, name))
        menu.popup(self._give.mapToGlobal(QPoint(0, self._give.height())))
