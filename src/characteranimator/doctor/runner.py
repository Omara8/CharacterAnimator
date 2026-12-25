"""Runs every doctor check, in the order they are shown."""

from pathlib import Path

from characteranimator.ai_folder import ai_folder
from characteranimator.config import speech_settings, tool_paths
from characteranimator.doctor.speech import check_speech_acceleration, check_speech_model
from characteranimator.doctor.status import CheckResult
from characteranimator.doctor.system import (
    check_graphics,
    check_graphics_memory,
    check_libraries,
    check_python,
    check_resources,
)
from characteranimator.doctor.tool_checks import (
    check_ffmpeg,
    check_ffplay,
    check_ffprobe,
    check_resolve,
    check_rhubarb,
)
from characteranimator.doctor.voice_engine import check_voice_engine


def run_all(config: dict, project_root: Path) -> list[CheckResult]:
    tools, speech = tool_paths(config), speech_settings(config)
    folder = ai_folder(config, project_root)
    graphics_result, graphics = check_graphics()
    return [
        check_python(),
        check_libraries(),
        graphics_result,
        check_graphics_memory(graphics, tools.get("nvidia-smi"), project_root),
        check_resources(project_root),
        check_ffmpeg(tools.get("ffmpeg"), project_root),
        check_ffprobe(tools.get("ffprobe"), project_root),
        check_ffplay(tools.get("ffplay"), project_root),
        check_rhubarb(tools.get("rhubarb"), project_root),
        check_speech_model(speech, folder),
        check_speech_acceleration(speech, folder),
        check_resolve(tools.get("resolve")),
        check_voice_engine(folder),
    ]
