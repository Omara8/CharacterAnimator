"""Puts the real stages and the manifest together."""

from pathlib import Path

from characteranimator.character_kind import CharacterKind, kind_of
from characteranimator.core.manifest import Manifest, load_manifest
from characteranimator.core.registry import Registry
from characteranimator.places import PROGRAM_ROOT
from characteranimator.stages.acting import Acting
from characteranimator.stages.animation_director import AnimationDirector
from characteranimator.stages.exporter import Exporter
from characteranimator.stages.figure_filming import (
    OverlayExporter,
    OverlayFilming,
    SceneFilming,
)
from characteranimator.stages.finished_sound import FinishedSound
from characteranimator.stages.puppet_renderer import PuppetRendererStage
from characteranimator.stages.timing_analyzer import TimingAnalyzer
from characteranimator.stages.voice_source import VoiceSource

MANIFESTS = {
    CharacterKind.MODEL: PROGRAM_ROOT / "pipeline_defs" / "character_3d.yaml",
    CharacterKind.PUPPET: PROGRAM_ROOT / "pipeline_defs" / "puppet_2d.yaml",
}


def build_registry() -> Registry:
    registry = Registry()
    registry.register("voice_source", VoiceSource)
    registry.register("timing_analyzer", TimingAnalyzer)
    registry.register("animation_director", AnimationDirector)
    registry.register("puppet_renderer", PuppetRendererStage)
    registry.register("finished_sound", FinishedSound)
    registry.register("exporter", Exporter)
    registry.register("acting", Acting)
    registry.register("overlay_filming", OverlayFilming)
    registry.register("scene_filming", SceneFilming)
    registry.register("overlay_exporter", OverlayExporter)
    return registry


def pipeline_for(character: Path | None) -> Manifest:
    """The stages for a character folder. Without a usable one, those of a 3D character."""
    kind = kind_of(character) if character else None
    return load_manifest(MANIFESTS[kind or CharacterKind.MODEL])
