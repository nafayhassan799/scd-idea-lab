"""Verify the pinned base model and M10 weight artifacts offline."""

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "data" / "m10" / "base-model.json"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def base_pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))


def verify(directory: Path, expected: dict[str, str]) -> None:
    for name, digest in expected.items():
        if name != Path(name).name or len(digest) != 64:
            raise ValueError("Invalid manifest entry.")
        file = directory / name
        if not file.is_file() or sha256(file) != digest:
            raise ValueError(f"Missing or incorrect digest for {name}.")


def verify_base(directory: Path) -> dict:
    pin = base_pin()
    verify(directory, pin["files"])
    if (directory / "chat_template.jinja").exists() and "chat_template.jinja" not in pin["files"]:
        raise ValueError("The base contains an unpinned chat template.")
    return pin


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def files(directory: Path, suffixes: tuple[str, ...]) -> dict[str, str]:
    return {file.name: sha256(file) for file in sorted(directory.iterdir())
            if file.is_file() and file.suffix in suffixes}
