"""Settings: the version, the licences, who to thank, and the welcome screens again."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QShowEvent
from PySide6.QtWidgets import QGridLayout, QWidget

from characteranimator.app.characters import CharacterLibrary
from characteranimator.app.credits import credits_text
from characteranimator.app.settings_about import open_source_parts
from characteranimator.version import app_version
from characteranimator.window.icons import Drawing
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.settings_parts import card, fill_page, setting_line
from characteranimator.window.widgets import button, column, empty, row, text


class AboutSection(QWidget):
    def __init__(self, characters: CharacterLibrary, run_first_start: Callable[[], object]):
        super().__init__()
        self._characters = characters
        self._thanks = column()
        fill_page(
            self,
            card(
                f"CharacterAnimator {app_version()}",
                "Free and open source, MIT licence. It works offline.",
                setting_line(
                    "Welcome screens",
                    "Check this PC and set the app up once more. Nothing you made is lost.",
                    button("Run the first start again", run_first_start),
                ),
            ),
            card(
                "Who made your characters",
                "Many characters may only be used when you thank their maker. Paste the line in "
                "your video's description.",
                self._thanks,
            ),
            card(
                "Built with",
                "Each part keeps its own licence. FFmpeg, Rhubarb, the voice engine and the models "
                "are not part of this app and have their own licences too.",
                _licence_table(),
            ),
        )
        self._snackbar = Snackbar(self)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._show_thanks()

    def _show_thanks(self) -> None:
        empty(self._thanks)
        lines = [credits_text(character.credits) for character in self._characters.all()]
        for line in filter(None, lines):
            self._thanks.addWidget(self._thanks_row(line))
        if not any(lines):
            self._thanks.addWidget(text("None of your characters names a maker.", "muted"))

    def _thanks_row(self, line: str) -> QWidget:
        result = QWidget()
        copy = button("Copy", lambda: self._copy(line), drawing=Drawing.COPY)
        result.setLayout(row(text(line, wrap=True), copy, gap=16))
        result.layout().setStretch(0, 1)
        return result

    def _copy(self, line: str) -> None:
        QGuiApplication.clipboard().setText(line)
        self._snackbar.say("Copied")


def _licence_table() -> QGridLayout:
    """One line for each part: its name, its version and its licence."""
    table = QGridLayout()
    table.setHorizontalSpacing(24)
    table.setVerticalSpacing(12)
    table.setColumnStretch(2, 1)
    for line, part in enumerate(open_source_parts()):
        licence = part.licence.replace(" OR ", " or ").replace(" AND ", " and ")
        cells = (
            text(part.name, "name"),
            text(part.version, "muted"),
            text(licence, "muted", wrap=True),
        )
        for place, cell in enumerate(cells):
            table.addWidget(cell, line, place, Qt.AlignmentFlag.AlignTop)
    return table
