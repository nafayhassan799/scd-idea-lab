"""Discussion collection requires explicit reviewed, internal-only configuration."""

from os import environ
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.orchestrator.live import DISCUSSION_COLLECTION_SECONDS, LiveServices

ROOT = Path(__file__).resolve().parents[1]
BASE = {
    "VALIDATION_SCORER_URL": "http://validation:8000", "VALIDATION_API_TOKEN": "s" * 40,
    "TOOLS_BUDGET_TOKEN": "a" * 40, "TOOLS_FETCH_TOKEN": "b" * 40,
}


class DiscussionConfigurationTests(TestCase):
    def test_disabled_by_default_and_enabled_only_with_reviewed_policy(self):
        with patch.dict(environ, BASE, clear=True):
            baseline = LiveServices.configured()
            self.assertFalse(baseline.discussion_write_token)
        options = {**BASE, "DISCUSSION_COLLECTION_ENABLED": "1", "KB_DISCUSSION_TOKEN": "w" * 40,
                   "DISCUSSION_POLICY": str(ROOT / "docs/discussion-evidence/reviewed-scheduling-allowlist.json")}
        with patch.dict(environ, options, clear=True):
            settings = LiveServices.configured()
            self.assertIsNotNone(settings.discussion_policy)
            self.assertEqual(settings.lease_seconds, baseline.lease_seconds + DISCUSSION_COLLECTION_SECONDS)
        with (patch.dict(environ, {**options, "KB_DISCUSSION_TOKEN": "a" * 40}, clear=True),
              self.assertRaises(ValueError)):
            LiveServices.configured()
        with (patch.dict(environ, {**options, "KB_API_URL": "http://example.com"}, clear=True),
              self.assertRaises(ValueError)):
            LiveServices.configured()
        with (patch.dict(environ, {**options, "DISCUSSION_POLICY": str(
                ROOT / "docs/discussion-evidence/proposed-scheduling-allowlist.json")}, clear=True),
              self.assertRaises(ValueError)):
            LiveServices.configured()
