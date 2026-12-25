"""Asks Streamlabs Desktop, over its own channel on this PC, about its eye and its microphone."""

import json
from itertools import count

from characteranimator.service.client import SENDER

PIPE = r"\\.\pipe\slobs"
SCENES, SOURCES, COLLECTIONS = "ScenesService", "SourcesService", "SceneCollectionsService"
NEWS = (
    (SCENES, "itemUpdated"),
    (SCENES, "itemAdded"),
    (SCENES, "itemRemoved"),
    (SCENES, "sceneRemoved"),
    (COLLECTIONS, "collectionSwitched"),
)
CHUNK = 65536
MIC_AUX = 3  # the place of that input among the sounds that every scene has


class StreamlabsGone(Exception):
    """It is closed, or it does not answer as expected."""


class Streamlabs:
    def __init__(self, pipe: str = PIPE):
        """Raises StreamlabsGone while Streamlabs is not open."""
        self._numbers = count(1)
        self._unread = b""
        self._eyes: dict[str, bool] = {}  # item -> whether its eye was open
        try:
            self._pipe = open(pipe, "r+b", buffering=0)  # noqa: SIM115 - open until `close`
        except OSError as error:
            raise StreamlabsGone from error
        try:
            for service, event in NEWS:
                self._ask(service, event)
        except StreamlabsGone:
            self.close()
            raise

    def close(self) -> None:
        self._pipe.close()

    def shows_the_character(self) -> bool | None:
        """Whether the eye of its source is open in any scene. None when it has no source."""
        ours = {
            source["sourceId"]
            for source in self._ask(SOURCES, "getSources")
            if self._is_ours(source)
        }
        items = [node for scene in self._ask(SCENES, "getScenes") for node in scene["nodes"]]
        self._eyes = {item["id"]: item["visible"] for item in items if "visible" in item}
        eyes = [item["visible"] for item in items if item.get("sourceId") in ours]
        return any(eyes) if eyes else None

    def microphone(self) -> str | None:
        """Windows' id of the Mic/Aux input, or "default". None when it is switched off there."""
        for source in self._ask(SOURCES, "getSources"):
            if source.get("channel") == MIC_AUX and source["type"] == "wasapi_input_capture":
                return self._settings(source).get("device_id")
        return None

    def wait_for_change(self) -> None:
        """Returns when an eye may have changed. Moving or resizing an item does not count."""
        while True:
            news = self._next_message().get("result")
            if isinstance(news, dict) and news.get("_type") == "EVENT" and self._matters(news):
                return

    def _matters(self, news: dict) -> bool:
        item = news.get("data")
        if not isinstance(item, dict) or "visible" not in item:
            return True
        return self._eyes.get(item["id"]) != item["visible"]

    def _is_ours(self, source: dict) -> bool:
        if source["type"] != "spout_capture":
            return False
        return self._settings(source).get("spoutsenders") == SENDER

    def _settings(self, source: dict) -> dict:
        return self._ask(f'Source["{source["sourceId"]}"]', "getSettings")

    def _ask(self, resource: str, method: str):
        number = next(self._numbers)
        question = {
            "jsonrpc": "2.0",
            "id": number,
            "method": method,
            "params": {"resource": resource, "args": []},
        }
        try:
            self._pipe.write(json.dumps(question).encode() + b"\n")
        except OSError as error:
            raise StreamlabsGone from error
        while True:  # news that comes in between is older than the answer
            answer = self._next_message()
            if answer.get("id") == number:
                if "result" not in answer:
                    raise StreamlabsGone(answer.get("error"))
                return answer["result"]

    def _next_message(self) -> dict:
        while b"\n" not in self._unread:
            try:
                more = self._pipe.read(CHUNK)
            except OSError as error:
                raise StreamlabsGone from error
            if not more:
                raise StreamlabsGone
            self._unread += more
        line, self._unread = self._unread.split(b"\n", 1)
        return json.loads(line)
