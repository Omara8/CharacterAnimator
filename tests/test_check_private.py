"""The check that nothing private is published, on made-up files."""

import importlib.util
import marshal
import struct
import subprocess
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("check_private", ROOT / "packaging/check_private.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

# In parts, so that the check does not find them here.
ADDRESS = "somebody" + "@" + "mail.test"
USER_FOLDER = "C:\\Users\\" + "Somebody\\notes.txt"
PRIVATE = {
    ADDRESS: "an email address",
    USER_FOLDER: "the folder of a Windows user",
}


def packed(**modules: object) -> bytes:
    """A program with these modules inside, put together the way PyInstaller does it."""
    body, listed = b"", [("a_folder", (check.PACKAGE_FOLDER, 17, 0))]
    for name, content in modules.items():
        code = zlib.compress(marshal.dumps(content))
        listed.append((name.replace("__", "."), (0, 17 + len(body), len(code))))
        body += code
    header = check.PACKED_CODE + b"\0" * 4 + struct.pack("!i", 17 + len(body))
    return b"MZ starter" + header.ljust(17, b"\0") + body + marshal.dumps(listed) + b"end"


@pytest.fixture
def build(tmp_path):
    (tmp_path / "Program.exe").write_bytes(packed(characteranimator__cli="fine"))
    return tmp_path


@pytest.mark.parametrize(("text", "what"), PRIVATE.items())
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16-le"])
def test_each_private_thing_is_found_in_plain_and_in_wide_letters(text, what, encoding):
    assert check.own_problems(f"before {text} after".encode(encoding)) == {what}


@pytest.mark.parametrize(
    "text",
    [
        USER_FOLDER.replace("\\", "/"),
        USER_FOLDER.replace("\\", "\\\\"),
        USER_FOLDER.replace("C:", "/c").replace("\\", "/"),
    ],
)
def test_a_user_folder_is_found_however_it_is_written(text):
    assert check.own_problems(text.encode()) == {"the folder of a Windows user"}


@pytest.mark.parametrize(
    "text",
    [
        "noreply@github.com",
        "1234+name@users.noreply.github.com",
        "ada@example.com",
        "actions/checkout@v7.0.1",
        "icon@2x.png",
        r"C:\Users\Public\Videos",
        r"C:\Users\<name>\Videos",
        r"%LOCALAPPDATA%\CharacterAnimator",
    ],
)
def test_what_names_nobody_is_fine(text):
    assert check.own_problems(text.encode()) == set()


def test_libraries_may_name_their_makers_but_not_this_computer(tmp_path):
    home = tmp_path / "Somebody"
    assert check.library_problems(f"{ADDRESS} {USER_FOLDER}".encode(), home) == set()
    assert check.library_problems(str(home / "file").encode(), home)
    assert check.library_problems(str(home).encode() + b"-else/file", home) == set()
    machine = tmp_path / "runneradmin"
    assert check.library_problems(str(machine / "file").encode(), machine) == set()


def test_personal_files_and_models_are_named(tmp_path):
    for name in ("puppets/ada/picture.png", "config.yaml", "clip.wav", "ffmpeg.exe", "fine.txt"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("words")
    found = {where for where, _ in check.build_problems(tmp_path)} - {str(tmp_path)}
    assert found == {"puppets/ada/picture.png", "config.yaml", "clip.wav", "ffmpeg.exe"}


def test_the_code_inside_a_program_is_read(build):
    assert list(check.build_problems(build)) == []
    code = packed(characteranimator__cli=ADDRESS, numpy__core=ADDRESS)
    (build / "Program.exe").write_bytes(code)
    assert list(check.build_problems(build)) == [
        ("Program.exe: characteranimator.cli", "an email address")
    ]


@pytest.mark.parametrize(
    "source",
    [
        f"def write():\n    return {ADDRESS!r}",
        f"def write():\n    return {ADDRESS.encode()!r}",
        f'def write():\n    """Ask {ADDRESS}."""',
        f"class Letter:\n    def write(self, to=({ADDRESS!r}, 1)):\n        return to",
        f"def write(to):\n    return to in {{{ADDRESS!r}, 'nobody'}}",
        f"def write(to):\n    return f'{{to}} or {ADDRESS}'",
    ],
)
def test_an_address_is_found_wherever_the_code_keeps_it(build, source):
    code = compile(source, "letter.py", "exec")
    (build / "Program.exe").write_bytes(packed(characteranimator__letter=code))
    assert list(check.build_problems(build)) == [
        ("Program.exe: characteranimator.letter", "an email address")
    ]


def test_instructions_that_look_like_an_address_are_not_one(build):
    code = compile("def write():\n    return 1", "letter.py", "exec")
    code = code.replace(co_linetable=ADDRESS.encode())
    assert check.own_problems(marshal.dumps(code))
    (build / "Program.exe").write_bytes(packed(characteranimator__letter=code))
    assert list(check.build_problems(build)) == []


def test_a_program_that_cannot_be_read_is_not_called_clean(build):
    (build / "Program.exe").write_bytes(b"MZ" + check.PACKED_CODE + b"by chance")
    assert [what for _, what in check.build_problems(build)] == [
        "the packed Python code was not found, so it could not be checked"
    ]


def test_what_is_found_is_never_shown(build, capsys):
    (build / "docs").mkdir()
    (build / "docs/guide.md").write_text("\n".join(PRIVATE))
    assert check.main(["--build", str(build)]) == 1
    shown = capsys.readouterr().out
    assert "docs/guide.md: an email address" in shown
    assert not any(text in shown for text in PRIVATE)


def test_a_clean_program_passes_and_a_missing_one_does_not(build, capsys):
    assert check.main(["--build", str(build)]) == 0
    assert check.main(["--build", str(build / "nothing")]) == 2
    assert "is not a folder" in capsys.readouterr().out


def test_without_git_the_personal_folders_are_left_out(tmp_path):
    for name in ("src/app.py", "puppets/ada/rig.json", "config.yaml"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(USER_FOLDER)
    assert list(check.source_problems(tmp_path)) == [("src/app.py", "the folder of a Windows user")]


def test_only_the_named_samples_may_be_published(tmp_path):
    (tmp_path / "samples").mkdir()
    for name in (*check.PUBLIC_SAMPLES, "samples/other.glb", "sample_boy.glb"):
        (tmp_path / name).write_text("words")
    assert {where for where, _ in check.source_problems(tmp_path)} == {
        "samples/other.glb",
        "sample_boy.glb",
    }


def test_text_inside_a_sample_is_read_but_chance_letters_are_not(tmp_path):
    sample = tmp_path / "samples/sample_boy.glb"
    sample.parent.mkdir()
    sample.write_bytes(b"\xbe$7" + b"@" + b"g.gP\xd2")
    assert list(check.source_problems(tmp_path)) == []
    sample.write_bytes(b"\xbe" + ADDRESS.encode() + b"\xd2")
    assert list(check.source_problems(tmp_path)) == [("samples/sample_boy.glb", "an email address")]


def test_commit_messages_are_read_but_their_makers_may_be_seen(tmp_path):
    def git(*words: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *words], check=True, capture_output=True)

    def commit(message: str) -> None:
        maker = ("-c", "user.name=Somebody", "-c", f"user.email={ADDRESS}")
        git(*maker, "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", message)

    git("init")
    commit("Fine")
    assert list(check.git_problems(tmp_path)) == []
    commit(f"Thanks to {ADDRESS}")
    assert list(check.git_problems(tmp_path)) == [("a commit message", "an email address")]


def test_nothing_private_is_in_this_project():
    assert list(check.source_problems(ROOT)) == []
