"""Platform manifest verification protects rollout checks against OCI index variation."""

import hashlib
import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from jobs.delivery.verify_images import platform_digest, verify


def index(child: str, attestation: str) -> tuple[str, bytes]:
    body = json.dumps({"manifests": [
        {"digest": child, "platform": {"os": "linux", "architecture": "amd64"}},
        {"digest": attestation, "platform": {"os": "unknown", "architecture": "unknown"}},
    ]}).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest(), body


class ImageVerificationTests(TestCase):
    def test_distinct_indexes_with_same_platform_are_accepted(self):
        child = "sha256:" + "a" * 64
        one, first = index(child, "sha256:" + "b" * 64)
        two, second = index(child, "sha256:" + "c" * 64)
        expected = "registry:5000/idea-lab/scouts@" + one
        actual = "registry:5000/idea-lab/scouts@" + two
        pods = {"items": [{"metadata": {}, "spec": {"containers": [{"name": "app", "image": expected}]},
                           "status": {"containerStatuses": [{"name": "app", "ready": True, "imageID": actual}]}}]}
        with patch("jobs.delivery.verify_images.urlopen", side_effect=[BytesIO(first), BytesIO(second)]):
            verify(pods, expected, "linux", "amd64")
        self.assertNotEqual(one, two)

    def test_manifest_tampering_is_rejected(self):
        with patch("jobs.delivery.verify_images.urlopen", return_value=BytesIO(b"{}")), self.assertRaises(ValueError):
            platform_digest("registry:5000/idea-lab/scouts@sha256:" + "0" * 64, "linux", "amd64")

    def test_different_platform_image_is_rejected(self):
        one, first = index("sha256:" + "a" * 64, "sha256:" + "b" * 64)
        two, second = index("sha256:" + "d" * 64, "sha256:" + "c" * 64)
        expected = "registry:5000/idea-lab/scouts@" + one
        actual = "registry:5000/idea-lab/scouts@" + two
        pods = {"items": [{"metadata": {}, "spec": {"containers": [{"name": "app", "image": expected}]},
                           "status": {"containerStatuses": [{"name": "app", "ready": True, "imageID": actual}]}}]}
        with patch("jobs.delivery.verify_images.urlopen", side_effect=[BytesIO(first), BytesIO(second)]), \
                self.assertRaises(ValueError):
            verify(pods, expected, "linux", "amd64")
