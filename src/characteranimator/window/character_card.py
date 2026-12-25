"""One character in the list: its portrait, its name, and what can be done with it."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QContextMenuEvent

from characteranimator.app.characters import Character
from characteranimator.character_kind import CharacterKind
from characteranimator.window.icons import Drawing
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import IconButton, Look
from characteranimator.window.material.card import ClickCard, words_label
from characteranimator.window.material.chips import StatusChip
from characteranimator.window.material.menu import Menu
from characteranimator.window.material.scheme import Type
from characteranimator.window.portrait_picture import PortraitPicture
from characteranimator.window.short_text import ShortText
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import button, column, row

PORTRAIT_HEIGHT = 232
MARGIN = 12


class CharacterCard(ClickCard):
    """Pressing the card anywhere does the same as its Use button."""

    use = Signal()
    rename = Signal()
    remove = Signal()
    edit_joints = Signal()  # only for 2D

    def __init__(self, character: Character, in_use: bool):
        super().__init__()
        self.portrait = PortraitPicture(PORTRAIT_HEIGHT)
        self._is_model = character.kind is CharacterKind.MODEL
        self._name = ShortText("", Type.TITLE_MEDIUM)
        kind = words_label(
            "3D" if self._is_model else "2D", Type.LABEL_SMALL, scheme.ON_SURFACE_VARIANT
        )
        self._problem = words_label("", Type.BODY_SMALL, scheme.ON_SURFACE_VARIANT, wrap=True)
        self._use = button("Use", self.use.emit, Look.TONAL)
        self._in_use = StatusChip("In use", Tone.GOOD)
        self._more = IconButton(Drawing.MORE, "More")
        self._more.clicked.connect(self._open_menu_below)
        title = row(gap=8)
        title.addWidget(self._name, 1)
        title.addWidget(kind)
        actions = row(self._use, self._in_use, None, self._more, gap=0)
        layout = column(self.portrait, gap=12)
        layout.addLayout(title)
        layout.addWidget(self._problem)
        layout.addStretch(1)
        layout.addLayout(actions)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.setLayout(layout)
        self.pressed.connect(self._use.click)
        self.show_character(character, in_use)

    def show_character(self, character: Character, in_use: bool) -> None:
        self.character = character
        name = character.name
        self._name.set_words(name)
        self._problem.setText(character.problem)
        self._problem.setVisible(bool(character.problem))
        self._use.setVisible(not in_use)
        self._use.setEnabled(not in_use)
        self._in_use.setVisible(in_use)
        self._more.setAccessibleName(f"More for {name}")
        self.set_chosen(in_use)
        shape = Qt.CursorShape.ArrowCursor if in_use else Qt.CursorShape.PointingHandCursor
        self.setCursor(shape)
        self.setAccessibleName(f"{name}, in use" if in_use else f"Use {name}")

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        self._open_menu(event.globalPos())

    def _open_menu_below(self) -> None:
        self._open_menu(self._more.mapToGlobal(self._more.rect().bottomLeft()))

    def _open_menu(self, place: QPoint) -> None:
        menu = self._menu()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.popup(place)

    def _menu(self) -> Menu:
        menu = Menu(self)
        menu.add("Rename", Drawing.PENCIL, self.rename.emit)
        if not self._is_model:
            menu.add("Joints", Drawing.SLIDERS, self.edit_joints.emit)
        menu.add("Remove", Drawing.TRASH, self.remove.emit, danger=True)
        return menu
