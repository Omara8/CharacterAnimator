"""Looks at the user through a webcam or a phone, without ever holding up the character."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Thread

from PySide6.QtMultimedia import QMediaDevices

from characteranimator.ai_folder import ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.camera.phone import PhoneCamera
from characteranimator.camera.pictures import Camera
from characteranimator.camera.seen import BodySeen, FaceSeen
from characteranimator.camera.watcher import Watcher
from characteranimator.config import tool_paths
from characteranimator.core.tools import ToolPathError, locate
from characteranimator.service.client import Watching

logger = logging.getLogger(__name__)

NO_CAMERA = Watching()
AGAIN_S = 4  # after a camera could not be opened, or a phone was lost
LOOK_EVERY_S = 0.5  # at whether the phone is still there
PATIENCE_S = 6  # with a phone that gives no good pictures


@dataclass(frozen=True)
class UsualCamera:
    """What the settings say about the face of the live character."""

    watching: Watching = NO_CAMERA
    mirror: bool = True
    strength: float = 1.0


@dataclass(frozen=True, eq=False)
class _Wish:
    """Equal only to itself, so that the same choice made again opens the camera again."""

    watching: Watching


@dataclass(frozen=True)
class _Open:
    wish: _Wish
    watcher: Watcher
    phone: PhoneCamera | None


class Eyes:
    """Opens and closes cameras in a thread of its own; every method answers at once."""

    def __init__(self, make_watcher: Callable[[], Watcher], make_phone: Callable[[], PhoneCamera]):
        """Both are called again each time a camera is opened, and may raise AppError."""
        self._make_watcher, self._make_phone = make_watcher, make_phone
        self._changed = Condition()
        self._wish, self._open, self._trouble = _Wish(NO_CAMERA), None, ""
        self._opening: PhoneCamera | None = None
        self._is_closed = False
        self._thread: Thread | None = None

    def watch(self, watching: Watching) -> None:
        """A webcam needs its name, a phone the side its camera is on."""
        with self._changed:
            opening = self._opening
            self._wish, self._trouble = _Wish(watching), ""
            if self._thread is None and watching != NO_CAMERA:
                self._thread = Thread(target=self._work, name="eyes", daemon=True)
                self._thread.start()
            self._changed.notify_all()
        _give_up(opening)

    def close(self) -> None:
        with self._changed:
            opening = self._opening
            self._wish, self._trouble, self._is_closed = _Wish(NO_CAMERA), "", True
            self._changed.notify_all()
        _give_up(opening)

    def wait_until_closed(self, seconds: float) -> None:
        """Gives the thread time to put the camera away. For after `close`."""
        if self._thread:
            self._thread.join(seconds)

    @property
    def is_open(self) -> bool:
        """Whether a camera is there and gives pictures."""
        camera = self._current()
        return camera is not None and camera.watcher.picture is not None and not self.problem

    @property
    def seen(self) -> FaceSeen | None:
        camera = self._current()
        return camera.watcher.seen if camera else None

    @property
    def body(self) -> BodySeen | None:
        camera = self._current()
        return camera.watcher.body if camera else None

    @property
    def picture(self) -> bytes | None:
        """A small JPEG of what the camera sees."""
        camera = self._current()
        return camera.watcher.picture if camera else None

    @property
    def problem(self) -> str:
        """In plain words; empty when all is well. The phone knows best what is wrong with it."""
        camera, trouble = self._current(), self._trouble
        if camera is None:
            return trouble
        of_phone = in_words(camera.phone.problem) if camera.phone else ""
        return of_phone or trouble or in_words(camera.watcher.problem)

    def _current(self) -> _Open | None:
        """The camera that is open, unless something else was chosen since."""
        camera = self._open
        return camera if camera and camera.wish is self._wish else None

    def _work(self) -> None:
        while not self._is_closed:
            wish = self._wish
            try:
                self._look(wish)
            except AppError as error:
                self._tell(wish, in_words(str(error), error.fix))
            except Exception as error:
                logger.exception("The camera failed")
                self._tell(wish, in_words(f"The camera failed: {error}"))
            self._wait_for_change(wish, AGAIN_S)

    def _look(self, wish: _Wish) -> None:
        """Returns when something else is wanted. Raises AppError when the camera is lost."""
        watching = wish.watching
        if watching == NO_CAMERA:
            self._wait_for_change(wish)
            return
        watcher = self._make_watcher()
        phone = self._make_phone() if watching.to == "phone" else None
        try:
            name = self._open_phone(phone, wish) if phone else watching.name or ""
            if self._wait_for_change(wish, 0):
                return
            watcher.start(Camera("phone" if phone else "webcam", name))
            self._open = _Open(wish, watcher, phone)
            self._stay(self._open)
        finally:
            self._open = None
            watcher.stop()
            if phone:
                phone.close()

    def _open_phone(self, phone: PhoneCamera, wish: _Wish) -> str:
        """The port of its pictures; empty when something else is wanted by now."""
        with self._changed:
            if wish is not self._wish:
                return ""
            self._opening = phone
        try:
            return str(phone.open(wish.watching.name or "front"))
        finally:
            self._opening = None

    def _stay(self, camera: _Open) -> None:
        """The watcher finds a lost webcam again by itself; a phone has to be opened again."""
        if camera.phone is None:
            self._tell(camera.wish, "")
            self._wait_for_change(camera.wish)
            return
        bad_s = 0.0
        while not self._wait_for_change(camera.wish, LOOK_EVERY_S):
            bad_s = bad_s + LOOK_EVERY_S if camera.watcher.problem else 0.0
            if camera.phone.problem or bad_s >= PATIENCE_S:
                raise AppError(self.problem or "The phone gives no picture")
            if camera.watcher.picture and not bad_s:  # it can fail as late as its first picture
                self._tell(camera.wish, "")

    def _tell(self, wish: _Wish, trouble: str) -> None:
        with self._changed:
            if wish is self._wish:
                self._trouble = trouble

    def _wait_for_change(self, wish: _Wish, seconds: float | None = None) -> bool:
        with self._changed:
            return self._changed.wait_for(
                lambda: self._is_closed or wish is not self._wish, seconds
            )


def _give_up(opening: PhoneCamera | None) -> None:
    """Closing makes a phone stop opening, but may take long itself."""
    if opening:
        Thread(target=opening.close, name="phone closing", daemon=True).start()


def usual_eyes(settings: SettingsStore, project_root: Path) -> Eyes:
    """Looks up the folders each time, because the user may set them up meanwhile."""

    def folder() -> Path:
        return ai_folder(settings.load(), project_root).path

    return Eyes(
        lambda: Watcher(folder(), _ffmpeg(settings, project_root)),
        lambda: PhoneCamera(folder()),
    )


def usual_camera(settings: SettingsStore) -> UsualCamera:
    chosen = settings.effective()
    names = {"webcam": chosen.live_webcam, "phone": chosen.live_phone_side}
    return UsualCamera(
        Watching(chosen.live_camera, names.get(chosen.live_camera)),
        chosen.live_mirror,
        chosen.live_face_strength,
    )


def webcam_names() -> list[str]:
    return [webcam.description() for webcam in QMediaDevices.videoInputs()]


def in_words(*parts: str) -> str:
    """Each part as a sentence with a full stop."""
    return " ".join(f"{part.rstrip('.')}." for part in parts if part)


def _ffmpeg(settings: SettingsStore, project_root: Path) -> Path:
    try:
        found = locate("ffmpeg", tool_paths(settings.load()).get("ffmpeg"), project_root)
    except (ToolPathError, ValueError) as error:
        raise AppError(str(error), "Correct its place in Health Check") from error
    if found is None:
        raise AppError("FFmpeg was not found", "Open Health Check to set it up")
    return found.path
