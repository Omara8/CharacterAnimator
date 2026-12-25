"""PyInstaller recipe for one folder with the program (Windows, Linux) or an .app (macOS).

Run it from the project folder: python -m PyInstaller --noconfirm packaging/characteranimator.spec
"""

import sys
from importlib import metadata
from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

HERE = Path(SPECPATH)
ROOT = HERE.parent
SOURCE = ROOT / "src" / "characteranimator"
BUILD = ROOT / "build"
sys.path.insert(0, str(HERE))

import icons
import licences
from self_check import FACE_TRACKING_NEEDS

NAME = "CharacterAnimator"
VERSION = metadata.version("characteranimator")
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

datas = [
    (str(ROOT / "pipeline_defs"), "pipeline_defs"),
    (str(ROOT / "docs" / "3D_CHARACTER_GUIDE.md"), "docs"),
    # Run by the voice engine's own Python, so it has to be a file.
    (str(SOURCE / "voices" / "speaking_worker.py"), "characteranimator/voices"),
    # Read to notice that the drawing code has changed.
    (str(SOURCE / "figure" / "*.py"), "characteranimator/figure"),
    (str(licences.collect(BUILD / "licences")), "licences"),
]
datas += collect_data_files("characteranimator") + collect_data_files("faster_whisper")
# The app shows the names, versions and licences of its parts.
for part in ["characteranimator", *licences.packed_parts()]:
    datas += copy_metadata(part)

binaries = collect_dynamic_libs("ctranslate2")
if IS_WINDOWS:
    binaries += collect_dynamic_libs("SpoutGL")

wanted = ["glcontext.wgl", "glcontext.x11", "glcontext.egl", "glcontext.darwin"]
hiddenimports = [name for name in wanted if find_spec(name)]
hiddenimports += ["glcontext", "importlib.machinery", "importlib.util", "self_check"]
hiddenimports += collect_submodules("characteranimator")
if IS_WINDOWS:
    hiddenimports += ["SpoutGL", *FACE_TRACKING_NEEDS]

analysis = Analysis(
    [str(HERE / "start.py")],
    pathex=[str(HERE), str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    runtime_hooks=[str(HERE / "prepare.py")],
    excludes=["av", "tkinter", "pytest", "_pytest", "IPython", "matplotlib", "torch"],
)

# Names the folder on the computer that builds the program. Nothing reads it.
analysis.datas = [each for each in analysis.datas if Path(each[0]).name != "direct_url.json"]

if sys.platform.startswith("linux"):
    python = [Path(sys.prefix), Path(sys.base_prefix)]
    ours = tuple(str(place) for place in [ROOT, *python, *(each.resolve() for each in python)])
    of_the_system = [
        source
        for _, source, kind in analysis.binaries
        if kind != "SYMLINK" and not source.startswith(ours)
    ]
    for package, text in licences.system_licences(of_the_system).items():
        analysis.datas.append((f"licences/system/{package}.txt", str(text), "DATA"))


def version_words():
    """What Windows shows about the program."""
    from PyInstaller.utils.win32 import versioninfo as info

    numbers = tuple(int(part) for part in VERSION.split(".")[:3]) + (0,)
    words = {
        "CompanyName": NAME,
        "FileDescription": NAME,
        "FileVersion": VERSION,
        "InternalName": NAME,
        "OriginalFilename": f"{NAME}.exe",
        "ProductName": NAME,
        "ProductVersion": VERSION,
    }
    shown = [info.StringStruct(name, text) for name, text in words.items()]
    return info.VSVersionInfo(
        ffi=info.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            info.StringFileInfo([info.StringTable("040904B0", shown)]),
            info.VarFileInfo([info.VarStruct("Translation", [0x409, 1200])]),
        ],
    )


program = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name=NAME,
    console=False,
    icon=str(icons.ICON) if IS_WINDOWS else None,
    version=version_words() if IS_WINDOWS else None,
)
folder = COLLECT(program, analysis.binaries, analysis.datas, name=NAME)
if IS_MAC:
    BUNDLE(
        folder,
        name=f"{NAME}.app",
        icon=str(icons.write_icon(BUILD / f"{NAME}.icns")),
        bundle_identifier="io.github.characteranimator",
        version=VERSION,
        info_plist={"LSMinimumSystemVersion": "14.0", "NSHighResolutionCapable": True},
    )
