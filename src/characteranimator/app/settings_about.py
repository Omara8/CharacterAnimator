"""The app's version, and the open-source parts it is built from."""

import re
from dataclasses import dataclass
from importlib import metadata

APP = "characteranimator"
LICENCE_CLASSIFIER = "License :: OSI Approved :: "


@dataclass(frozen=True)
class Part:
    name: str
    version: str
    licence: str


def app_version() -> str:
    return metadata.version(APP)


def open_source_parts() -> list[Part]:
    """What each part says about itself. A part that is not installed is left out."""
    parts = []
    for requirement in metadata.requires(APP) or []:
        name = re.match(r"[\w.-]+", requirement).group()
        try:
            details = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            continue
        parts.append(Part(name, details["Version"], _licence(details)))
    return parts


def _licence(details: metadata.PackageMetadata) -> str:
    """Some parts put their whole licence in the short field, so only its first line is used."""
    short = details.get("License-Expression") or details.get("License")
    if short:
        return short.strip().splitlines()[0]
    classifiers = details.get_all("Classifier") or []
    named = [c for c in classifiers if c.startswith(LICENCE_CLASSIFIER)]
    return named[0].removeprefix(LICENCE_CLASSIFIER) if named else "See its own website"
