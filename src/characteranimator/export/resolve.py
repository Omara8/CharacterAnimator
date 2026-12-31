"""Talks to a running DaVinci Resolve through its scripting interface."""

import importlib
import os
import sys
from pathlib import Path

from characteranimator.export.resolve_places import resolve_places

NO_ANSWER = (
    "DaVinci Resolve did not answer. The free version never lets another program in. With the paid "
    "Studio version, open Resolve first and check Preferences > System > General > External "
    "scripting using"
)


def connect(module_folder: Path | None = None) -> tuple[object | None, str]:
    """The running Resolve, or None and the reason it could not be reached."""
    places = resolve_places()
    folder = module_folder or Path(places.modules)
    if not (folder / "DaVinciResolveScript.py").is_file():
        return None, f"Resolve's scripting module was not found in {folder}"
    os.environ.setdefault("RESOLVE_SCRIPT_API", str(folder.parent))
    os.environ.setdefault("RESOLVE_SCRIPT_LIB", str(places.library))
    if str(folder) not in sys.path:
        sys.path.append(str(folder))
    try:
        module = importlib.import_module("DaVinciResolveScript")
        app = module.scriptapp("Resolve")
    except Exception as error:  # Resolve's own library raises assorted exception types
        return None, f"Resolve's scripting library could not be loaded: {error}"
    if app is None:
        return None, NO_ANSWER
    return app, ""


def edition(app: object) -> str:
    return str(app.GetProductName())


def import_into_new_project(app: object, project_name: str, timeline: Path) -> str:
    """Create a project and import the timeline. Returns '' on success, else the reason."""
    manager = app.GetProjectManager()
    project = manager.CreateProject(project_name)
    if project is None:
        return f"Resolve would not create a project named '{project_name}' (the name may be taken)"
    return _import(project, project_name, timeline)


def add_to_open_timeline(app: object, name: str, avatar: Path, voice: Path) -> str:
    """Put the character and the voice on new tracks of the open timeline, from its start.

    Clips that are already there are not touched. Returns '' on success, else the reason.
    """
    project = app.GetProjectManager().GetCurrentProject()
    if project is None:
        return "No project is open in Resolve"
    timeline = project.GetCurrentTimeline()
    if timeline is None:
        return "No timeline is open in Resolve"
    pool, added = project.GetMediaPool(), []
    for kind, file in (("video", avatar), ("audio", voice)):
        reason = _add_on_new_track(pool, timeline, kind, name, file, added)
        if reason:
            for added_kind, index in reversed(added):
                timeline.DeleteTrack(added_kind, index)
            return reason
    return ""


MEDIA_TYPES = {"video": 1, "audio": 2}  # Resolve then leaves out the file's other half


def _add_on_new_track(
    pool: object, timeline: object, kind: str, name: str, file: Path, added: list[tuple[str, int]]
) -> str:
    """Notes the track in `added` as soon as it exists, so that a failure can be undone."""
    clips = pool.ImportMedia([str(file)])
    if not clips:
        return f"Resolve could not read {file.name}"
    track_made = timeline.AddTrack(kind, "mono") if kind == "audio" else timeline.AddTrack(kind)
    if not track_made:
        return f"Resolve would not add a new {kind} track"
    index = timeline.GetTrackCount(kind)
    added.append((kind, index))
    timeline.SetTrackName(kind, index, name)
    clip = {
        "mediaPoolItem": clips[0],
        "trackIndex": index,
        "recordFrame": timeline.GetStartFrame(),
        "mediaType": MEDIA_TYPES[kind],
    }
    return "" if pool.AppendToTimeline([clip]) else f"Resolve would not place {file.name}"


def _import(project: object, timeline_name: str, timeline: Path) -> str:
    imported = project.GetMediaPool().ImportTimelineFromFile(
        str(timeline), {"timelineName": timeline_name, "importSourceClips": True}
    )
    return "" if imported else "Resolve could not import the timeline file"
