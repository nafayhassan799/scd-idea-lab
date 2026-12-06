"""Verify ready Kubernetes containers against registry platform manifests."""

import hashlib
import json
import re
import sys
from urllib.request import Request, urlopen

REFERENCE = re.compile(r"^registry:5000/(idea-lab/[a-z0-9-]+)@(sha256:[a-f0-9]{64})$")
ACCEPT = (
    "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json"
)


def platform_digest(reference: str, os_name: str, arch: str) -> str:
    match = REFERENCE.fullmatch(reference)
    if not match:
        raise ValueError("Image is not a digest-pinned project registry reference")
    repository, digest = match.groups()
    request = Request(f"http://registry:5000/v2/{repository}/manifests/{digest}", headers={"Accept": ACCEPT})
    with urlopen(request, timeout=15) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000 or "sha256:" + hashlib.sha256(body).hexdigest() != digest:
        raise ValueError("Registry manifest did not match its requested digest")
    manifest = json.loads(body)
    if "manifests" not in manifest:
        return digest
    candidates = [entry["digest"] for entry in manifest["manifests"]
                  if entry.get("platform", {}).get("os") == os_name
                  and entry.get("platform", {}).get("architecture") == arch]
    if len(candidates) != 1 or not re.fullmatch(r"sha256:[a-f0-9]{64}", candidates[0]):
        raise ValueError("Image index has no unique manifest for the cluster platform")
    return candidates[0]


def verify(pods: dict, expected: str, os_name: str, arch: str) -> None:
    match = REFERENCE.fullmatch(expected)
    if not match:
        raise ValueError("Invalid expected image")
    live = [pod for pod in pods["items"] if not pod["metadata"].get("deletionTimestamp")]
    if not live:
        raise ValueError("No live workload pods")
    expected_platform = platform_digest(expected, os_name, arch)
    for pod in live:
        desired = [c for c in pod["spec"]["containers"] if c["name"] == "app"]
        actual = [c for c in pod.get("status", {}).get("containerStatuses", []) if c["name"] == "app"]
        if len(desired) != 1 or desired[0]["image"] != expected or len(actual) != 1 or not actual[0].get("ready"):
            raise ValueError("Pod is not ready with the expected image reference")
        runtime = actual[0].get("imageID", "")
        runtime_match = REFERENCE.fullmatch(runtime)
        if not runtime_match or runtime_match.group(1) != match.group(1):
            raise ValueError("Runtime image is not in the expected project repository")
        if platform_digest(runtime, os_name, arch) != expected_platform:
            raise ValueError("Runtime image has a different platform manifest")


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as source:
        pods = json.load(source)
    verify(pods, sys.argv[2], sys.argv[3], sys.argv[4])


if __name__ == "__main__":
    main()
