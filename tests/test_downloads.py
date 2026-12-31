"""Downloads from a small web server on this computer, with tiny files."""

import base64
import hashlib
import io
import json
import sys
import tarfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from characteranimator.ai_folder import AiFolder
from characteranimator.app.errors import AppError
from characteranimator.app.settings_store import SettingsStore
from characteranimator.downloads import fetching, service, updates
from characteranimator.downloads.catalogue import ABOUT, FOLDER, Piece, plan_for, this_system
from characteranimator.downloads.fingerprints import is_whole
from characteranimator.downloads.items import State
from characteranimator.downloads.service import DownloadService
from characteranimator.downloads.unpacking import unpack
from characteranimator.voices.speaking_models import MODELS

MODEL = "faster-whisper-large-v3"
VOICE = "omnivoice"
WEIGHTS = bytes(range(256)) * 4000  # more than one block of a download
EVERY_SYSTEM = ("windows-x64", "macos-arm64", "macos-x64", "linux-x64")


class Stopped(Exception):  # noqa: N818 (a request, not an error)
    pass


def never() -> None:
    pass


def ignore(_progress) -> None:
    pass


class Site:
    """Serves the files it is given. `ranges` lists where each request started."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.ranges: list[int] = []
        self.knows_ranges = True
        self.breaks_after: int | None = None  # bytes, for the next answer only
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 (the name http.server asks for)
                site.answer(self)

            def log_message(self, *_arguments):
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def add(self, name: str, contents: bytes) -> str:
        self.files[name] = contents
        return f"http://127.0.0.1:{self._server.server_port}/{name}"

    def answer(self, request) -> None:
        contents = self.files.get(request.path.lstrip("/"))
        asked = request.headers.get("Range")
        start = int(asked.removeprefix("bytes=").rstrip("-")) if asked else 0
        self.ranges.append(start)
        if contents is None:
            request.send_error(404)
            return
        if start and self.knows_ranges:
            request.send_response(206)
            size = len(contents)
            request.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
            contents = contents[start:]
        else:
            request.send_response(200)
        request.send_header("Content-Length", str(len(contents)))
        request.end_headers()
        end, self.breaks_after = self.breaks_after, None
        request.wfile.write(contents[:end])


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(fetching, "PAUSE", 0)
    site = Site()
    yield site
    site.close()


def sha256(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def file_entry(site: Site, path: str, contents: bytes, **more) -> dict:
    return {
        "kind": "file",
        "name": path,
        "url": site.add(sha256(contents)[:8] + "/" + path, contents),
        "size": len(contents),
        "sha256": sha256(contents),
        "disk": len(contents),
        "markers": [path],
    } | more


def zip_of(files: dict[str, bytes]) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for name, contents in files.items():
            archive.writestr(name, contents)
    return packed.getvalue()


def wheel_entry(site: Site, package: str, version: str, files: dict[str, bytes]) -> dict:
    lines = []
    for name, contents in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(contents).digest()).decode().rstrip("=")
        lines.append(f"{name},sha256={digest},{len(contents)}")
    about = f"{package}-{version}.dist-info/RECORD"
    contents = zip_of(files | {about: "\n".join([*lines, f"{about},,"]).encode()})
    return {
        "kind": "wheel",
        "name": f"{package} {version}",
        "url": site.add(f"{package}-{version}-py3-none-any.whl", contents),
        "size": len(contents),
        "sha256": sha256(contents),
        "disk": sum(map(len, files.values())),
        "markers": [f"{package}/__init__.py"],
    }


def write_catalogue(folder, **items) -> None:
    folder.mkdir(exist_ok=True)
    for item_id in ABOUT:
        pieces = items.get(item_id.replace("-", "_"), [])
        data = {"systems": EVERY_SYSTEM if pieces else [], "pieces": pieces}
        (folder / f"{item_id}.json").write_text(json.dumps(data), encoding="utf-8")
    plan_for.cache_clear()


@pytest.fixture
def make_service(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "this_system", lambda: "windows-x64")
    monkeypatch.setenv("PATH", "")
    settings = SettingsStore(tmp_path / "config.yaml")

    def make(**items) -> DownloadService:
        write_catalogue(tmp_path / "catalogue", **items)
        return DownloadService(settings, tmp_path, tmp_path / "catalogue")

    yield make
    plan_for.cache_clear()


@pytest.fixture
def models(tmp_path):
    return tmp_path / "AI Models"


def model_entries(site: Site, weights: bytes = WEIGHTS) -> list[dict]:
    return [
        file_entry(site, "config.json", b"{}"),
        file_entry(site, "parts/model.bin", weights),
        file_entry(site, "README.md", b"About", optional=True),
    ]


def state_of(downloads: DownloadService, item_id: str) -> State:
    return next(each.state for each in downloads.statuses() if each.item.id == item_id)


def files_in(folder) -> set[str]:
    return {path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()}


def stop_after(reports: int):
    """A pair of `on_progress` and `check_stop` that stops once this much was downloaded."""
    seen = []

    def check_stop():
        if len(seen) >= reports:
            raise Stopped

    return seen.append, check_stop


def test_an_item_is_downloaded_and_then_ready(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    assert state_of(downloads, MODEL) is State.MISSING
    news = []
    downloads.install([MODEL], news.append, never)
    assert state_of(downloads, MODEL) is State.READY
    assert (models / MODEL / "parts/model.bin").read_bytes() == WEIGHTS
    total = len(WEIGHTS) + len(b"{}") + len(b"About")
    assert {each.item_id for each in news} == {MODEL}
    assert {each.total_bytes for each in news} == {total}
    done = [each.done_bytes for each in news]
    assert done == sorted(done) and done[-1] == total
    assert [path.name for path in models.iterdir()] == [MODEL]  # the work folder is gone


def test_a_stopped_download_goes_on_where_it_was(site, make_service):
    downloads = make_service(faster_whisper_large_v3=model_entries(site)[1:2])
    with pytest.raises(Stopped):
        downloads.install([MODEL], *stop_after(3))
    assert state_of(downloads, MODEL) is State.INCOMPLETE
    site.ranges.clear()
    downloads.install([MODEL], ignore, never)
    assert len(site.ranges) == 1 and site.ranges[0] > 0
    assert state_of(downloads, MODEL) is State.READY


def test_a_broken_connection_is_tried_again(site, make_service):
    downloads = make_service(faster_whisper_large_v3=model_entries(site)[1:2])
    site.breaks_after = 1000
    downloads.install([MODEL], ignore, never)
    assert site.ranges[0] == 0 and len(site.ranges) == 2
    assert state_of(downloads, MODEL) is State.READY


def test_a_server_without_ranges_sends_the_file_again(site, make_service, models):
    site.knows_ranges = False
    downloads = make_service(faster_whisper_large_v3=model_entries(site)[1:2])
    with pytest.raises(Stopped):
        downloads.install([MODEL], *stop_after(3))
    downloads.install([MODEL], ignore, never)
    assert (models / MODEL / "parts/model.bin").read_bytes() == WEIGHTS


def test_a_file_with_a_wrong_fingerprint_is_refused(site, make_service, models):
    entry = file_entry(site, "model.bin", WEIGHTS)
    downloads = make_service(faster_whisper_large_v3=[entry])
    site.add(entry["url"].split("/", 3)[3], WEIGHTS[::-1])  # the same size, other contents
    with pytest.raises(AppError, match="did not arrive as it should"):
        downloads.install([MODEL], ignore, never)
    assert not (models / MODEL).exists()
    assert not list(models.rglob("*.part"))


def test_a_file_that_is_gone_is_told(site, make_service):
    entry = file_entry(site, "model.bin", WEIGHTS)
    site.files.clear()
    downloads = make_service(faster_whisper_large_v3=[entry])
    with pytest.raises(AppError, match="no longer offers"):
        downloads.install([MODEL], ignore, never)


def test_nothing_is_downloaded_without_space(site, make_service, monkeypatch):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    monkeypatch.setattr(service, "free_bytes", lambda _path: service.MARGIN)
    with pytest.raises(AppError, match="not enough free space"):
        downloads.install([MODEL], ignore, never)
    assert site.ranges == []


def test_files_the_user_put_there_count(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    folder = models / MODEL
    (folder / "parts").mkdir(parents=True)
    (folder / "config.json").write_bytes(b"{}")
    assert state_of(downloads, MODEL) is State.INCOMPLETE
    (folder / "parts/model.bin").write_bytes(WEIGHTS)
    assert state_of(downloads, MODEL) is State.READY  # without the README
    with pytest.raises(AppError, match="was not downloaded by this app"):
        downloads.delete(MODEL)
    assert files_in(folder) == {"config.json", "parts/model.bin"}


def test_only_what_is_missing_is_added_and_deleted(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    folder = models / MODEL
    folder.mkdir(parents=True)
    (folder / "config.json").write_bytes(b"{}")
    (folder / "my notes.txt").write_text("mine", encoding="utf-8")
    downloads.install([MODEL], ignore, never)
    assert state_of(downloads, MODEL) is State.READY
    downloads.delete(MODEL)
    assert files_in(folder) == {"config.json", "my notes.txt"}


def test_a_wrong_file_of_the_user_is_set_aside(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    folder = models / MODEL
    folder.mkdir(parents=True)
    (folder / "config.json").write_bytes(b"something else")
    downloads.install([MODEL], ignore, never)
    assert (folder / "config.json").read_bytes() == b"{}"
    assert (folder / "config-old.json").read_bytes() == b"something else"


def test_delete_leaves_nothing_of_the_app(site, make_service, models):
    package = {"omnivoice/__init__.py": b"one = 1"}
    downloads = make_service(omnivoice=[wheel_entry(site, VOICE, "1.0", package)])
    downloads.install([VOICE], ignore, never)
    compiled = models / VOICE / "helper/omnivoice/__pycache__/__init__.cpython-311.pyc"
    compiled.parent.mkdir()
    compiled.touch()
    downloads.delete(VOICE)
    assert not (models / VOICE).exists()
    assert state_of(downloads, VOICE) is State.MISSING


def test_delete_also_removes_a_stopped_download(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    with pytest.raises(Stopped):
        downloads.install([MODEL], *stop_after(3))
    downloads.delete(MODEL)
    assert state_of(downloads, MODEL) is State.MISSING
    assert list(models.iterdir()) == []


def test_a_wheel_is_unpacked_with_its_data_folder(site, make_service, models):
    files = {
        "omnivoice/__init__.py": b"one = 1",
        "omnivoice-1.0.data/purelib/extra/__init__.py": b"two = 2",
        "omnivoice-1.0.data/platlib/fast.pyd": b"three",
        "omnivoice-1.0.data/scripts/omnivoice.py": b"a command",
    }
    downloads = make_service(omnivoice=[wheel_entry(site, VOICE, "1.0", files)])
    downloads.install([VOICE], ignore, never)
    assert files_in(models / VOICE / "helper") == {
        "omnivoice/__init__.py",
        "extra/__init__.py",
        "fast.pyd",
        "omnivoice-1.0.dist-info/RECORD",
    }


def test_an_update_replaces_only_what_changed(site, make_service, models):
    package = {"omnivoice/__init__.py": b"one = 1", "omnivoice/old.py": b"old"}
    weights = file_entry(site, "model.safetensors", WEIGHTS)
    make_service(omnivoice=[weights, wheel_entry(site, VOICE, "1.0", package)]).install(
        [VOICE], ignore, never
    )
    package = {"omnivoice/__init__.py": b"one = 2", "omnivoice/new.py": b"new"}
    downloads = make_service(omnivoice=[weights, wheel_entry(site, VOICE, "2.0", package)])
    assert state_of(downloads, VOICE) is State.UPDATE
    site.ranges.clear()
    downloads.install([VOICE], ignore, never)
    assert state_of(downloads, VOICE) is State.READY
    assert len(site.ranges) == 1
    assert files_in(models / VOICE / "helper") == {
        "omnivoice/__init__.py",
        "omnivoice/new.py",
        "omnivoice-2.0.dist-info/RECORD",
    }


def test_a_damaged_file_is_found_and_repaired(site, make_service, models):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    downloads.install([MODEL], ignore, never)
    assert downloads.check(MODEL, ignore, never).state is State.READY
    weights = models / MODEL / "parts/model.bin"
    weights.write_bytes(WEIGHTS[::-1])
    assert state_of(downloads, MODEL) is State.READY  # a quick look does not read it
    found = downloads.check(MODEL, ignore, never)
    assert found.state is State.INCOMPLETE and "parts/model.bin" in found.note
    assert state_of(downloads, MODEL) is State.INCOMPLETE
    site.ranges.clear()
    downloads.install([MODEL], ignore, never)
    assert weights.read_bytes() == WEIGHTS and len(site.ranges) == 1
    assert state_of(downloads, MODEL) is State.READY


def test_packages_of_the_user_are_checked_with_their_own_list(site, make_service, models):
    entry = wheel_entry(site, VOICE, "1.0", {"omnivoice/__init__.py": b"one = 1"})
    downloads = make_service(omnivoice=[entry])
    helper = models / VOICE / "helper"
    helper.mkdir(parents=True)
    packed = site.files["omnivoice-1.0-py3-none-any.whl"]
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        archive.extractall(helper)
    assert downloads.check(VOICE, ignore, never).state is State.READY
    (helper / "omnivoice/__init__.py").write_bytes(b"one = 9")
    assert downloads.check(VOICE, ignore, never).state is State.INCOMPLETE


def test_a_move_that_was_interrupted_is_finished(site, make_service, models, monkeypatch):
    from characteranimator.downloads import installing

    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    folder = models / MODEL
    folder.mkdir(parents=True)
    (folder / "mine.txt").touch()
    replace = installing.replace

    def fail_on_weights(source, target):
        if target == folder / "parts/model.bin":
            raise PermissionError(13, "in use")
        replace(source, target)

    monkeypatch.setattr(installing, "replace", fail_on_weights)
    with pytest.raises(AppError, match="still in use") as caught:
        downloads.install([MODEL], ignore, never)
    assert "Wait a minute" in caught.value.fix
    assert state_of(downloads, MODEL) is State.INCOMPLETE
    monkeypatch.setattr(installing, "replace", replace)
    site.ranges.clear()
    downloads.install([MODEL], ignore, never)
    assert site.ranges == [] and state_of(downloads, MODEL) is State.READY


# Archives


def archive_piece(url: str, take: dict[str, str]) -> Piece:
    return Piece("archive", "a file", url, 1, 1, ("marker",), take)


@pytest.mark.parametrize("name", ["top/../../out.txt", "top//../../out.txt", "top/C:/out.txt"])
def test_a_zip_cannot_write_outside(tmp_path, name):
    packed = tmp_path / "packed.zip"
    packed.write_bytes(zip_of({name: b"bad"}))
    piece = archive_piece("https://example.org/packed.zip", {"top/": ""})
    with pytest.raises(AppError, match="cannot be used"):
        unpack(piece, packed, tmp_path / "in/side", lambda _more: None, never)
    assert not list(tmp_path.rglob("out.txt"))


def test_a_wheel_cannot_write_outside(tmp_path):
    packed = tmp_path / "bad-1.0-py3-none-any.whl"
    packed.write_bytes(zip_of({"../out.txt": b"bad"}))
    piece = Piece("wheel", "bad 1.0", "https://example.org/bad.whl", 1, 1, ("m",), packages="lib")
    with pytest.raises(AppError, match="cannot be used"):
        unpack(piece, packed, tmp_path / "inside", lambda _more: None, never)
    assert not list(tmp_path.rglob("out.txt"))


def tar_of(path, *members: tuple[tarfile.TarInfo, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for info, contents in members:
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))


def test_a_tar_file_is_unpacked_without_its_top_folder(tmp_path):
    packed = tmp_path / "packed.tar.gz"
    program = tarfile.TarInfo("python/bin/program")
    program.mode = 0o755
    tar_of(packed, (program, b"run"), (tarfile.TarInfo("other/skipped"), b"no"))
    piece = archive_piece("https://example.org/packed.tar.gz", {"python/": ""})
    files = unpack(piece, packed, tmp_path / "engine", lambda _more: None, never)
    assert files == {"bin/program": (3, sha256(b"run"))}
    if sys.platform != "win32":
        assert (tmp_path / "engine/bin/program").stat().st_mode & 0o100


def test_a_link_in_a_tar_file_cannot_lead_outside(tmp_path):
    packed = tmp_path / "packed.tar.gz"
    link = tarfile.TarInfo("python/link")
    link.type, link.linkname = tarfile.SYMTYPE, "../../secret"
    tar_of(packed, (link, b""))
    piece = archive_piece("https://example.org/packed.tar.gz", {"python/": ""})
    with pytest.raises(AppError, match="cannot be used"):
        unpack(piece, packed, tmp_path / "engine", lambda _more: None, never)


@pytest.mark.skipif(sys.platform == "win32", reason="links need special rights on Windows")
def test_a_link_inside_stays_a_link(tmp_path):
    packed = tmp_path / "packed.tar.gz"
    link = tarfile.TarInfo("python/bin/python3")
    link.type, link.linkname = tarfile.SYMTYPE, "python3.11"
    tar_of(packed, (tarfile.TarInfo("python/bin/python3.11"), b"run"), (link, b""))
    piece = archive_piece("https://example.org/packed.tar.gz", {"python/": ""})
    unpack(piece, packed, tmp_path / "engine", lambda _more: None, never)
    assert (tmp_path / "engine/bin/python3").is_symlink()


# Other kinds of fingerprints


def test_the_fingerprint_of_git_and_of_a_list_of_contents(tmp_path):
    path = tmp_path / "file"
    path.write_bytes(b"hello\n")
    known = "ce013625030ba8dba906f756967f9e9ca394464a"  # what `git hash-object` says
    assert is_whole(path, Piece("file", "file", "", 6, 6, ("file",), git_sha1=known))
    end = sha256(b"llo\n")
    piece = Piece("archive", "file", "", 6, 6, ("file",), list_sha256=end, list_bytes=4)
    assert is_whole(path, piece)
    path.write_bytes(b"hellO\n")
    assert not is_whole(path, piece)


# What the user is told


def test_an_item_that_does_not_exist_for_this_system(make_service):
    downloads = make_service()
    status = next(each for each in downloads.statuses() if each.item.id == "engine")
    assert status.state is State.MISSING and status.note and not status.item.required
    with pytest.raises(AppError, match="Voice engine"):
        downloads.install(["engine"], ignore, never)


def test_what_an_item_needs_comes_first(site, make_service):
    entry = file_entry(site, "python.exe", b"run")
    downloads = make_service(engine=[entry], omnivoice=model_entries(site))
    assert [item.id for item in downloads.with_needs([VOICE])] == ["engine", VOICE]
    downloads.install(["engine"], ignore, never)
    assert [item.id for item in downloads.with_needs([VOICE])] == [VOICE]


def test_one_speech_model_is_enough(site, make_service, models):
    small = "faster-whisper-small"
    downloads = make_service(faster_whisper_small=model_entries(site))

    def is_required() -> bool:
        return next(each.item.required for each in downloads.statuses() if each.item.id == small)

    assert is_required()
    other = models / "my speech model"
    other.mkdir(parents=True)
    for name in ("model.bin", "tokenizer.json"):
        (other / name).touch()
    (other / "config.json").write_text('{"suppress_ids_begin": []}', encoding="utf-8")
    (other / "vocabulary.txt").write_text("word\n" * 51865, encoding="utf-8")
    assert not is_required()


def test_newer_versions_of_the_makers_are_told(site, make_service, monkeypatch):
    downloads = make_service(faster_whisper_large_v3=model_entries(site))
    downloads.install([MODEL], ignore, never)
    monkeypatch.setattr(service, "has_news", lambda _plan: True)
    found = {each.item.id: each for each in downloads.look_for_updates()}[MODEL]
    assert found.state is State.READY and "newer version" in found.note
    assert found in downloads.statuses()


def test_published_files_are_compared(monkeypatch):
    plan = plan_for(MODEL, "linux-x64", "helper", FOLDER)
    published = [
        {"path": piece.name, "oid": piece.git_sha1, "lfs": {"oid": piece.sha256}}
        if piece.sha256
        else {"path": piece.name, "oid": piece.git_sha1}
        for piece in plan.pieces
    ]
    monkeypatch.setattr(updates, "_read", lambda _url: published)
    assert not updates.has_news(plan)
    changed = next(entry for entry in published if entry["path"] == "config.json")
    changed["oid"] = "0" * 40
    assert updates.has_news(plan)


# The data files that come with the app


@pytest.mark.parametrize("system", EVERY_SYSTEM)
@pytest.mark.parametrize("item_id", ABOUT)
def test_every_file_is_pinned(item_id, system):
    plan = plan_for(item_id, system, "helper", FOLDER)
    if plan is None:
        is_voice = item_id == "engine" or "engine" in ABOUT[item_id].needs
        only_windows = ABOUT[item_id].only_live and system != "windows-x64"
        assert only_windows or (is_voice and system == "macos-x64")
        return
    assert len({piece.key for piece in plan.pieces}) == len(plan.pieces)
    assert len({piece.markers[0] for piece in plan.pieces}) == len(plan.pieces)
    for piece in plan.pieces:
        assert piece.url.startswith("https://") and piece.size and piece.disk
        assert len(piece.fingerprint) in (40, 64)


@pytest.fixture
def camera_parts(tmp_path, monkeypatch):
    """The real list of files, with an empty folder for AI models."""
    monkeypatch.setattr(service, "this_system", lambda: "windows-x64")
    monkeypatch.setenv("PATH", "")
    return DownloadService(SettingsStore(tmp_path / "config.yaml"), tmp_path)


def test_face_tracking_put_there_by_hand_is_ready(camera_parts, models):
    folder = models / "mediapipe-face"
    for package in ("mediapipe", "absl"):
        (folder / "helper" / package).mkdir(parents=True)
        (folder / "helper" / package / "__init__.py").touch()
    assert state_of(camera_parts, "mediapipe-face") is State.INCOMPLETE
    for name, size in (
        ("face_landmarker.task", 3_758_596),
        ("pose_landmarker_lite.task", 5_777_746),
        ("hand_landmarker.task", 7_819_105),
    ):
        with open(folder / name, "wb") as model:
            model.truncate(size)
    assert state_of(camera_parts, "mediapipe-face") is State.READY


def test_a_newer_mediapipe_is_never_offered():
    plan = plan_for("mediapipe-face", "windows-x64", "helper", FOLDER)
    assert "mediapipe 0.10.33" in {piece.name for piece in plan.pieces}
    assert not plan.watch and not updates.has_news(plan)


def test_the_phone_camera_brings_face_tracking_but_not_adb(camera_parts):
    items = camera_parts.with_needs(["phone-camera"])
    assert [item.id for item in items] == ["mediapipe-face", "phone-camera"]
    assert not any(item.required for item in items)


def test_the_camera_parts_are_where_the_app_looks():
    def markers(item_id: str) -> set[str]:
        plan = plan_for(item_id, "windows-x64", "helper", FOLDER)
        return {marker for piece in plan.pieces for marker in piece.markers}

    assert {"face_landmarker.task", "helper/mediapipe/__init__.py"} <= markers("mediapipe-face")
    assert markers("phone-camera") == {"scrcpy-server"}
    assert "adb.exe" in markers("adb")


def test_the_standard_voice_model_has_its_exact_size():
    plan = plan_for("qwen3-tts-1.7b", "windows-x64", "helper", FOLDER)
    assert sum(piece.size for piece in plan.pieces if piece.kind == "file") == 4_544_228_181


def test_the_data_files_fit_what_the_app_looks_for(tmp_path):
    system = this_system()
    folder = AiFolder(tmp_path)
    packages = folder.packages.relative_to(folder.engine).as_posix()
    engine = plan_for("engine", system, packages, FOLDER)
    if engine is None:
        pytest.skip("no voice engine for this system")
    markers = {folder.engine / marker for piece in engine.pieces for marker in piece.markers}
    assert folder.python in markers and folder.packages / "torch/__init__.py" in markers
    for model in MODELS:
        plan = plan_for(model.id, system, "helper", FOLDER)
        there = {marker for piece in plan.pieces for marker in piece.markers}
        assert {*model.files, f"helper/{model.package}/__init__.py"} <= there
