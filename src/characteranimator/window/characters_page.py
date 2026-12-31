"""The Characters screen: the collection, each one's default voice, and adding someone new."""

from collections.abc import Callable
from pathlib import Path

from PIL import Image
from PySide6.QtGui import QImage, QShowEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from characteranimator.app.character_choice import CharacterChoice
from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.portraits import Portraits
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_use import VoiceUse
from characteranimator.window.background import Background
from characteranimator.window.character_adding import AddCharacterDialog, choose_character
from characteranimator.window.character_check_view import CharacterCheckView, NewCharacter
from characteranimator.window.character_list import CharacterList
from characteranimator.window.guide_dialog import show_character_guide
from characteranimator.window.material import dialogs
from characteranimator.window.material.chips import Banner
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.snackbar import Snackbar
from characteranimator.window.puppet_screen import PuppetScreen
from characteranimator.window.restore_dialog import RestoreDialog
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import error_words
from characteranimator.window.working_view import WorkingView

MARGIN = 24


class CharactersPage(QWidget):
    def __init__(
        self,
        library: CharacterLibrary,
        choice: CharacterChoice,
        voices: VoiceLibrary,
        voice_use: VoiceUse,
        portraits: Portraits,
        draw: Callable[[Path], Image.Image],
        background: Background,
        puppets: PuppetScreen,
    ):
        super().__init__()
        self.setProperty("role", "page")
        self._library = library
        self._choice = choice
        self._portraits = portraits
        self._draw = draw
        self._background = background
        self._check_number = 0  # the result of any earlier check is not wanted any more
        self._error = Banner("", Tone.BAD)
        self._error.hide()
        self._list = self._character_list(voices, voice_use)
        self._working = WorkingView()
        self._working.cancelled.connect(self._cancel_check)
        self._check = CharacterCheckView()
        self._check.another.connect(self._browse)
        self._check.cancelled.connect(self._show_list)
        self._check.accepted.connect(self._add)
        self._puppets = puppets
        self._puppets.finished.connect(self._show_list)
        self._puppets.closed.connect(self._show_list)
        self._views = PageStack()
        for view in (self._list, self._working, self._check, self._puppets):
            self._views.addWidget(view)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(16)
        layout.addWidget(self._error)
        layout.addWidget(self._views, 1)
        self._snackbar = Snackbar(self)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        characters = self._library.all()
        self._list.show_characters(characters, self._choice.videos_by_character())
        for character in characters:
            self._draw_portrait(character)

    def check_file(self, file: Path) -> None:
        """Look at a .glb file, then show what it can do."""
        self._check_number += 1
        number, before = self._check_number, self._views.currentWidget()

        def show(new: NewCharacter) -> None:
            if number == self._check_number:
                self._check.show_character(new)
                self._views.show_page(self._check)

        def fail(error: Exception) -> None:
            if number == self._check_number:
                self._views.show_page(before)
                self._show_error(error)

        self._work(f"Checking {file.name}…", can_cancel=True)
        self._background.run(lambda: self._examine(file), show, fail)

    def _character_list(self, voices: VoiceLibrary, voice_use: VoiceUse) -> CharacterList:
        result = CharacterList(voices, voice_use.characters_with)
        result.add.connect(self._add_someone)
        result.browse.connect(self._browse)
        result.dropped.connect(self.check_file)
        result.make_puppet.connect(self.make_puppet)
        result.guide.connect(lambda: show_character_guide(self))
        result.deleted.connect(self._show_deleted)
        result.voice_picked.connect(self._choose_voice)
        result.rename.connect(self._rename)
        result.remove.connect(self._remove)
        result.edit_joints.connect(self._edit_joints)
        return result

    def _draw_portrait(self, character: Character) -> None:
        fit = self._list.card(character.id).portrait.fitter()
        self._background.run(
            lambda: fit(QImage(str(self._portraits.of(character)))),
            lambda picture: self._list.show_portrait(character.id, picture),
            lambda _error: self._list.show_portrait(character.id, None),
        )

    def _add_someone(self) -> None:
        dialog = AddCharacterDialog(self, self.check_file, self._browse, self.make_puppet)
        dialog.exec()
        dialog.deleteLater()
        dialog.go_on()

    def _browse(self) -> None:
        if chosen := choose_character(self):
            self.check_file(chosen)

    def _examine(self, file: Path) -> NewCharacter:
        findings = self._library.check_model(file)
        usable = all(finding.level != "error" for finding in findings)
        return NewCharacter(file, findings, self._draw(file) if usable else None)

    def _cancel_check(self) -> None:
        self._check_number += 1
        self._show_list()

    def _show_list(self) -> None:
        self._error.hide()
        self.refresh()
        self._views.show_page(self._list)

    def _work(self, words: str, can_cancel: bool) -> None:
        self._error.hide()
        self._working.show_work(words, can_cancel)
        self._views.show_page(self._working)

    def _add(self, file: Path, name: str) -> None:
        def added(character: Character) -> None:
            self._show_list()
            self._snackbar.say(f"{character.name} was added")

        def fail(error: Exception) -> None:
            self._views.show_page(self._check)
            self._show_error(error)

        self._work(f"Adding {name}…", can_cancel=False)
        self._background.run(lambda: self._library.add_model(file, name), added, fail)

    def _choose_voice(self, character: Character, voice: str | None) -> None:
        self._change(lambda: self._library.choose_voice(character.id, voice))

    def _rename(self, character: Character) -> None:
        name = dialogs.ask_text(self, "Rename", "New name", "Rename", character.name)
        if name is not None:
            self._change(lambda: self._library.rename(character.id, name))

    def _remove(self, character: Character) -> None:
        using = self._choice.videos_using(character.id)
        effect = f"Videos that use it: {', '.join(using)}.\n\n" if using else ""
        words = f"{effect}Its files are kept in the .trash folder."
        if not dialogs.ask(self, f"Remove {character.name}?", words, "Remove", danger=True):
            return
        was_current = self._choice.current == character.id
        places: list[Path] = []
        if self._change(lambda: places.append(self._choice.remove(character.id))):
            self._snackbar.say(
                f"{character.name} was removed",
                "Undo",
                lambda: self._change(lambda: self._put_back(places[0].name, was_current)),
            )

    def _put_back(self, deleted_id: str, use: bool) -> None:
        before = {character.id for character in self._library.all()}
        self._library.restore(deleted_id)
        if use:
            back = next(each.id for each in self._library.all() if each.id not in before)
            self._choice.use(back)

    def make_puppet(self) -> None:
        """Open the screen that makes a 2D puppet from pictures."""
        self._error.hide()
        self._puppets.start_new()
        self._views.show_page(self._puppets)

    def _edit_joints(self, character: Character) -> None:
        self._error.hide()
        try:
            self._choice.refuse_while_in_use(character.id)
            self._puppets.open_character(character.id)
        except AppError as error:
            self._show_error(error)
        else:
            self._views.show_page(self._puppets)

    def _show_deleted(self) -> None:
        library = self._library
        RestoreDialog("Deleted characters", library.deleted, library.restore, self).exec()
        self.refresh()

    def _change(self, change: Callable[[], object]) -> bool:
        """Do it and show the result. False when it was not possible."""
        self._error.hide()
        try:
            change()
        except AppError as error:
            self._show_error(error)
            return False
        finally:
            self.refresh()
        return True

    def _show_error(self, error: Exception) -> None:
        self._error.show_words(error_words(error), Tone.BAD)
        self._error.show()
