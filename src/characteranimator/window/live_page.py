"""The Live screen: starts, stops and steers the live service, which goes on without this window."""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QWidget

from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import Character, CharacterLibrary
from characteranimator.app.portraits import Portraits
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.character_kind import CharacterKind
from characteranimator.config import LiveViewSettings, with_camera_choice
from characteranimator.service.client import LiveClient, LiveState
from characteranimator.service.together import Together
from characteranimator.window.add_here import AddHere
from characteranimator.window.background import Background
from characteranimator.window.character_picker import CharacterPicker
from characteranimator.window.folding import Notice
from characteranimator.window.live_camera import LiveCamera
from characteranimator.window.live_help import OutsideHelp, StreamHelp, stream_card
from characteranimator.window.live_hotkeys import LiveHotkeys
from characteranimator.window.live_looks import LiveLooks
from characteranimator.window.live_outputs import LiveOutputs
from characteranimator.window.live_preview import SIZE, LivePreview
from characteranimator.window.live_remote import LiveNews, LiveRemote
from characteranimator.window.live_state_card import LiveStateCard
from characteranimator.window.live_voice import LiveVoice
from characteranimator.window.material.card import Card
from characteranimator.window.material.page_stack import PageStack
from characteranimator.window.material.scroll import BAR_ROOM, ScrollArea
from characteranimator.window.material.tabs import Tabs
from characteranimator.window.settings_parts import SettingsSaver, card
from characteranimator.window.theme import Tone
from characteranimator.window.widgets import column, row

TABS = ["Control", "Streamlabs and OBS", "Start from outside"]
STREAM_TAB = 1
GAP = 8
OWN_CHOICE = "Only for Live. Your videos keep their own characters."


class LivePage(QWidget):
    hotkeys_wanted = Signal()  # the page where they are set

    def __init__(
        self,
        settings: SettingsStore,
        characters: CharacterLibrary,
        portraits: Portraits,
        presets: PresetLibrary,
        remote: LiveRemote,
        background: Background,
        together: Together,
        camera: LiveCamera,
        preview: LivePreview,
    ):
        super().__init__()
        self._settings, self._characters, self._remote = settings, characters, remote
        self._portraits, self._background = portraits, background
        self._people: list[Character] = []
        self._chosen: str | None = None  # the id of who is live, or will be
        self._news = LiveNews(None)
        self._shows_service: bool | None = None  # whose choices are shown; None: nobody's yet
        self._saver = SettingsSaver(settings)
        self._saver.refused.connect(self._show_refusal)
        self._refusal = Notice(Tone.BAD)
        self._top = LiveStateCard()
        self._add = AddHere(characters, background, puppets=False)
        self._picker = CharacterPicker()
        self._voice = LiveVoice(settings, self._saver, presets, background, remote.level)
        self._looks = LiveLooks(CameraLibrary(settings))
        self._stream = stream_card(together)
        self._outputs = LiveOutputs()
        self._hotkeys = LiveHotkeys()
        self._camera, self._preview = camera, preview
        self._pages = PageStack()
        for page in (self._control(), StreamHelp(together), OutsideHelp()):
            self._pages.addWidget(page)
        self._tabs = Tabs(TABS)
        self._tabs.picked.connect(self._show_tab)
        layout = column(self._top, self._tabs, self._pages, gap=12)
        layout.setStretch(2, 1)
        layout.setContentsMargins(24, 8, 24, 16)
        self.setLayout(layout)
        self._connect()

    @property
    def _is_running(self) -> bool:
        return self._news.state is not None

    @property
    def _name(self) -> str:
        """That of the chosen character; empty when there is none."""
        return next((one.name for one in self._people if one.id == self._chosen), "")

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not event.spontaneous():
            self._offer_characters()
            self._hotkeys.show_settings(self._settings.effective().hotkeys)
        self._remote.watch()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._remote.rest()

    def _control(self) -> QWidget:
        """The choices at the left; at the right what comes of them."""
        self._who = card("Who is live", OWN_CHOICE, self._picker)
        self._nobody = card("Who goes live?", "", self._add)
        choices = column(
            self._refusal,
            self._nobody,
            self._who,
            Card(column(self._voice)),
            self._camera,
            card("Body and camera", "", self._looks),
            self._stream,
            None,
            gap=12,
        )
        results = ScrollArea(column(self._preview, self._outputs, self._hotkeys, None, gap=12))
        results.setFixedWidth(SIZE + GAP + BAR_ROOM)
        layout = row(ScrollArea(choices), results, gap=GAP)
        layout.setStretch(0, 1)
        result = QWidget()
        result.setLayout(layout)
        return result

    def _connect(self) -> None:
        ask, ask_if_running = self._remote.ask, self._ask_if_running
        self._remote.changed.connect(self._show_news)
        self._top.start_wanted.connect(self._start)
        self._top.stop_wanted.connect(lambda: ask(lambda live: live.quit()))
        self._top.show_wanted.connect(lambda: ask(lambda live: live.show(True)))
        self._add.added.connect(self._use_new)
        self._picker.picked.connect(self._use_character)
        self._looks.changed.connect(self._change_view)
        self._looks.ground_wanted.connect(
            lambda name: ask_if_running(lambda live: live.set_ground(name))
        )
        self._voice.wanted.connect(
            lambda to, name: ask_if_running(lambda live: live.listen(to, name))
        )
        self._voice.preset_wanted.connect(
            lambda preset: ask_if_running(lambda live: live.use_preset(preset))
        )
        self._voice.mute_wanted.connect(lambda muted: ask_if_running(lambda live: live.mute(muted)))
        self._camera.watch_wanted.connect(
            lambda to, name: ask_if_running(lambda live: live.watch(to, name))
        )
        self._camera.follow_wanted.connect(
            lambda mirror, strength: ask_if_running(lambda live: live.follow_face(mirror, strength))
        )
        self._camera.straight_wanted.connect(lambda: ask(lambda live: live.look_straight()))
        self._camera.place_wanted.connect(
            lambda is_mine: self._change_view({"from_my_camera": is_mine})
        )
        self._outputs.help_wanted.connect(self._show_stream_help)
        self._hotkeys.page_wanted.connect(self.hotkeys_wanted)

    def _show_tab(self, index: int) -> None:
        self._pages.show_page(self._pages.widget(index))

    def _show_stream_help(self) -> None:
        self._tabs.choose(STREAM_TAB)
        self._show_tab(STREAM_TAB)

    def _offer_characters(self) -> None:
        """Who was chosen stays chosen; else the saved one, else the first."""
        self._people = [one for one in self._characters.all() if one.kind is CharacterKind.MODEL]
        known = [one.id for one in self._people]
        if self._chosen not in known:
            saved = self._settings.effective().character_for_live
            self._chosen = saved if saved in known else next(iter(known), None)
        self._picker.show_choice(self._people, self._chosen)
        self._nobody.setVisible(not known)
        self._who.setVisible(bool(known))

    def _use_character(self, character_id: str) -> None:
        self._chosen = character_id
        self._saver.change("live_character", character_id)
        self._offer_characters()
        self._top.show_news(self._news, self._name)
        self._ask_if_running(lambda live: live.use_character(character_id))

    def _use_new(self, character: Character) -> None:
        """The first one also becomes the character of new videos."""
        if not self._settings.effective().puppet:
            self._settings.change("puppet", character.id)
        self._use_character(character.id)
        self._background.run(
            lambda: self._portraits.of(character),
            lambda _file: self._offer_characters(),
            lambda _error: None,
        )

    def _start(self) -> None:
        who, ground = self._chosen, self._looks.ground
        self._let_choose(False)
        self._remote.ask(lambda live: _start_as(live, who, ground))

    def _let_choose(self, can_choose: bool) -> None:
        for part in (self._picker, self._looks):
            part.setEnabled(can_choose)

    def _change_view(self, changes: dict[str, object]) -> None:
        """Shown at once, and saved when nothing moves any more."""
        changes = with_camera_choice(changes)
        if "from_my_camera" in changes:
            self._camera.show_place(changes["from_my_camera"])
        if not self._looks.is_moving:
            self._looks.show_view(self._looks.view.model_copy(update=changes))
            for name, value in changes.items():
                self._saver.change(f"live_view.{name}", value)
        self._ask_if_running(lambda live: live.change_view(**changes))

    def _show_view(self, state: LiveState | None) -> None:
        """What the service uses, or while it does not run what it will start with."""
        if self._looks.is_moving:
            return
        if state is None or not state.view:
            if self._shows_service is not False:
                view = self._settings.effective().live_view
                self._looks.show_view(view)
                self._camera.show_place(view.from_my_camera)
                self._shows_service = False
            return
        self._shows_service = True
        view = LiveViewSettings.model_validate(state.view)
        self._looks.show_view(view)
        self._camera.show_place(view.from_my_camera)

    def _show_refusal(self, words: str) -> None:
        if words:
            self._refusal.say(words, Tone.BAD)
        else:
            self._refusal.leave()

    def _ask_if_running(self, wish: Callable[[LiveClient], object]) -> None:
        """While nothing runs, a choice only counts from the next start."""
        if self._is_running:
            self._remote.ask(wish)

    def _show_news(self, news: LiveNews) -> None:
        self._news, state = news, news.state
        self._let_choose(True)
        self._stream.setVisible(state is None)
        if state:
            self._show_character(state.character)
            self._looks.show_ground(state.ground)
        self._top.show_news(news, self._name)
        for part in (self._voice, self._camera, self._preview, self._outputs):
            part.show_state(state)
        self._show_view(state)

    def _show_character(self, character_id: str | None) -> None:
        """Nobody is on stage while the first one is loaded."""
        if character_id and character_id != self._chosen:
            self._chosen = character_id
            self._offer_characters()


def _start_as(live: LiveClient, who: str, ground: str) -> None:
    live.start(who)
    live.set_ground(ground)  # answered once the character is loaded, so state() knows it
    if live.state().character != who:
        live.use_character(who)
