"""Joins the parts of the page for videos with several characters."""

from collections.abc import Callable
from pathlib import Path

from characteranimator.ai_folder import AiFolder
from characteranimator.app.camera_library import CameraLibrary
from characteranimator.app.services import AppServices
from characteranimator.app.settings_store import SettingsStore
from characteranimator.app.video_choices import VideoChoices
from characteranimator.app.voice_library import VoiceLibrary
from characteranimator.app.voice_presets import PresetLibrary
from characteranimator.window.apart_scripts import ApartScripts, VoiceLine
from characteranimator.window.background import Background
from characteranimator.window.faces import Faces
from characteranimator.window.job_bar import JobEvents
from characteranimator.window.layer_look import LayerLook
from characteranimator.window.layer_preview import LayerPreview
from characteranimator.window.layered_make_tab import LayeredMakeTab
from characteranimator.window.layered_needs import LayeredNeeds
from characteranimator.window.layered_page import LayeredPage
from characteranimator.window.layered_script_tab import LayeredScriptTab
from characteranimator.window.layers_tab import LayersTab
from characteranimator.window.models_work import ModelWork
from characteranimator.window.needs_card import NeedsCard
from characteranimator.window.open_layers import OpenLayers
from characteranimator.window.preview_tab import PreviewTab
from characteranimator.window.script_tab import ScriptTab
from characteranimator.window.shared_script_tab import SharedScriptTab
from characteranimator.window.style_tab import StyleTab
from characteranimator.window.try_sound import TrySound


def build_layered_page(
    services: AppServices,
    settings: SettingsStore,
    project_root: Path,
    find_ai_folder: Callable[[], AiFolder],
    events: JobEvents,
    models: ModelWork,
    background: Background,
    faces: Faces,
    sound: TrySound,
) -> LayeredPage:
    """`sound` plays the voices. Whoever made it closes it when the window goes."""
    videos, characters, jobs = services.videos, services.characters, services.jobs
    choices = VideoChoices(videos, settings)
    cameras = CameraLibrary(settings)
    voices, presets = VoiceLibrary(project_root), PresetLibrary(settings)
    layers = OpenLayers(services.layered, characters, cameras, settings)
    needs = LayeredNeeds(layers, find_ai_folder)
    of_layer = NeedsCard(needs.of_layer, models)
    of_video = NeedsCard(lambda _video: needs.of_video(), models)
    return LayeredPage(
        layers,
        needs,
        LayersTab(layers, settings, voices, presets, jobs, events, faces, background),
        LayeredScriptTab(
            layers,
            jobs,
            SharedScriptTab(videos, layers),
            ApartScripts(
                layers,
                ScriptTab(videos, layers.extra_tags),
                VoiceLine(layers, voices, presets, sound),
                faces,
            ),
        ),
        LayerLook(layers, StyleTab(choices, characters, cameras), faces),
        LayerPreview(
            layers, PreviewTab(videos, choices, jobs, events, background, of_layer), faces
        ),
        LayeredMakeTab(layers, jobs, events, background, faces, needs, of_video),
        [of_layer, of_video],
    )
