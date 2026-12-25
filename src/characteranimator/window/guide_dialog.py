"""Shows a guide from the docs folder inside the app."""

from pathlib import Path

from PySide6.QtGui import QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import QTextBrowser, QWidget

from characteranimator.app.files import read_text
from characteranimator.places import PROGRAM_ROOT
from characteranimator.window.material import scheme
from characteranimator.window.material.buttons import Look
from characteranimator.window.material.dialogs import Dialog
from characteranimator.window.material.scheme import Type
from characteranimator.window.material.scroll import GlidingBar
from characteranimator.window.widgets import button

CHARACTER_GUIDE = Path("docs") / "3D_CHARACTER_GUIDE.md"
WIDTH, HEIGHT = 840, 680
PLAIN = "QTextBrowser { background: transparent; border: 0; padding: 0; }"


def show_character_guide(parent: QWidget) -> None:
    dialog = GuideDialog("How to make your own character", PROGRAM_ROOT / CHARACTER_GUIDE, parent)
    dialog.exec()
    dialog.deleteLater()


class GuideDialog(Dialog):
    def __init__(self, title: str, guide: Path, parent: QWidget):
        super().__init__(title, parent)
        page = QTextBrowser()
        page.setStyleSheet(PLAIN)
        page.setVerticalScrollBar(GlidingBar())
        page.setOpenExternalLinks(True)
        page.setMarkdown(read_text(guide))
        _make_code_readable(page.document())
        self.content.addWidget(page, 1)
        close = button("Close", self.accept, Look.FILLED)
        close.setDefault(True)
        self.add_action(close)
        self.set_sheet_size(WIDTH, HEIGHT)


def _make_code_readable(document: QTextDocument) -> None:
    """File names and commands get the size of the words around them."""
    look = QTextCharFormat()
    look.setFontFamilies([scheme.CODE_FONT])
    look.setProperty(QTextCharFormat.Property.FontPixelSize, Type.BODY.pixels)
    places = []
    block = document.begin()
    while block.isValid():
        pieces = (piece.fragment() for piece in block)
        is_command = block.blockFormat().nonBreakableLines()
        places += [
            (piece.position(), piece.length())
            for piece in pieces
            if is_command or piece.charFormat().fontFixedPitch()
        ]
        block = block.next()
    cursor = QTextCursor(document)
    for start, length in places:
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        cursor.mergeCharFormat(look)
