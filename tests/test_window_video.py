"""One open video: writing, choosing a style and making it, without the slow real steps."""

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from characteranimator.ai_folder import AiFolder
from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.characters import CharacterKind, CharacterLibrary
from characteranimator.app.errors import AppError
from characteranimator.app.job_events import (
    Job,
    JobFailed,
    JobFinished,
    JobNeedsApproval,
    JobRequest,
    StageFinished,
    StageProgress,
    StageStarted,
)
from characteranimator.app.line_voices import SPEAKING_STEP
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.stage_status import StageState, StageStatus
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.video_needs import Need, Step, VideoNeeds
from characteranimator.app.videos import VideoLibrary
from characteranimator.app.voice_keeping import UsualVoice, VideoVoice
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.config import CameraPlace
from characteranimator.core.manifest import load_manifest
from characteranimator.performance.tags import OWN_GROUP, camera_tags, own_tags
from characteranimator.pipeline import MANIFESTS
from characteranimator.window import script_tab
from characteranimator.window.camera_bar import CameraBar
from characteranimator.window.character_tab import CharacterTab
from characteranimator.window.corner_picker import PLACES
from characteranimator.window.job_bar import JobEvents
from characteranimator.window.make_tab import MakeTab
from characteranimator.window.material import dialogs
from characteranimator.window.material.motion import Motion
from characteranimator.window.models_work import ModelWork
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.settings_defaults import DefaultsSection
from characteranimator.window.settings_parts import SettingsSaver
from characteranimator.window.steps import DRAWINGS, STEPS
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.tag_card import TagCard
from characteranimator.window.voice_preset_card import VoicePresetCard
from characteranimator.window.voice_tab import VoiceTab
from fake_ai_folder import install_engine, install_model
from fake_downloads import FakeDownloads


class Now:
    """Does background work at once."""

    def run(self, work, then, _failed):
        then(work())


class FakeJobs:
    current, waiting = None, ()

    def __init__(self):
        self.asked, self.stopped = [], []

    def submit(self, request):
        self.asked.append(request)
        return Job(1, request)

    def stop(self, job):
        self.stopped.append(job)


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def world(tmp_path):
    stages = []
    videos = VideoLibrary(tmp_path / "videos", lambda _: stages)
    videos.create("clip")
    settings = SettingsStore(tmp_path / "config.yaml")
    library = CharacterLibrary(tmp_path / "puppets", {CharacterKind.MODEL: lambda _: []})
    glb = tmp_path / "ada.glb"
    glb.write_bytes(b"glTF")
    library.add_model(glb)
    choices = VideoChoices(videos, settings)
    needs = VideoNeeds(videos, choices, library, lambda: AiFolder(tmp_path / "ai"))
    return SimpleNamespace(
        videos=videos,
        choices=choices,
        library=library,
        stages=stages,
        settings=settings,
        needs=needs,
    )


def test_the_script_is_saved_with_the_tag_that_was_clicked(world):
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    tab._insert("smug")
    tab._editor.insertPlainText("Hello there.")
    tab.save()
    assert world.videos.script("clip") == "[smug] Hello there."
    assert tab._count.text() == "2 words"


def wait_until_saved(world, words):
    end = time.monotonic() + 5
    while world.videos.script("clip") != words and time.monotonic() < end:
        QTest.qWait(5)


def test_the_script_is_saved_by_itself_when_the_typing_stops(world, monkeypatch):
    monkeypatch.setattr(script_tab, "SAVE_AFTER_MS", 1)
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    tab._editor.insertPlainText("My own words.")
    wait_until_saved(world, "My own words.")
    assert world.videos.script("clip") == "My own words."


def test_words_heard_in_a_recording_never_replace_a_script(world, tmp_path, monkeypatch):
    monkeypatch.setattr(script_tab, "SAVE_AFTER_MS", 1)
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    tab._editor.insertPlainText("My own words.")
    wait_until_saved(world, "My own words.")
    sound = record(tmp_path / "me.wav", 1)
    folder = world.videos.set_recording("clip", sound).parent
    (folder / "transcript.txt").write_text("Something else.\n", encoding="utf-8")
    tab.refresh()
    assert tab._editor.toPlainText() == world.videos.script("clip") == "My own words."


def test_a_script_that_could_not_be_saved_is_kept_and_tried_again(world, monkeypatch):
    monkeypatch.setattr(script_tab, "SAVE_AFTER_MS", 1)
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    save, refusals = world.videos.save_script, [AppError("The disk is full")]

    def full_at_first(*what):
        if refusals:
            raise refusals.pop()
        save(*what)

    monkeypatch.setattr(world.videos, "save_script", full_at_first)
    tab._editor.insertPlainText("My own words.")
    tab.save()
    assert "The disk is full" in tab._note.words
    tab.refresh()
    assert tab._editor.toPlainText() == "My own words."
    QTest.qWait(50)
    assert world.videos.script("clip") == "My own words."


def test_pressing_a_card_puts_its_tag_into_the_script(world):
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    card = next(c for c in tab.findChildren(TagCard) if c.tag.name == "half a shrug")
    card.click()
    assert tab._editor.toPlainText() == "[half a shrug] "


def test_the_animations_of_the_character_can_be_used_as_tags(world):
    own = ["big bow", "wave"]
    tab = ScriptTab(world.videos, lambda _video: own_tags(own))
    tab.open_video("clip")
    shelf = tab._tags._shelves["move"]
    assert shelf.group_names[0] == OWN_GROUP
    [bow, wave] = shelf._more[1].shown
    bow.click()
    assert tab._editor.toPlainText() == "[big bow] "
    assert tab._note.isHidden()
    assert bow.grab().toImage() != wave.grab().toImage()  # it has a picture and its name
    del own[0]
    tab._offer_extra_tags()  # another character was chosen
    assert [card.tag.name for card in shelf._more[1].shown] == ["wave"]
    assert "Line 1: [big bow]" in tab._note.words


def test_an_unknown_tag_is_pointed_out_with_its_line(world):
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    tab._editor.setPlainText("Fine.\n[smirky] Not fine.")
    assert "Line 2: [smirky]" in tab._note.words
    tab._editor.setPlainText("Fine.")
    assert tab._note.isHidden()


@pytest.fixture
def heard(world, tmp_path):
    """The words of `clip`, heard in its recording; the second one is unsure."""
    sound = record(tmp_path / "me.wav", 1)
    folder = world.videos.set_recording("clip", sound).parent
    (folder / "transcript.txt").write_text("Respect your patients.\n", encoding="utf-8")
    rows = [("Respect", 0.9), ("your", 0.9), ("patients.", 0.3)]
    words = [{"word": word, "certainty": certainty} for word, certainty in rows]
    (folder / "words.json").write_text(json.dumps(words), encoding="utf-8")
    tab = ScriptTab(world.videos, lambda _video: ())
    tab.open_video("clip")
    return SimpleNamespace(tab=tab, videos=world.videos)


def retype(tab, old, new):
    place = tab._editor.document().find(old)
    place.insertText(new)


def test_heard_words_are_shown_but_only_corrections_become_a_script(heard):
    tab, videos = heard.tab, heard.videos
    assert "heard in your recording" in tab._source.text()
    assert tab._check.words == "Check these words: patients"
    tab.save()
    assert videos.script("clip") == ""
    retype(tab, "patients", "patience")
    assert tab._check.isHidden()
    tab.save()
    assert videos.script("clip") == "Respect your patience.\n"
    assert videos.recording("clip") is not None
    assert "Your recording is still the voice" in tab._source.text()
    retype(tab, "patience", "patients")
    tab.save()
    assert videos.script("clip") == ""


def test_the_heard_words_can_be_brought_back(heard):
    retype(heard.tab, "patients", "patience")
    heard.tab.save()
    assert not heard.tab._back.isHidden()
    heard.tab._back.click()
    assert heard.tab._editor.toPlainText() == "Respect your patients.\n"
    assert heard.videos.script("clip") == ""
    assert heard.videos.recording("clip") is not None


def test_the_tab_notices_a_recording_removed_elsewhere(heard):
    heard.videos.remove_recording("clip")
    heard.tab.refresh()
    assert heard.tab._editor.toPlainText() == ""
    assert "This is your script" in heard.tab._source.text()


def test_saving_does_not_trip_over_a_video_deleted_since(heard):
    heard.videos.create("other")
    heard.videos.remove("clip")
    heard.tab.save()
    heard.tab.open_video("other")


@pytest.fixture
def style(world):
    tab = StyleTab(world.choices, world.library, CameraLibrary(world.settings))
    tab.open_video("clip")
    return tab


@pytest.mark.parametrize("place", PLACES)
def test_ticking_a_corner_unticks_the_others_and_is_saved(world, style, place):
    boxes = style._look._corner._boxes
    for other in PLACES:
        boxes[other].click()
    boxes[place].click()
    assert [name for name, box in boxes.items() if box.isChecked()] == [place]
    performance = world.choices.settings("clip").performance
    assert (performance.corner, performance.body) == (place, "torso")


def test_only_the_choices_that_matter_are_shown(style):
    look = style._look
    always = {"view", "background", "corner", "take"}
    assert look.shown_cards == always | {"walking", "export"}
    assert style._walk_in_fold.isHidden()
    look._background.picked.emit("green")
    assert look.shown_cards == always | {"walking"}
    assert not style._walk_in_fold.isHidden()
    look._view._bodies._cards["torso"].pressed.emit()
    assert look.shown_cards == always


def test_one_body_card_is_chosen_and_says_so(world, style):
    cards = style._look._view._bodies._cards
    QTest.keyClick(cards["torso"], Qt.Key.Key_Space)
    assert world.choices.settings("clip").performance.body == "torso"
    assert [name for name, card in cards.items() if card.is_chosen] == ["torso"]
    assert cards["torso"].accessibleDescription().endswith("Chosen.")
    assert not cards["full"].accessibleDescription().endswith("Chosen.")


@pytest.mark.parametrize(("before", "after"), [(0, 35), (-10, -35), (50, 50), (-50, -50)])
def test_looking_at_the_screen_puts_the_camera_beside_it(world, style, before, after):
    world.choices.change("clip", "performance.camera_angle", before)
    style.open_video("clip")
    style._look._view._looks.picked.emit("screen")
    performance = world.choices.settings("clip").performance
    assert (performance.looks_at, performance.camera_angle) == ("screen", after)


def test_the_camera_is_saved_when_its_slider_is_let_go(world, style):
    view = style._look._view
    slider = view._sliders["camera_zoom"]
    before = view._plan.camera_place
    slider.setSliderDown(True)
    slider.setSliderPosition(140)
    assert view._plan.camera_place != before
    assert world.choices.settings("clip").performance.camera_zoom == 1
    slider.setSliderDown(False)
    assert world.choices.settings("clip").performance.camera_zoom == 1.4


def test_the_drawing_has_the_characters_left_at_the_right(style):
    view = style._look._view
    middle = view._plan.width() / 2
    view._sliders["camera_angle"].setValue(40)
    assert view._plan.camera_place.x() > middle
    assert view._words["camera_angle"][0].text() == "40° to its left"
    view._sliders["camera_angle"].setValue(-40)
    assert view._plan.camera_place.x() < middle


def places_while_folding(look, page):
    """Every place and size that the cards down to the clicked one take."""
    page.resize(900, 800)
    page.show()
    QTest.qWait(500)
    cards = [look._folds[name] for name in ("view", "background")]
    changes = []

    class Watch(QObject):
        def eventFilter(self, card, event):
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
                changes.append(card.geometry())
            return False

    watch = Watch()
    for card in cards:
        card.installEventFilter(watch)
    for name in ("green", "transparent"):
        look._background._segments[name].click()
        QTest.qWait(450)
    page.close()
    assert look._folds["export"].height() > 100
    return changes


def test_choosing_a_background_never_shakes_the_page(world, style, monkeypatch):
    monkeypatch.setattr(Motion, "is_on", True)
    assert not places_while_folding(style._look, style)
    defaults = DefaultsSection(world.settings, SettingsSaver(world.settings), world.library)
    assert not places_while_folding(defaults._look, defaults)


def test_a_ready_camera_is_one_press_away(world, style):
    bar = style._look._view._cameras
    bar._places.chips["right"].click()
    assert world.choices.settings("clip").performance.camera_angle == -35
    assert bar._places.chips["right"].isChecked()
    assert "[camera right]" in bar._how_to.text()


def test_a_saved_camera_becomes_a_tag_with_its_own_picture(world, style, monkeypatch):
    world.choices.change("clip", "performance.camera_angle", 50)
    style.open_video("clip")
    bar = style._look._view._cameras
    monkeypatch.setattr(dialogs, "ask_text", lambda *_words: "My  Desk")
    bar._save_chip.click()
    cameras = CameraLibrary(world.settings)
    assert cameras.saved["my desk"].camera_angle == 50
    assert list(bar._places.chips) == ["center", "left", "right", "my desk"]
    assert bar._places.chips["my desk"].isChecked() and not bar._save_chip.isEnabled()
    tab = ScriptTab(world.videos, lambda _video: camera_tags(cameras.all))
    tab.open_video("clip")
    cards = {card.tag.name: card for card in tab._tags._shelves["move"]._more[0].shown}
    assert list(cards) == ["camera center", "camera left", "camera right", "camera my desk"]
    cards["camera my desk"].click()
    assert tab._editor.toPlainText() == "[camera my desk] "
    assert tab._note.isHidden()
    monkeypatch.setattr(dialogs, "ask", lambda *_words, **_options: True)
    bar._places.chips["my desk"].cross.click()
    assert "my desk" not in bar._places.chips
    assert bar._save_chip.isEnabled()
    tab._offer_extra_tags()
    assert "[camera my desk]" in tab._note.words


def test_camera_chips_go_on_in_the_next_line_and_never_overlap(world):
    cameras = CameraLibrary(world.settings)
    for number in range(5):
        cameras.save(f"place {number}", CameraPlace(camera_angle=number + 1))
    bar = CameraBar(cameras)
    bar.resize(300, bar.heightForWidth(300))
    bar.show()
    places = [chip.geometry() for chip in (*bar._places.chips.values(), bar._save_chip)]
    assert max(place.right() for place in places) < 300 and places[-1].top() > places[0].top()
    assert not any(a.intersects(b) for a in places for b in places if a is not b)
    assert bar._places.height() > places[-1].bottom()
    bar.close()


@pytest.mark.parametrize("name", ["left", "a.b", "", "x" * 25])
def test_a_camera_needs_a_name_of_its_own_that_a_tag_can_hold(world, name):
    with pytest.raises(AppError):
        CameraLibrary(world.settings).save(name, CameraPlace())


@pytest.fixture
def people(world):
    portraits = SimpleNamespace(of=lambda _character: None)
    tab = CharacterTab(world.videos, world.choices, world.library, world.settings, portraits, Now())
    tab.open_video("clip")
    return tab


def test_a_character_is_chosen_by_its_picture(world, people):
    picker = people._picker
    assert picker.notice == "No character is chosen yet. Choose one."
    picker._cards._cards["ada"].pressed.emit()
    assert world.choices.character("clip") == "ada"
    assert picker.notice == ""
    world.videos.choose_character("clip", "bob")
    people.open_video("clip")
    assert picker.notice == "bob is missing. Choose another character."


def test_the_first_character_is_added_in_the_video(world, people, tmp_path):
    world.library.remove("ada")
    people.open_video("clip")
    assert people._choosing.isHidden() and not people._adding.isHidden()
    glb = tmp_path / "eve.glb"
    glb.write_bytes(b"glTF")
    people._add.add(glb)
    assert world.choices.character("clip") == world.settings.value("puppet") == "eve"
    assert people._adding.isHidden() and not people._choosing.isHidden()


def test_a_puppet_only_has_a_background_and_an_end(world, style, tmp_path):
    folder = tmp_path / "puppets" / "paper"
    folder.mkdir()
    (folder / "rig.json").write_text("{}", encoding="utf-8")
    world.videos.choose_character("clip", "paper")
    style.open_video("clip")
    look = style._look
    assert look.shown_cards == {"background", "export"}
    assert not look._puppet_note.isHidden()
    look._background.picked.emit("blue")
    assert look.shown_cards == {"background"}


def test_walking_and_the_end_are_saved(world, style):
    style._roam.setValue(15)
    style._roam.sliderReleased.emit()
    style._look._export._buttons["video"].click()
    settings = world.choices.settings("clip")
    assert (settings.performance.roam, settings.export.mode) == (1.5, "video")


def test_choices_belong_to_one_video_only(world):
    world.videos.create("other")
    world.choices.change("clip", "performance.body", "torso")
    assert world.choices.settings("other").performance.body == "full"


class FakeVoiceSettings(QWidget):
    changed = Signal()

    def look(self):
        pass


@pytest.fixture
def voice(world, tmp_path):
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    samples = tmp_path / "voices"
    preset = VoicePresetCard(world.choices, PresetLibrary(world.settings))
    tab = VoiceTab(world.videos, world.needs, keeper, FakeVoiceSettings(), samples, preset)
    tab.open_video("clip")
    return tab


def record(file, seconds):
    soundfile.write(file, np.zeros(round(seconds * 8000)), 8000)
    return file


def test_a_recording_can_be_added_and_removed(voice, tmp_path):
    assert voice.source is None
    assert voice._recorded.isHidden() and voice._made.isHidden()
    voice._sources.picked.emit("recording")
    assert not voice._recorded.isHidden()
    voice._drop.dropped.emit(record(tmp_path / "me.wav", 1))
    assert voice._recording._name.text() == "recording.wav"
    assert (voice.source, voice._drop.isHidden()) == ("recording", True)
    voice._recording._remove.click()
    assert (voice.source, voice._recording.isHidden()) == ("recording", True)
    voice._use(tmp_path / "me.txt")
    assert "cannot be used" in voice._message.words


def test_reading_the_script_takes_the_recording_out_when_agreed(
    world, voice, tmp_path, monkeypatch
):
    voice._use(record(tmp_path / "me.wav", 1))
    monkeypatch.setattr(dialogs, "ask", lambda *_, **__: False)
    voice._sources.picked.emit("script")
    assert voice.source == "recording" and world.videos.recording("clip")
    monkeypatch.setattr(dialogs, "ask", lambda *_, **__: True)
    voice._sources.picked.emit("script")
    assert voice.source == "script" and world.videos.recording("clip") is None
    assert not voice._made.isHidden()


def test_a_short_recording_can_become_the_voice_of_a_long_script(world, voice, tmp_path):
    world.videos.save_script("clip", "word " * 300)
    voice._use(record(tmp_path / "me.wav", 10))
    assert "10 seconds long, but the script takes about 2 minutes" in voice._too_short.words
    assert [need.step for need in world.needs.of("clip")] == [Step.CHARACTER, Step.VOICE]
    voice._copy.click()
    assert world.videos.recording("clip") is None
    sample = world.choices.settings("clip").voice.sample
    assert Path(sample) == tmp_path / "voices" / "clip.wav" and Path(sample).is_file()
    assert world.settings.effective().voice.sample == sample  # the first voice is the usual one
    assert voice.source == "script"


def test_the_voice_preset_belongs_to_one_video(world, voice):
    assert voice._sound.isHidden()
    voice._sources.picked.emit("script")
    assert not voice._sound.isHidden()
    voice._preset._list.picked.emit("giant")
    assert world.choices.settings("clip").sound.preset == "giant"
    assert world.settings.effective().sound.preset is None
    voice._preset._list.picked.emit("normal")
    assert world.choices.settings("clip").sound.preset is None


def test_a_removed_voice_preset_is_told_until_another_is_picked(world, voice):
    world.choices.change("clip", "sound.preset", "own 9")
    voice.open_video("clip")
    assert "no longer there" in voice._preset._message.words
    voice._preset._list.picked.emit("robot")
    assert voice._preset._message.isHidden()


def test_a_voice_chosen_in_a_video_leaves_the_usual_one_alone(world):
    world.settings.change("voice", {"sample": "mine.wav"})
    keeper = VideoVoice(world.choices, UsualVoice(world.settings))
    keeper.video = "clip"
    keeper.write({"sample": "other.wav"})
    assert keeper.read().sample == "other.wav"
    assert world.settings.effective().voice.sample == "mine.wav"


def test_every_need_is_named_until_the_video_can_be_made(world, tmp_path):
    def needed():
        return [need.step for need in world.needs.of("clip")]

    assert needed() == [Step.CHARACTER, Step.VOICE, Step.SCRIPT]
    world.videos.choose_character("clip", "ada")
    world.videos.save_script("clip", "Hello there.")
    assert needed() == [Step.VOICE]
    world.settings.change("voice", {"sample": str(record(tmp_path / "me.wav", 5))})
    assert world.needs.of("clip")[0].words == "The voice engine is not downloaded yet."
    install_model(install_engine(tmp_path / "ai"))
    assert needed() == []
    world.settings.change("voice", {"sample": str(tmp_path / "gone.wav")})
    assert "was not found" in world.needs.of("clip")[0].words


@pytest.fixture
def make(world):
    world.stages += [StageStatus(name, StageState.WAITING) for name in ("voice", "acting", "film")]
    jobs, events = FakeJobs(), JobEvents()
    needed = []
    needs = NeedsCard(lambda _video: needed, ModelWork(FakeDownloads(is_complete=True), Now()))
    tab = MakeTab(world.videos, jobs, events, Now(), needs)
    tab.open_video("clip")
    return SimpleNamespace(needed=needed, tab=tab, jobs=jobs, events=events, stages=world.stages)


def test_a_job_can_be_started_followed_and_stopped(make):
    make.tab._make.click()
    job = Job(1, JobRequest("clip"))
    assert make.jobs.asked == [job.request]
    make.events.happened.emit(StageProgress(job, "film", 0.4))
    film = make.tab._steps.lines["film"]
    assert (film.bar.fraction, film.chip.words) == (0.4, "Running, 40%")
    make.tab._stop.click()
    assert make.jobs.stopped == [job]


def test_what_is_missing_is_listed_with_the_way_to_it(make):
    make.needed.append(Need(Step.VOICE, "Choose a voice."))
    make.tab.open_video("clip")
    assert make.tab._needs.words == ["Choose a voice."]
    assert not make.tab._make.isEnabled()
    asked = []
    make.tab._needs.step_wanted.connect(asked.append)
    go = next(each for each in make.tab._needs.findChildren(QPushButton) if "Go to" in each.text())
    go.click()
    assert asked == [Step.VOICE]
    make.needed.clear()
    make.tab.open_video("clip")
    assert make.tab._needs.isHidden() and make.tab._make.isEnabled()


def test_news_about_another_video_is_ignored(make):
    make.events.happened.emit(JobFinished(Job(2, JobRequest("other")), None))
    assert make.tab._message.isHidden()


def test_a_failure_shows_what_to_do_and_offers_to_try_again(make):
    make.tab._make.click()
    make.events.happened.emit(JobFailed(Job(1, JobRequest("clip")), "No model", "Choose one"))
    assert make.tab._message.words == "No model. Choose one"
    assert make.tab._details.is_open
    assert not make.tab._make.isHidden()


def test_a_finished_video_starts_again_from_the_first_step(make):
    make.stages[:] = [StageStatus(name, StageState.DONE) for name in ("voice", "film")]
    make.tab.open_video("clip")
    assert make.tab._make.text() == "Make it again"
    make.tab._make.click()
    assert make.jobs.asked == [JobRequest("clip", from_stage="voice")]


def test_waiting_for_approval_ends_the_job(make):
    make.tab._make.click()
    make.events.happened.emit(JobNeedsApproval(Job(1, JobRequest("clip")), "acting"))
    assert make.tab._message.words == "Acting waits for approval"
    assert not make.tab._make.isHidden()


def test_a_step_that_runs_stays_so_when_the_others_are_read_again(make):
    job = Job(1, JobRequest("clip"))
    make.events.happened.emit(StageStarted(job, "acting"))
    make.stages[0] = StageStatus("voice", StageState.DONE)
    make.tab._refresh()
    lines = make.tab._steps.lines
    assert (lines["voice"].chip.words, lines["acting"].chip.words) == ("Done", "Running")
    assert lines["acting"].bar.is_busy
    make.events.happened.emit(StageFinished(job, None))
    assert lines["acting"].chip.words == "Waiting"


def test_the_sentence_says_what_will_run(make, world):
    assert "script" in make.tab._words.text()
    world.videos.save_script("clip", "Hello.")
    make.tab.open_video("clip")
    assert make.tab._words.text().startswith("Voice, Acting and Filming run one after")
    make.stages[0] = StageStatus("voice", StageState.DONE)
    make.tab.open_video("clip")
    assert make.tab._words.text().startswith("Acting and Filming run now")


def test_the_finished_video_can_be_played(make, world):
    assert make.tab._finished.isHidden()
    (world.videos.folder("clip") / "video.mp4").touch()
    make.tab.open_video("clip")
    assert make.tab._finished._title.text() == "Your last finished video"
    make.stages[:] = [StageStatus("film", StageState.DONE)]
    make.tab.open_video("clip")
    assert make.tab._finished._title.text() == "Your video is ready"


def test_every_real_step_has_a_name_and_a_drawing():
    names = {stage.name for file in MANIFESTS.values() for stage in load_manifest(file).stages}
    assert names | {SPEAKING_STEP} == set(STEPS) == set(DRAWINGS)
