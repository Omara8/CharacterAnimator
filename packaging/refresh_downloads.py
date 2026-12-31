"""Makes the data files of what the app can download: addresses, sizes and fingerprints.

    python packaging/refresh_downloads.py              all items
    python packaging/refresh_downloads.py ffmpeg       only this one
    python packaging/refresh_downloads.py --whole-files

It reads the metadata that PyPI, PyTorch, Hugging Face and GitHub publish, and the lists of contents
at the end of zip files. Nothing is saved except the data files. To change a version, change it
below and run this again.

Hugging Face publishes a SHA-256 only for large files and Git's own SHA-1 for small ones, and GitHub
publishes none for old releases. Such a file gets the fingerprint that is published, or for a zip
the SHA-256 of its list of contents. With --whole-files these files (about 270 MB) are read
completely, still without saving them, to get the SHA-256 of each.
"""

import hashlib
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / "src/characteranimator/downloads/catalogue"
TIMEOUT = 60
CLUSTER = 4096  # bytes: what the smallest file takes on most drives

WINDOWS, MAC_ARM, MAC_INTEL, LINUX = "windows-x64", "macos-arm64", "macos-x64", "linux-x64"
SYSTEMS = (WINDOWS, MAC_ARM, MAC_INTEL, LINUX)
VOICE_SYSTEMS = (WINDOWS, MAC_ARM, LINUX)  # PyTorch 2.8 has no wheels for Macs with Intel

PYTHON_RELEASE = "20261215"
PYTHON_VERSION = "3.11.18"
PYTHON_BUILDS = {
    WINDOWS: "x86_64-pc-windows-msvc",
    MAC_ARM: "aarch64-apple-darwin",
    LINUX: "x86_64-unknown-linux-gnu",
}
TORCH = {"torch": "2.8.0", "torchaudio": "2.8.0"}
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"
SHARED_PACKAGES = """
annotated-doc==0.0.5 anyio==4.14.2 certifi==2026.7.22 cffi==2.1.1 click==8.4.2 colorama==0.4.6
filelock==3.32.3 fsspec==2026.7.0 h11==0.16.0 hf-xet==1.6.0 httpcore==1.0.9 httpx==0.28.1 idna==3.19
jinja2==3.1.6 markdown-it-py==4.2.0 markupsafe==3.0.3 mdurl==0.1.2 mpmath==1.3.0 networkx==3.6.1
numpy==2.2.6 packaging==26.3 psutil==7.2.2 pycparser==3.0 pygments==2.21.0 pyyaml==6.0.3
regex==2026.7.19 rich==15.0.0 safetensors==0.8.0 shellingham==1.5.4 soundfile==0.14.0 sympy==1.14.0
tokenizers==0.22.2 tqdm==4.70.0 typer==0.27.1 typing-extensions==4.16.0
"""
QWEN_PACKAGES = """
llvmlite==0.50.0 scipy==1.17.1 onnxruntime==1.32.0 transformers==4.57.3 scikit-learn==1.9.1
numba==0.68.1 huggingface-hub==0.36.2 narwhals==2.31.0 protobuf==7.37.1 soxr==1.2.0
accelerate==1.12.0 joblib==1.6.0 librosa==0.11.0 charset-normalizer==3.5.3 urllib3==2.8.1
platformdirs==4.16.0 msgpack==1.2.4 requests==2.34.2 pooch==1.9.0 einops==0.8.2
threadpoolctl==3.8.0 flatbuffers==26.12.11 audioread==3.1.0 cloudpickle==3.1.3 decorator==5.3.2
lazy-loader==0.6 qwen-tts==0.1.1 sox==1.5.0
"""
OMNIVOICE_PACKAGES = """
omnivoice==0.1.3 transformers==5.15.1 accelerate==1.14.0 huggingface-hub==1.28.0 pydub==0.25.1
"""
# Newer versions of MediaPipe contain an uploader that sends usage figures to Google.
FACE_PACKAGES = ("mediapipe==0.10.33", "absl-py==2.5.1")
FACE_EXTRAS = ("flatbuffers==25.12.19",)  # MediaPipe names it, but following a face never loads it
MODELS = {  # item: repository and revision on Hugging Face
    "qwen3-tts-1.7b": (
        "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
        "fd4b254389122332181a7c3db7f27e918eec64e3",
    ),
    "omnivoice": ("k2-fsa/OmniVoice", "3fc979d1cd72492cd679c5ac2611e0d7ac047ba1"),
    "faster-whisper-large-v3": (
        "Systran/faster-whisper-large-v3",
        "edaa852ec7e145841d8ffdb056a99866b5f0a478",
    ),
    "faster-whisper-small": (
        "Systran/faster-whisper-small",
        "536b0662742c02347bc0e980a01041f333bce120",
    ),
}
FFMPEG_WINDOWS = ("GyanD/codexffmpeg", "9.1", "ffmpeg-9.1-essentials_build")
# The last build of a month: the makers delete the other ones after two weeks.
FFMPEG_LINUX = (
    "BtbN/FFmpeg-Builds",
    "autobuild-2026-11-30-12-45",
    "ffmpeg-n9.1-7-gb19b76de55-linux64-gpl-9.1",
)
FFMPEG_MAC = ("eugeneware/ffmpeg-static", "b6.1.1")
RHUBARB = ("DanielSWolf/rhubarb-lip-sync", "v1.14.0", "Rhubarb-Lip-Sync-1.14.0")
PERSON_MODELS = "https://storage.googleapis.com/mediapipe-models/"
# For the face, the body and the hands. Google publishes no SHA-256 for them.
CAMERA_MODELS = (
    (
        f"{PERSON_MODELS}face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
    (
        f"{PERSON_MODELS}pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
        "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a",
    ),
    (
        f"{PERSON_MODELS}hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
        "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    ),
)
SCRCPY = ("Genymobile/scrcpy", "v5.2", "scrcpy-server-v5.2")
ADB = "https://dl.google.com/android/repository/platform-tools_r37.0.3-win.zip"
ADB_FILES = ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll", "NOTICE.txt")

NEWEST_LINUX = (2, 28)  # the newest glibc that a wheel may ask for
WHOLE_FILES = "--whole-files" in sys.argv


# Reading the web


def read(url: str, start: int | None = None, end: int | None = None) -> bytes:
    """A page, or the bytes from `start` up to `end` of a file."""
    headers = {}
    if start is not None:
        headers["Range"] = f"bytes={start}-{'' if end is None else end - 1}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        if start is not None and answer.status != 206:
            raise RuntimeError(f"{url} cannot be read in parts")
        return answer.read()


@cache
def read_json(url: str):
    """Asks only once for each page: GitHub allows 60 questions an hour."""
    return json.loads(read(url))


def size_of(url: str) -> int:
    request = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        return int(answer.headers["Content-Length"])


def sha256_of(url: str) -> str:
    """Reads the whole file, keeping none of it."""
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=TIMEOUT) as answer:
        while block := answer.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


class RemoteFile(io.RawIOBase):
    """A file on the web of which only the parts that are asked for are read."""

    def __init__(self, url: str, size: int):
        self._url, self._size, self._position = url, size, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._position

    def seek(self, offset: int, whence: int = 0) -> int:
        self._position = offset + (0, self._position, self._size)[whence]
        return self._position

    def readinto(self, buffer) -> int:
        end = min(self._position + len(buffer), self._size)
        if end <= self._position:
            return 0
        block = read(self._url, self._position, end)
        buffer[: len(block)] = block
        self._position += len(block)
        return len(block)


def open_zip(url: str, size: int) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BufferedReader(RemoteFile(url, size), 1 << 16))


def disk_size(contents: zipfile.ZipFile, wanted=lambda _name: True) -> int:
    return sum(on_disk(i.file_size) for i in contents.infolist() if wanted(i.filename))


def on_disk(size: int) -> int:
    return -(-size // CLUSTER) * CLUSTER


def unpacked_gzip(url: str, size: int) -> int:
    """The last four bytes of a gzip file are the size of what is in it."""
    return int.from_bytes(read(url, size - 4), "little")


def unpacked_xz(url: str, size: int) -> int:
    """The index at the end of an xz file has the size of each of its blocks."""
    footer = read(url, size - 12)
    index_size = (int.from_bytes(footer[4:8], "little") + 1) * 4
    index = read(url, size - 12 - index_size, size - 12)
    position = 1

    def number() -> int:
        nonlocal position
        value = shift = 0
        while True:
            byte = index[position]
            position += 1
            value |= (byte & 0x7F) << shift
            shift += 7
            if not byte & 0x80:
                return value

    return sum((number(), number())[1] for _ in range(number()))


# Wheels


def rank(filename: str, system: str) -> tuple | None:
    """How well a wheel fits Python 3.11 on this system: the highest is best, None is unusable."""
    pythons, abi, platforms = filename.removesuffix(".whl").split("-")[-3:]
    python = max((_python_rank(tag, abi) for tag in pythons.split(".")), default=0)
    fits = [_platform_rank(tag, system) for tag in platforms.split(".")]
    platform = max((fit for fit in fits if fit is not None), default=None)
    return (python, platform) if python and platform is not None else None


def _python_rank(tag: str, abi: str) -> int:
    if tag == "cp311" and abi in ("cp311", "abi3", "none"):
        return 3
    older = re.fullmatch(r"cp3(\d+)", tag)
    if older and "abi3" in abi.split(".") and int(older[1]) <= 11:
        return 2
    return 1 if tag == "py3" and abi == "none" else 0


def _platform_rank(tag: str, system: str) -> tuple | None:
    if tag == "any":
        return (0,)
    if system == WINDOWS:
        return (1,) if tag == "win_amd64" else None
    if system == MAC_ARM:
        found = re.fullmatch(r"macosx_(\d+)_(\d+)_(arm64|universal2)", tag)
        return (1, -int(found[1]), -int(found[2])) if found else None
    old_names = {"manylinux1_x86_64": (2, 5), "manylinux2010_x86_64": (2, 12)}
    old_names["manylinux2014_x86_64"] = (2, 17)
    found = re.fullmatch(r"manylinux_(\d+)_(\d+)_x86_64", tag)
    version = (int(found[1]), int(found[2])) if found else old_names.get(tag)
    return (1, *version) if version and version <= NEWEST_LINUX else None


def marker_of(package: str, sizes: dict[str, int]) -> str:
    """The file that shows that a package is there: its own first module, another one, or its
    largest file. NVIDIA's packages all share one first module, so there it is the largest file."""
    files = [n for n in sizes if not n.endswith("/") and ".dist-info/" not in n]
    files = [n for n in files if not re.match(r"[^/]+\.data/", n)]
    modules = [n for n in files if n.endswith("/__init__.py") or re.fullmatch(r"[^/]+\.py", n)]
    if not modules or package.startswith("nvidia-"):
        return max(files, key=lambda name: sizes[name])
    own = package.replace("-", "_")
    return min(
        modules,
        key=lambda n: (n not in (f"{own}/__init__.py", f"{own}.py"), n.count("/"), n[0] == "_", n),
    )


def wheel_piece(name: str, version: str, url: str, size: int, sha256: str) -> dict:
    contents = open_zip(url, size)
    sizes = {i.filename: i.file_size for i in contents.infolist()}
    other = [n for n in sizes if re.match(r"[^/]+\.data/(?!purelib/|platlib/|scripts/)", n)]
    if other:
        print(f"  {name}: left out {len(other)} other files such as {other[0]}")
    return {
        "kind": "wheel",
        "name": f"{name} {version}",
        "url": url,
        "size": size,
        "sha256": sha256,
        "disk": disk_size(contents),
        "markers": [marker_of(name, sizes)],
    }


def package_pieces(requirement: str, systems: tuple[str, ...]) -> list[dict]:
    """One wheel for all systems, or one for each."""
    name, version = requirement.split("==")
    files = read_json(f"https://pypi.org/pypi/{name}/{version}/json")["urls"]
    wheels = [file for file in files if file["packagetype"] == "bdist_wheel"]
    if not wheels:
        return [source_piece(name, version, files)]
    chosen: dict[str, list[str]] = {}
    for system in systems:
        ranked = [(rank(w["filename"], system), w["filename"]) for w in wheels]
        usable = [entry for entry in ranked if entry[0]]
        if not usable:
            raise RuntimeError(f"{requirement} has no wheel for {system}")
        chosen.setdefault(max(usable)[1], []).append(system)
    pieces = []
    for wheel in wheels:
        if wheel["filename"] in chosen:
            piece = wheel_piece(
                name, version, wheel["url"], wheel["size"], wheel["digests"]["sha256"]
            )
            pieces.append(for_systems(piece, chosen[wheel["filename"]], systems))
    return pieces


def source_piece(name: str, version: str, files: list[dict]) -> dict:
    """The package folder of a source file, for packages that are only Python."""
    file = next(file for file in files if file["filename"].endswith(".tar.gz"))
    top = file["filename"].removesuffix(".tar.gz")
    return {
        "kind": "archive",
        "name": f"{name} {version}",
        "url": file["url"],
        "size": file["size"],
        "sha256": file["digests"]["sha256"],
        "disk": unpacked_gzip(file["url"], file["size"]),
        "take": {f"{top}/{name}/": f"helper/{name}/"},
        "markers": [f"helper/{name}/__init__.py"],
    }


def for_systems(piece: dict, some: list[str], every: tuple[str, ...]) -> dict:
    return piece if set(some) == set(every) else {**piece, "systems": some}


def in_parallel(work, things) -> list[dict]:
    with ThreadPoolExecutor(8) as pool:
        return [piece for pieces in pool.map(work, things) for piece in pieces]


# Places that offer files


def torch_piece(name: str, version: str, system: str) -> dict:
    tag = {WINDOWS: "win_amd64", LINUX: "manylinux_2_28_x86_64"}[system]
    page = read(f"{TORCH_INDEX}/{name}/").decode()
    wanted = (
        rf'href="([^"#]*{name}-{re.escape(version)}%2Bcu128-cp311-cp311-{tag}\.whl)#sha256=(\w+)"'
    )
    found = re.search(wanted, page)
    if not found:
        raise RuntimeError(f"{name} {version} is not at {TORCH_INDEX} for {system}")
    url = urllib.parse.urljoin(f"{TORCH_INDEX}/{name}/", found[1])
    return {**wheel_piece(name, version, url, size_of(url), found[2]), "systems": [system]}


def nvidia_packages(torch_url: str) -> list[str]:
    """NVIDIA's libraries that PyTorch for Linux asks for. For Windows they are in its own wheel."""
    metadata = read(f"{torch_url}.metadata").decode()
    return re.findall(r"^Requires-Dist: (nvidia-[\w-]+==[\w.]+)", metadata, re.MULTILINE)


def model_pieces(repository: str, revision: str) -> list[dict]:
    tree = read_json(
        f"https://huggingface.co/api/models/{repository}/tree/{revision}?recursive=true"
    )
    pieces = []
    for entry in tree:
        path = entry["path"]
        if entry["type"] != "file" or path.endswith(".gitattributes"):
            continue
        url = f"https://huggingface.co/{repository}/resolve/{revision}/{urllib.parse.quote(path)}"
        piece = {"kind": "file", "name": path, "url": url, "size": entry["size"]}
        if "lfs" in entry:
            piece["sha256"] = entry["lfs"]["oid"]
        elif WHOLE_FILES:
            piece["sha256"] = sha256_of(url)
        else:
            piece["git_sha1"] = entry["oid"]
        piece |= {"disk": on_disk(entry["size"]), "markers": [path]}
        if Path(path).stem in ("README", "LICENSE"):
            piece["optional"] = True
        pieces.append(piece)
    return pieces


def release_piece(repository: str, tag: str, filename: str, system: str, **more) -> dict:
    release = read_json(f"https://api.github.com/repos/{repository}/releases/tags/{tag}")
    asset = next(asset for asset in release["assets"] if asset["name"] == filename)
    url, size = asset["browser_download_url"], asset["size"]
    piece = {"kind": "archive", "name": filename, "url": url, "size": size}
    if asset.get("digest"):
        piece["sha256"] = asset["digest"].removeprefix("sha256:")
    elif WHOLE_FILES:
        piece["sha256"] = sha256_of(url)
    else:
        piece |= zip_list_fingerprint(url, size)
    return piece | more | {"systems": [system]}


def zip_list_fingerprint(url: str, size: int) -> dict:
    """The end of a zip file: every name in it with its size and checksum."""
    end = read(url, open_zip(url, size).start_dir)
    return {"list_bytes": len(end), "list_sha256": hashlib.sha256(end).hexdigest()}


# Items


def engine() -> dict:
    pieces = []
    for system, build in PYTHON_BUILDS.items():
        program = "python.exe" if system == WINDOWS else "bin/python3.11"
        name = f"cpython-{PYTHON_VERSION}+{PYTHON_RELEASE}-{build}-install_only.tar.gz"
        piece = release_piece(
            "astral-sh/python-build-standalone",
            PYTHON_RELEASE,
            name,
            system,
            take={"python/": ""},
            markers=[program],
        )
        pieces.append({**piece, "disk": unpacked_gzip(piece["url"], piece["size"])})
    torch = [torch_piece(n, v, system) for n, v in TORCH.items() for system in (WINDOWS, LINUX)]
    on_mac = [p for n, v in TORCH.items() for p in package_pieces(f"{n}=={v}", (MAC_ARM,))]
    pieces += torch + [{**piece, "systems": [MAC_ARM]} for piece in on_mac]
    linux = next(p for p in torch if p["systems"] == [LINUX] and p["name"].startswith("torch "))
    libraries = in_parallel(lambda r: package_pieces(r, (LINUX,)), nvidia_packages(linux["url"]))
    pieces += [{**piece, "systems": [LINUX]} for piece in libraries]
    pieces += in_parallel(lambda r: package_pieces(r, VOICE_SYSTEMS), SHARED_PACKAGES.split())
    return {
        "systems": VOICE_SYSTEMS,
        "pieces": pieces,
    }


def voice_model(item: str, packages: str) -> dict:
    return {
        "systems": VOICE_SYSTEMS,
        "watch": [{"huggingface": MODELS[item][0]}],
        "pieces": model_pieces(*MODELS[item])
        + in_parallel(lambda r: package_pieces(r, VOICE_SYSTEMS), packages.split()),
    }


def speech_model(item: str) -> dict:
    return {
        "systems": SYSTEMS,
        "watch": [{"huggingface": MODELS[item][0]}],
        "pieces": model_pieces(*MODELS[item]),
    }


def ffmpeg() -> dict:
    licence = "ffmpeg-licence.txt"
    repository, tag, top = FFMPEG_WINDOWS
    take = {f"{top}/bin/{name}": name for name in ("ffmpeg.exe", "ffprobe.exe")}
    take[f"{top}/LICENSE"] = licence
    windows = release_piece(
        repository, tag, f"{top}.zip", WINDOWS, take=take, markers=["ffmpeg.exe", "ffprobe.exe"]
    )
    windows["disk"] = disk_size(open_zip(windows["url"], windows["size"]), take.__contains__)
    repository, tag, top = FFMPEG_LINUX
    take = {f"{top}/bin/{name}": name for name in ("ffmpeg", "ffprobe")}
    take[f"{top}/LICENSE.txt"] = licence
    linux = release_piece(
        repository, tag, f"{top}.tar.xz", LINUX, take=take, markers=["ffmpeg", "ffprobe"]
    )
    linux["disk"] = unpacked_xz(linux["url"], linux["size"])
    pieces = [windows, linux]
    for system, build in ((MAC_ARM, "darwin-arm64"), (MAC_INTEL, "darwin-x64")):
        for source, name in (
            (f"ffmpeg-{build}", "ffmpeg"),
            (f"ffprobe-{build}", "ffprobe"),
            (f"{build}.LICENSE", licence),
        ):
            piece = release_piece(*FFMPEG_MAC, source, system, markers=[name], kind="file")
            piece["disk"] = on_disk(piece["size"])
            piece["optional" if name == licence else "executable"] = True
            pieces.append(piece)
    return {
        "systems": SYSTEMS,
        "watch": [
            {"github": FFMPEG_WINDOWS[0], "tag": FFMPEG_WINDOWS[1], "systems": [WINDOWS]},
            {
                "github": FFMPEG_MAC[0],
                "tag": FFMPEG_MAC[1],
                "systems": [MAC_ARM, MAC_INTEL],
            },
        ],
        "pieces": pieces,
    }


def rhubarb() -> dict:
    repository, tag, top = RHUBARB
    pieces = []
    for system in SYSTEMS:
        folder = f"{top}-{ {'w': 'Windows', 'm': 'macOS', 'l': 'Linux'}[system[0]] }"
        program = "rhubarb.exe" if system == WINDOWS else "rhubarb"
        piece = release_piece(
            repository,
            tag,
            f"{folder}.zip",
            system,
            take={f"{folder}/": "rhubarb/"},
            markers=[f"rhubarb/{program}", "rhubarb/res/sphinx/cmudict-en-us.dict"],
        )
        piece["disk"] = disk_size(open_zip(piece["url"], piece["size"]))
        pieces.append(piece)
    return {
        "systems": SYSTEMS,
        "watch": [{"github": repository, "tag": tag}],
        "pieces": pieces,
    }


def camera_model(url: str, sha256: str) -> dict:
    size, name = size_of(url), url.rsplit("/", 1)[1]
    model = {"kind": "file", "name": name, "url": url, "size": size, "sha256": sha256}
    return {**model, "disk": on_disk(size), "markers": [name]}


def mediapipe_face() -> dict:
    needed = in_parallel(lambda r: package_pieces(r, (WINDOWS,)), FACE_PACKAGES)
    extras = in_parallel(lambda r: package_pieces(r, (WINDOWS,)), FACE_EXTRAS)
    return {
        "systems": [WINDOWS],
        "pieces": [
            *(camera_model(*each) for each in CAMERA_MODELS),
            *needed,
            *({**piece, "optional": True} for piece in extras),
        ],
    }


def phone_camera() -> dict:
    piece = release_piece(*SCRCPY, WINDOWS, kind="file", markers=["scrcpy-server"])
    return {
        "systems": [WINDOWS],
        "watch": [{"github": SCRCPY[0], "tag": SCRCPY[1]}],
        "pieces": [{**piece, "disk": on_disk(piece["size"])}],
    }


def adb() -> dict:
    size = size_of(ADB)
    take = {f"platform-tools/{name}": name for name in ADB_FILES}
    known = {"sha256": sha256_of(ADB)} if WHOLE_FILES else zip_list_fingerprint(ADB, size)
    piece = {"kind": "archive", "name": ADB.rsplit("/", 1)[1], "url": ADB, "size": size}
    piece |= known | {"take": take, "markers": [n for n in ADB_FILES if n != "NOTICE.txt"]}
    piece["disk"] = disk_size(open_zip(ADB, size), take.__contains__)
    return {"systems": [WINDOWS], "pieces": [piece]}


ITEMS = {
    "engine": engine,
    "qwen3-tts-1.7b": lambda: voice_model("qwen3-tts-1.7b", QWEN_PACKAGES),
    "omnivoice": lambda: voice_model("omnivoice", OMNIVOICE_PACKAGES),
    "faster-whisper-large-v3": lambda: speech_model("faster-whisper-large-v3"),
    "faster-whisper-small": lambda: speech_model("faster-whisper-small"),
    "ffmpeg": ffmpeg,
    "rhubarb": rhubarb,
    "mediapipe-face": mediapipe_face,
    "phone-camera": phone_camera,
    "adb": adb,
}


def main() -> None:
    chosen = [word for word in sys.argv[1:] if not word.startswith("--")] or list(ITEMS)
    TARGET.mkdir(exist_ok=True)
    for item in chosen:
        print(item)
        data = ITEMS[item]()
        text = json.dumps(data, indent=1) + "\n"
        (TARGET / f"{item}.json").write_text(text, encoding="utf-8", newline="\n")
        for system in data["systems"]:
            pieces = [p for p in data["pieces"] if system in p.get("systems", SYSTEMS)]
            size, disk = (sum(p[key] for p in pieces) for key in ("size", "disk"))
            print(f"  {system}: {len(pieces)} files, {size:,} bytes, {disk:,} on the drive")


if __name__ == "__main__":
    main()
