import os
import shutil
import subprocess
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"  # never open a window on the screen

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from characteranimator.app.video_summary import VoicePlace, voice_place
from characteranimator.window import watching
from characteranimator.window.rounded_picture import paint_rounded
from characteranimator.window.watching import WatchDialog, watch

WAIT_S = 10
SECONDS = 3


@pytest.fixture(scope="module", autouse=True)
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """A see-through video without sound, and its voice."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is not on PATH")
    folder = tmp_path_factory.mktemp("made")
    picture = ["-f", "lavfi", "-i", f"color=c=red:s=160x90:r=30:d={SECONDS},format=yuva444p10le"]
    film = ["-c:v", "prores_ks", "-profile:v", "4444", str(folder / "avatar.mov")]
    sound = ["-f", "lavfi", "-i", f"sine=d={SECONDS}", str(folder / "voice.wav")]
    subprocess.run(["ffmpeg", "-v", "error", *sound], check=True)
    subprocess.run(["ffmpeg", "-v", "error", *picture, *film], check=True)
    return folder


@pytest.fixture
def dialog(made, tmp_path):
    folder = shutil.copytree(made, tmp_path / "clip")
    dialog = WatchDialog("clip", folder / "avatar.mov", None)
    dialog.player._sound.setMuted(True)
    dialog.show()
    yield SimpleNamespace(folder=folder, window=dialog, player=dialog.player)
    dialog.player.release()
    dialog.close()


def wait_until(ready):
    end = time.monotonic() + WAIT_S
    while not ready() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert ready()


def test_the_voice_beside_a_video_plays_along_and_follows_it(dialog):
    picture, voice = dialog.player._media, dialog.player._voice
    wait_until(lambda: picture.position() > 300 and voice.position() > 300)
    dialog.player._toggle.click()
    assert not voice.isPlaying()
    dialog.player._go_to(2000)
    dialog.player._toggle.click()
    wait_until(lambda: picture.position() > 2200 and voice.position() > 2200)
    wait_until(lambda: not picture.isPlaying())
    dialog.player._toggle.click()
    wait_until(lambda: 0 < picture.position() < 1500 and 0 < voice.position() < 1500)


def test_full_screen_goes_on_playing_and_leads_back(dialog):
    player = dialog.player
    wait_until(lambda: player._media.position() > 0)
    QApplication.processEvents()
    before = player.geometry()
    leave = (
        player._full.click,
        lambda: QTest.keyClick(player._toggle, Qt.Key.Key_Escape),
        player.close,
        lambda: QTest.mouseDClick(player._screen, Qt.MouseButton.LeftButton),
    )
    for go_back in leave:
        player._full.click()
        assert player.isFullScreen() and player._media.isPlaying()
        wait_until(lambda: player.size() == player.screen().size())
        go_back()
        assert not player.isWindow() and player.isVisible() and dialog.window.isVisible()
        wait_until(lambda: player.geometry() == before)
    assert player._media.isPlaying()


@pytest.mark.parametrize("top", [0, 0.25, 0.75])
def test_the_lower_edge_of_a_picture_does_not_shine_through_at_the_top(top):
    picture = QImage(1920, 1080, QImage.Format.Format_RGB32)
    picture.fill(QColor("black"))
    with QPainter(picture) as painter:
        painter.fillRect(0, 1070, 1920, 10, QColor("white"))
    shown = QImage(800, 460, QImage.Format.Format_RGB32)
    shown.fill(QColor("black"))
    with QPainter(shown) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_rounded(painter, QRectF(0, top, 800, 450), picture, 12)
    light = [shown.pixelColor(400, y).red() for y in range(460)]
    assert max(light[:230]) == 0
    assert max(light[230:]) == 255


def test_closing_lets_go_of_both_files(dialog):
    wait_until(lambda: dialog.player._voice.position() > 0)
    dialog.window.accept()
    wait_until(lambda: not dialog.window.isVisible())
    dialog.folder.rename(dialog.folder.with_name("renamed"))


def test_where_the_voice_of_a_video_is(tmp_path):
    film, voice = tmp_path / "avatar.mov", tmp_path / "voice.wav"
    film.touch()
    assert voice_place(tmp_path / "video.mp4") is VoicePlace.INSIDE
    assert voice_place(film) is VoicePlace.MISSING
    voice.touch()
    os.utime(film, (2000, 2000))
    os.utime(voice, (1000, 1000))
    assert voice_place(film) is VoicePlace.BESIDE
    assert VoicePlace.BESIDE.file_for(film) == voice
    os.utime(voice, (3000, 3000))
    assert voice_place(film) is VoicePlace.MISSING


def test_a_video_that_is_being_made_is_not_opened(tmp_path, monkeypatch):
    told, opened = [], []
    monkeypatch.setattr(watching.dialogs, "tell", lambda _parent, title, _words: told.append(title))
    monkeypatch.setattr(watching, "WatchDialog", lambda *_: opened.append(True))
    jobs = SimpleNamespace(is_busy_with=lambda video: video == "clip")
    watch(QWidget(), "clip", tmp_path / "video.mp4", jobs)
    assert (told, opened) == (["'clip' is being made"], [])
