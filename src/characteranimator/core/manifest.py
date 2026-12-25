"""The pipeline manifest: which stages exist, in what order, and what each reads and writes."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, model_validator


class StageDef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    tool: str
    inputs: list[str] = []
    optional_inputs: list[str] = []
    outputs: list[str] = []
    settings: list[str] = []
    human_approval_default: bool = False


class Manifest(BaseModel):
    """Artifact names are file names inside the video folder.

    A name starting with `puppet/` points into the chosen puppet's folder instead; a name that
    ends with `/` stands for every file under that folder.
    """

    model_config = ConfigDict(extra="forbid")

    sources: list[str]
    stages: list[StageDef]

    @model_validator(mode="after")
    def _check_wiring(self) -> "Manifest":
        produced: dict[str, str] = {}
        seen_stages: set[str] = set()
        known = set(self.sources)
        for stage in self.stages:
            if stage.name in seen_stages:
                raise ValueError(f"stage name '{stage.name}' appears twice")
            seen_stages.add(stage.name)
            for artifact in (*stage.inputs, *stage.optional_inputs):
                if artifact not in known:
                    raise ValueError(
                        f"stage '{stage.name}' reads '{artifact}', which is neither a source "
                        "nor written by an earlier stage"
                    )
            for artifact in stage.outputs:
                if artifact.startswith("puppet/"):
                    raise ValueError(
                        f"stage '{stage.name}' writes '{artifact}': stages write only into the "
                        "video folder, never into a puppet"
                    )
                if artifact in known:
                    owner = produced.get(artifact, "the sources list")
                    raise ValueError(
                        f"stage '{stage.name}' writes '{artifact}', which {owner} already provides"
                    )
                produced[artifact] = f"stage '{stage.name}'"
                known.add(artifact)
        return self

    def index_of(self, name: str) -> int:
        for index, stage in enumerate(self.stages):
            if stage.name == name:
                return index
        raise KeyError(f"no stage named '{name}'. Stages: {', '.join(s.name for s in self.stages)}")


def load_manifest(path: Path) -> Manifest:
    with path.open(encoding="utf-8") as handle:
        return Manifest.model_validate(yaml.safe_load(handle))
