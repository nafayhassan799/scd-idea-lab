"""Small trusted schema for adapter and merged-weight manifests."""

import json
from pathlib import Path

from pydantic import BaseModel, Field


class ArtifactIdentity(BaseModel):
    kind: str
    base_repository: str
    base_revision: str
    base_sha256: str
    steps_completed: int = Field(ge=1)
    files: dict[str, str]
    adapter_sha256: str | None = None


def read_manifest(directory: Path) -> dict:
    content = json.loads((directory / "m10-manifest.json").read_text(encoding="utf-8"))
    ArtifactIdentity.model_validate(content)
    if content["kind"] == "qwen-merged" and (
        not isinstance(content.get("adapter_sha256"), str) or len(content["adapter_sha256"]) != 64
    ):
        raise ValueError("Merged artifact has no adapter digest.")
    return content
