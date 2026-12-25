"""Checks for the external programs: FFmpeg, ffprobe, ffplay, Rhubarb and DaVinci Resolve."""

import sys
from collections.abc import Callable
from pathlib import Path

from characteranimator.core.tools import (
    FoundTool,
    ToolPathError,
    first_line,
    locate,
    run_tool,
)
from characteranimator.doctor.status import CheckResult, Status, fix_by_hand
from characteranimator.export.resolve_places import resolve_places

Verifier = Callable[[FoundTool], str | None]

IS_WINDOWS = sys.platform == "win32"
GOOD_BUILD = " (the gyan.dev 'essentials' build does)" if IS_WINDOWS else ""
FFMPEG_FIX = fix_by_hand(
    f"Install an FFmpeg build that includes the prores_ks encoder{GOOD_BUILD}. "
    "Put ffmpeg in the project bin/ folder or on PATH, or set tools.ffmpeg in "
    "config.yaml"
)


def _where(found: FoundTool) -> str:
    return f"{found.path} (found in {found.source})"


def _check_command_tool(
    label: str,
    name: str,
    *,
    required: bool,
    configured: str | None,
    project_root: Path,
    version_argument: str,
    missing_fix: str,
    verify: Verifier | None = None,
    verify_fix: str = "",
) -> CheckResult:
    try:
        found = locate(name, configured, project_root)
    except ToolPathError as error:
        return CheckResult(label, Status.MISSING, required, "", str(error), missing_fix)
    if found is None:
        return CheckResult(label, Status.MISSING, required, "", "", missing_fix)
    output = run_tool(found.path, version_argument)
    if output is None:
        detail = f"Found, but running it with {version_argument} failed."
        return CheckResult(
            label, Status.NOT_FULLY_READY, required, _where(found), detail, missing_fix
        )
    version = first_line(output)
    problem = verify(found) if verify else None
    if problem:
        return CheckResult(
            label,
            Status.NOT_FULLY_READY,
            required,
            _where(found),
            f"{version}. {problem}",
            verify_fix,
        )
    return CheckResult(label, Status.READY, required, _where(found), version)


def _has_prores_encoder(found: FoundTool) -> str | None:
    encoders = run_tool(found.path, "-hide_banner", "-encoders")
    if encoders is not None and "prores_ks" in encoders:
        return None
    return "The prores_ks encoder is missing, so ProRes 4444 video cannot be written."


def _has_rhubarb_data(found: FoundTool) -> str | None:
    if (found.path.parent / "res").is_dir():
        return None
    return "The res folder is missing next to the program, so it cannot find its speech data."


def check_ffmpeg(configured: str | None, project_root: Path) -> CheckResult:
    return _check_command_tool(
        "FFmpeg (video encoder)",
        "ffmpeg",
        required=True,
        configured=configured,
        project_root=project_root,
        version_argument="-version",
        missing_fix=FFMPEG_FIX,
        verify=_has_prores_encoder,
        verify_fix=FFMPEG_FIX,
    )


def check_ffprobe(configured: str | None, project_root: Path) -> CheckResult:
    return _check_command_tool(
        "ffprobe (video inspector)",
        "ffprobe",
        required=True,
        configured=configured,
        project_root=project_root,
        version_argument="-version",
        missing_fix=fix_by_hand(
            "ffprobe comes in the same download as FFmpeg. Put it next to ffmpeg, or set "
            "tools.ffprobe in config.yaml"
        ),
    )


def check_ffplay(configured: str | None, project_root: Path) -> CheckResult:
    return _check_command_tool(
        "ffplay (quick preview player)",
        "ffplay",
        required=False,
        configured=configured,
        project_root=project_root,
        version_argument="-version",
        missing_fix=(
            "Only the quick preview needs it. The full FFmpeg download normally includes ffplay. "
            "Put it next to ffmpeg, or set tools.ffplay in config.yaml"
        ),
    )


def check_rhubarb(configured: str | None, project_root: Path) -> CheckResult:
    return _check_command_tool(
        "Rhubarb (mouth-shape finder)",
        "rhubarb",
        required=True,
        configured=configured,
        project_root=project_root,
        version_argument="--version",
        missing_fix=fix_by_hand(
            "Download Rhubarb Lip Sync 1.14.0 from its GitHub releases and extract the whole zip "
            "into the project bin/rhubarb folder, or set tools.rhubarb in config.yaml"
        ),
        verify=_has_rhubarb_data,
        verify_fix=fix_by_hand(
            "Extract the whole Rhubarb zip, and keep the res folder next to the program"
        ),
    )


def _is_program(path: Path) -> bool:
    """On macOS an app is a folder."""
    return path.is_file() or (path.suffix == ".app" and path.is_dir())


def check_resolve(configured: str | None) -> CheckResult:
    label = "DaVinci Resolve"
    usual = resolve_places().program
    fix = f"Install DaVinci Resolve, or set tools.resolve in config.yaml to its {usual.name}"
    path = Path(configured or usual)
    if not _is_program(path):
        return CheckResult(label, Status.MISSING, False, "", "", fix)
    detail = (
        "Installed. Sending a video straight into it needs the paid Studio version, open; "
        "when it does not, the export makes files instead."
    )
    return CheckResult(label, Status.READY, False, str(path), detail)
