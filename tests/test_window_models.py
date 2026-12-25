"""The Models part of the settings and the download step of the first start, with fake downloads."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtWidgets import QApplication, QFileDialog

from characteranimator.app.carry_over import Summary
from characteranimator.app.errors import AppError
from characteranimator.app.models_in_use import ModelsInUse
from characteranimator.app.settings_store import SettingsStore
from characteranimator.downloads.items import State
from characteranimator.window.first_start_before import EarlierCopy
from characteranimator.window.first_start_get import GetStep, place_for_models
from characteranimator.window.material import dialogs
from characteranimator.window.models_section import ModelsSection
from characteranimator.window.models_words import size_words
from characteranimator.window.models_work import ModelWork
from characteranimator.window.settings_parts import SettingsSaver
from characteranimator.window.theme import Tone
from fake_downloads import FakeDownloads


class Now:
    """Does background work at once."""

    def run(self, work, then, failed):
        try:
            result = work()
        except Exception as error:
            failed(error)
        else:
            then(result)


class FakeCarryOver:
    def __init__(self):
        self.brought = []
        self.characters = ("Ada",)

    def look(self, folder):
        nothing = {
            "characters_here": (),
            "videos_folder": None,
            "ai_folder": None,
            "programs": (),
            "settings": (),
            "settings_here": (),
            "left_out": (),
        }
        return Summary(folder=folder, characters=self.characters, **nothing)

    def bring(self, folder):
        self.brought.append(folder)
        return self.look(folder)


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def downloads():
    return FakeDownloads()


@pytest.fixture
def work(downloads):
    return ModelWork(downloads, Now())


@pytest.fixture
def section(work, tmp_path):
    """`section.busy` says whether a video is being made; `section.told` has every refusal."""
    state = SimpleNamespace(video=False)

    def refuse():
        if state.video:
            raise AppError("A video is being made")

    saver, told = SettingsSaver(SettingsStore(tmp_path / "config.yaml")), []
    saver.refused.connect(told.append)
    in_use = ModelsInUse(saver._settings, tmp_path)
    section = ModelsSection(work, saver, refuse, in_use)
    section.state, section.told, section.saver = state, told, saver
    work.refresh()
    return section


@pytest.fixture
def step(work, tmp_path):
    settings = SettingsStore(tmp_path / "config.yaml")
    step = GetStep(work, settings, EarlierCopy(FakeCarryOver(), Now()), tmp_path)
    step.settings = settings
    step.look()
    return step


@pytest.fixture
def questions(monkeypatch):
    """Every question is kept, and answered with `questions.answer`."""
    asked = SimpleNamespace(answer=True, words=[])

    def ask(_parent, title, words, *_rest, **_more):
        asked.words.append(f"{title} {words}")
        return asked.answer

    monkeypatch.setattr(dialogs, "ask", ask)
    return asked


def words_of(section, name):
    return list(section._cards[name].buttons)


def press(section, name, start):
    buttons = section._cards[name].buttons
    next(each for words, each in buttons.items() if words.startswith(start)).click()


def switch(step, name):
    step._lines[name]._switch.click()


def test_sizes_are_easy_to_read():
    sizes = [size_words(size) for size in (0, 10, 5 * 1024**2, 3 * 1024**3 // 2)]
    assert sizes == ["0 MB", "1 KB", "5 MB", "1.5 GB"]


def test_every_state_offers_what_fits_it(section, downloads, work):
    downloads.states |= {
        "ffmpeg": State.READY,
        "ears": State.INCOMPLETE,
        "engine": State.UPDATE,
    }
    work.refresh()
    assert words_of(section, "ffmpeg") == ["Check", "Delete…"]
    assert words_of(section, "ears") == ["Continue, up to 2.0 GB", "Check", "Delete…"]
    assert words_of(section, "engine") == ["Update, 3.0 GB", "Check", "Delete…"]
    assert words_of(section, "limited") == ["Download 8.0 GB"]


def test_a_download_names_what_comes_along_and_brings_it(section, downloads, work):
    changed = []
    work.files_changed.connect(lambda: changed.append(True))
    assert section._cards["voice"]._along.text() == "Also downloads: ENGINE."
    press(section, "voice", "Download 7.0 GB")
    assert downloads.asked == [("install", ("engine", "voice"))]
    assert words_of(section, "voice") == ["Check", "Delete…"]
    assert (work.ending.tone, changed) == (Tone.GOOD, [True])


def test_something_with_a_limit_must_be_agreed_to(section, downloads, questions):
    questions.answer = False
    press(section, "limited", "Download")
    assert "earn money" in questions.words[0]
    assert downloads.asked == []
    questions.answer = True
    press(section, "limited", "Download")
    assert downloads.asked == [("install", ("engine", "limited"))]


def test_deleting_asks_first_and_says_what_it_frees_and_breaks(section, downloads, work, questions):
    downloads.states |= {"engine": State.READY, "voice": State.READY}
    work.refresh()
    questions.answer = False
    press(section, "engine", "Delete")
    assert "6.0 GB" in questions.words[0] and "VOICE cannot be used" in questions.words[0]
    assert downloads.asked == []
    questions.answer = True
    press(section, "engine", "Delete")
    assert downloads.asked == [("delete", "engine")]


def test_nothing_is_changed_while_a_video_is_made(section, downloads, work, questions):
    downloads.states["engine"] = State.UPDATE
    work.refresh()
    section.state.video = True
    for name, start in (("ffmpeg", "Download"), ("engine", "Update"), ("engine", "Delete")):
        press(section, name, start)
        assert "A video is being made" in section.told[-1]
    assert (downloads.asked, questions.words) == ([], [])


def test_a_full_drive_is_refused_unless_the_download_was_begun(section, downloads, work):
    downloads.free = 1
    press(section, "ffmpeg", "Download")
    assert "not enough free space" in section.told[-1]
    downloads.states["ffmpeg"] = State.INCOMPLETE
    work.refresh()
    press(section, "ffmpeg", "Continue")
    assert downloads.asked == [("install", ("ffmpeg",))]


def test_a_stopped_download_can_be_continued(section, downloads, work):
    seen = []

    def stop():
        seen.append((work.is_working, work.can_stop, work.progress.item_id))
        work.stop()

    downloads.during = stop
    press(section, "ffmpeg", "Download")
    assert seen == [(True, True, "ffmpeg")]
    assert "continue later" in work.ending.words
    downloads.during = lambda: None
    press(section, "ffmpeg", "Continue")
    assert downloads.states["ffmpeg"] is State.READY


def test_a_problem_is_told_with_what_to_do(section, downloads, work):
    downloads.problem = AppError("The internet cannot be reached", "Try again later")
    press(section, "ffmpeg", "Download")
    assert work.ending.words == "The internet cannot be reached. Try again later."
    assert work.ending.tone is Tone.BAD
    assert not work.is_working


def test_only_one_thing_is_done_at_a_time(downloads, work):
    refused = []

    def ask_again():
        try:
            work.delete(downloads.statuses()[0].item)
        except AppError as error:
            refused.append(str(error))

    downloads.during = ask_again
    work.install([downloads.statuses()[0].item])
    assert refused == ["A download is still busy"]


def test_updates_are_found_on_request(section, downloads, work):
    downloads.states["engine"] = State.READY
    downloads.newer = {"engine"}
    section._updates.click()
    assert "newer version of ENGINE" in work.ending.words
    assert words_of(section, "engine")[0] == "Update, 3.0 GB"


def test_the_first_start_chooses_only_what_is_needed(step, downloads):
    assert step._get.text() == "Download 3.0 GB"
    assert "6.0 GB on the drive" in step._total.text()
    assert "1000.0 GB free" in step._space.text()
    assert downloads.asked == []
    step._get.click()
    assert downloads.asked == [("install", ("ffmpeg", "ears"))]
    assert step._title.text() == "Everything needed is here"
    done = []
    step.done.connect(lambda: done.append(True))
    assert step._get.text() == "Continue"
    step._get.click()
    assert done == [True]


def test_what_a_chosen_item_needs_comes_along(step):
    switch(step, "voice")
    engine = step._lines["engine"]._switch
    assert step._get.text() == "Download 10.0 GB"
    assert engine.isChecked() and not engine.isEnabled()
    switch(step, "voice")
    assert step._get.text() == "Download 3.0 GB"
    assert not engine.isChecked() and engine.isEnabled()


def test_a_limit_must_be_agreed_to_in_the_first_start(step, downloads, questions):
    downloads.states["limited"] = State.INCOMPLETE
    step.look()
    limited = step._lines["limited"]._switch
    assert not limited.isChecked()
    questions.answer = False
    switch(step, "limited")
    assert not limited.isChecked()
    questions.answer = True
    switch(step, "limited")
    assert limited.isChecked()
    assert len(questions.words) == 2


def test_a_drive_without_room_is_refused(step, downloads):
    downloads.free = 1
    step.look()
    assert not step._get.isEnabled()
    assert "not enough free space" in step._total.text()
    assert not step._later.isHidden() and step._later.isEnabled()


def test_another_drive_can_be_chosen_first(step, downloads, tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    (drive / "photos").mkdir(parents=True)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(drive))
    step._browse.click()
    assert step.settings.value("ai_folder") == str(drive / "AI Models")
    assert step._folder.text() == str(drive / "AI Models")
    assert downloads.asked == []


def test_a_folder_with_models_in_it_is_used_as_it_is(tmp_path):
    assert place_for_models(tmp_path, {"voice"}) == tmp_path
    (tmp_path / "voice").mkdir()
    (tmp_path / "other").mkdir()
    assert place_for_models(tmp_path, {"voice"}) == tmp_path


def test_an_earlier_copy_is_only_brought_when_agreed(step, tmp_path, monkeypatch, questions):
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(tmp_path / "old"))
    earlier, told = step._earlier, []
    step.brought.connect(lambda: told.append(True))
    questions.answer = False
    earlier._button.click()
    assert "Ada" in questions.words[0] and "Keep the old folder" in questions.words[0]
    assert (earlier._carry_over.brought, told) == ([], [])
    questions.answer = True
    earlier._button.click()
    assert (earlier._carry_over.brought, told) == ([Path(tmp_path / "old")], [True])
    assert step._get.isEnabled()
    earlier._carry_over.characters = ()
    earlier._button.click()
    assert len(questions.words) == 2
    assert "nothing new" in earlier._message.words


def test_a_video_waits_only_while_its_files_are_replaced():
    closed, during = [], []

    class Watched(FakeDownloads):
        def install(self, *how):
            during.append(work.is_replacing)
            super().install(*how)

        def delete(self, item_id):
            with pytest.raises(AppError, match="replaced or deleted"):
                work.refuse_while_replacing()
            super().delete(item_id)

    downloads = Watched()
    work = ModelWork(downloads, Now(), lambda: closed.append(True))
    work.refresh()
    missing = next(each for each in work.statuses if each.state is State.MISSING)
    work.install([missing.item])
    assert (during, closed) == ([False], [])
    work.delete(missing.item)
    assert closed == [True]
    work.refuse_while_replacing()
