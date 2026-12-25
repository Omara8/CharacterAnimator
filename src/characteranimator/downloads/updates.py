"""Asks the makers of an item whether they have published something newer. Needs the internet."""

import json
import urllib.error

from characteranimator.app.errors import AppError
from characteranimator.downloads.catalogue import Plan
from characteranimator.downloads.fetching import NETWORK_ERRORS, open_url

HUGGING_FACE = "https://huggingface.co/api/models/{}/tree/main?recursive=true"
GITHUB = "https://api.github.com/repos/{}/releases/latest"


def has_news(plan: Plan) -> bool:
    return any(_is_newer(place, plan) for place in plan.watch)


def _is_newer(place: dict, plan: Plan) -> bool:
    if "github" in place:
        return _read(GITHUB.format(place["github"]))["tag_name"] != place["tag"]
    published = {
        entry["path"]: entry.get("lfs", entry)["oid"]
        for entry in _read(HUGGING_FACE.format(place["huggingface"]))
    }
    ours = [piece for piece in plan.pieces if piece.kind == "file" and not piece.optional]
    return any(_differs(published.get(piece.name), piece.fingerprint) for piece in ours)


def _differs(published: str | None, known: str) -> bool:
    """Fingerprints of two kinds have different lengths and cannot be compared."""
    return published is None or (len(published) == len(known) and published != known)


def _read(url: str):
    try:
        with open_url(url) as answer:
            return json.loads(answer.read())
    except urllib.error.HTTPError as error:
        raise AppError(f"{url.split('/')[2]} gave no answer", "Try again later") from error
    except (*NETWORK_ERRORS, ValueError) as error:
        raise AppError(
            "The internet cannot be reached", "Check the connection and try again"
        ) from error
