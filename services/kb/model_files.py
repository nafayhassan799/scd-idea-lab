"""Prepare verified upstream artifacts before offline inference."""

import argparse
import hashlib
import os
import platform
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
TOKENIZER_BLOB = "cb202bfe2e3c98645018a6d12f182a434c9d3e02"
WEIGHTS = {
    "x86_64": ("model_quint8_avx2.onnx", "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"),
    "aarch64": ("model_qint8_arm64.onnx", "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474"),
}


def artifact_variant() -> tuple[str, str]:
    machine = platform.machine().lower()
    return WEIGHTS[{"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)]


def valid_artifact(file: Path, expected: str, git_blob: bool = False) -> bool:
    if not file.is_file():
        return False
    with file.open("rb") as stream:
        if git_blob:
            digest = hashlib.sha1(usedforsecurity=False)
            digest.update(f"blob {file.stat().st_size}\0".encode())
            digest.update(stream.read())
        else:
            digest = hashlib.file_digest(stream, "sha256")
    return digest.hexdigest() == expected


def prepare(root: Path) -> None:
    variant, fingerprint = artifact_variant()
    root.mkdir(parents=True, exist_ok=True)
    for relative, name, digest, git_blob in (
        ("tokenizer.json", "tokenizer.json", TOKENIZER_BLOB, True),
        (f"onnx/{variant}", variant, fingerprint, False),
    ):
        destination = root / name
        if valid_artifact(destination, digest, git_blob):
            continue
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{relative}"
        with tempfile.TemporaryDirectory(dir=root) as temp:
            downloaded = Path(temp) / name
            with urlopen(url, timeout=60) as response, downloaded.open("wb") as out:
                shutil.copyfileobj(response, out)
            if not valid_artifact(downloaded, digest, git_blob):
                raise ValueError(f"Digest mismatch for {name}")
            os.replace(downloaded, destination)
    print(f"Prepared {MODEL}@{REVISION} ({variant})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, required=True)
    prepare(parser.parse_args().target)
