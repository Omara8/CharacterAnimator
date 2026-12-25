"""What this PC needs to make videos, in words for people, and how to point the app at it."""

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from characteranimator.ai_folder import SETTING, ai_folder
from characteranimator.app.errors import AppError
from characteranimator.app.health_words import HealthWords, health_words
from characteranimator.app.settings_store import SettingsStore
from characteranimator.config import speech_settings, tool_paths
from characteranimator.doctor.speech import check_speech_acceleration, check_speech_model
from characteranimator.doctor.status import CheckResult, Status
from characteranimator.doctor.system import check_graphics
from characteranimator.doctor.tool_checks import (
    check_ffmpeg,
    check_ffprobe,
    check_resolve,
    check_rhubarb,
)
from characteranimator.doctor.voice_engine import check_voice_engine

# Given the settings and the project folder, looks at everything one item is made of.
Checks = Callable[[dict, Path], list[CheckResult]]


class PlaceKind(Enum):
    PROGRAM = "program"
    FOLDER = "folder"


@dataclass(frozen=True)
class Place:
    """Where the user can point to when the app did not find an item by itself."""

    kind: PlaceKind
    setting: str
    companions: dict[str, str] = field(default_factory=dict)  # setting: file beside the program


@dataclass(frozen=True)
class HealthItem:
    key: str
    title: str
    purpose: str
    required: bool
    checks: Checks
    when_missing: str
    when_not_ready: str
    place: Place | None = None
    download_page: str = ""


@dataclass(frozen=True)
class HealthReport:
    item: HealthItem
    status: Status
    found: str = ""
    problem: str = ""  # what exactly is wrong, when it was found but cannot be used
    fix: str = ""

    @property
    def blocks_videos(self) -> bool:
        return self.item.required and self.status is not Status.READY


def health_items(words: HealthWords) -> tuple[HealthItem, ...]:
    return (
        HealthItem(
            "graphics",
            "Graphics card and driver",
            "Films the character.",
            True,
            lambda _settings, _root: [check_graphics()[0]],
            words.graphics_fix,
            words.graphics_fix,
        ),
        HealthItem(
            "ffmpeg",
            "FFmpeg and ffprobe",
            "Write and measure the video file.",
            True,
            lambda settings, root: [
                check_ffmpeg(tool_paths(settings).get("ffmpeg"), root),
                check_ffprobe(tool_paths(settings).get("ffprobe"), root),
            ],
            words.ffmpeg_fix,
            words.ffmpeg_fix,
            Place(PlaceKind.PROGRAM, "tools.ffmpeg", {"tools.ffprobe": words.ffprobe_file}),
            words.ffmpeg_page,
        ),
        HealthItem(
            "rhubarb",
            "Rhubarb",
            "Finds the mouth shape for each sound.",
            True,
            lambda settings, root: [check_rhubarb(tool_paths(settings).get("rhubarb"), root)],
            words.rhubarb_missing,
            words.rhubarb_not_ready,
            Place(PlaceKind.PROGRAM, "tools.rhubarb"),
            "https://github.com/DanielSWolf/rhubarb-lip-sync/releases",
        ),
        HealthItem(
            "speech",
            "Speech model",
            "Hears the words in the voice, and when each one is said.",
            True,
            lambda settings, root: [
                check_speech_model(speech_settings(settings), ai_folder(settings, root))
            ],
            words.speech_missing,
            "Press Browse and choose the folder of another faster-whisper model.",
            Place(PlaceKind.FOLDER, "speech.model"),
            "https://huggingface.co/Systran/faster-whisper-small/tree/main",
        ),
        HealthItem(
            "voice_engine",
            "Voice engine",
            "Makes a voice from a script, and starts by itself. "
            "Your own recording works without it.",
            False,
            lambda settings, root: [check_voice_engine(ai_folder(settings, root))],
            words.voice_engine_missing,
            "Put every file of the voice model back in its folder, then press Re-check.",
            Place(PlaceKind.FOLDER, SETTING),
        ),
        HealthItem(
            "speech_on_card",
            "Speech on the graphics card",
            "Hears the words faster. Without it, the processor does it.",
            False,
            lambda settings, root: [
                check_speech_acceleration(speech_settings(settings), ai_folder(settings, root))
            ],
            "Nothing to do: the processor is used.",
            "Nothing to do: the processor is used.",
        ),
        HealthItem(
            "resolve",
            "DaVinci Resolve",
            "Only for sending see-through videos straight into it.",
            False,
            lambda settings, _root: [check_resolve(tool_paths(settings).get("resolve"))],
            "Install it only if you want to edit in it. Exporting to files works without it.",
            "Install it again if it does not start.",
            download_page="https://www.blackmagicdesign.com/products/davinciresolve",
        ),
    )


HEALTH_ITEMS = health_items(health_words())


class HealthService:
    def __init__(self, settings: SettingsStore, project_root: Path):
        self._settings = settings
        self._project_root = project_root

    def check(self, item: HealthItem) -> HealthReport:
        """Slow for some items (it starts programs), so call it away from the window's thread."""
        try:
            self._settings.effective()
            results = item.checks(self._settings.load(), self._project_root)
        except AppError as error:
            return HealthReport(item, Status.NOT_FULLY_READY, problem=str(error), fix=error.fix)
        return _summary(item, results)

    def use_place(self, item: HealthItem, chosen: Path) -> None:
        """Remember where the user says an item is, with the programs that lie beside it."""
        self._settings.change(item.place.setting, str(chosen))
        for setting, file_name in item.place.companions.items():
            if (chosen.parent / file_name).is_file():
                self._settings.change(setting, str(chosen.parent / file_name))


def _summary(item: HealthItem, results: list[CheckResult]) -> HealthReport:
    """An item is as ready as its worst part."""
    worst = max(results, key=lambda result: list(Status).index(result.status))
    found = next((result.found for result in results if result.found), "")
    if worst.status is Status.READY:
        return HealthReport(item, worst.status, found or worst.detail)
    if worst.status is Status.MISSING:
        problem = "" if worst.steps else worst.detail
        return HealthReport(item, worst.status, problem=problem, fix=item.when_missing)
    return HealthReport(item, worst.status, found, _problem(worst), item.when_not_ready)


def _problem(result: CheckResult) -> str:
    """The parts that failed, for a check made of parts; otherwise what the check itself says."""
    if not result.steps:
        return result.detail
    failed = (step for step in result.steps if step.status is not Status.READY)
    return ". ".join(f"{step.name}: {step.note}" for step in failed)


def report_text(reports: list[HealthReport]) -> str:
    """All results as plain text, for pasting into a problem report."""
    lines = []
    for report in reports:
        optional = "" if report.item.required else " (optional)"
        lines.append(f"{report.item.title}{optional}: {report.status.value}")
        lines.extend(f"    {text}" for text in (report.found, report.problem, report.fix) if text)
    return "\n".join(lines)
