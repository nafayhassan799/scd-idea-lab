"""Strict older readers retain the public revision contract."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from contracts.trends import AnalyticsState, KnowledgeRevision
from services.kb.main import create_app


class RevisionContractTests(TestCase):
    def test_revision_and_analytics_state_keep_separate_contracts(self):
        state = AnalyticsState(index_revision="11111111-2222-3333-4444-555555555555:7",
                               model_revision="fixture-model", coverage_revision="a" * 64)
        index = SimpleNamespace(dsn="unused", embedder=SimpleNamespace(version="fixture-model"))
        with (
            patch("services.kb.main.get_state", return_value=state),
            TestClient(create_app(index=index, cache=object(), token="b" * 40, analytics_token="a" * 40)) as client,
        ):
            read = client.get("/revision", headers={"Authorization": "Bearer " + "b" * 40})
            analytics = client.get("/analytics/state", headers={"Authorization": "Bearer " + "a" * 40})
        self.assertEqual(read.status_code, 200)
        self.assertEqual(set(read.json()), {"schema_version", "index_revision", "model_revision"})
        self.assertEqual(KnowledgeRevision.model_validate(read.json()).index_revision, state.index_revision)
        self.assertEqual(analytics.json()["coverage_revision"], state.coverage_revision)
