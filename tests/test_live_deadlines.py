"""Bound the live M3-to-M9 request without hiding slow partial results."""

import asyncio
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from services.orchestrator.live import LIVE_SCORE_SECONDS, LiveServices
from tests.test_validation_scorers import proposal


class LiveDeadlineTests(IsolatedAsyncioTestCase):
    async def test_score_uses_bounded_explicit_http_timeout_and_preserves_result(self):
        request = proposal()
        response = MagicMock(status_code=200, content=b"{}")
        client = SimpleNamespace(post=AsyncMock(return_value=response))
        result = SimpleNamespace(scope=request.scope, verdict_request=SimpleNamespace(
            run_id=request.scope.id, idea_id=request.idea.idea_id, version=request.idea.version,
            profile=request.profile,
        ))
        service = LiveServices("http://validation:8000", "token", "http://tools:8000", "budget", "fetch")
        with patch("services.orchestrator.live.ValidationResponse.model_validate_json", return_value=result):
            actual = await service.score(client, request)
        self.assertIs(actual, result)
        self.assertEqual(client.post.await_args.kwargs["timeout"], LIVE_SCORE_SECONDS)
        self.assertGreater(LIVE_SCORE_SECONDS, 120)

    async def test_outer_timeout_cancels_slow_m9_request(self):
        cancelled = asyncio.Event()

        async def slow(*args, **kwargs):
            try:
                await asyncio.sleep(10)
            finally:
                cancelled.set()

        service = LiveServices("http://validation:8000", "token", "http://tools:8000", "budget", "fetch")
        with patch("services.orchestrator.live.LIVE_SCORE_SECONDS", 0.05), self.assertRaises(TimeoutError):
            await service.score(SimpleNamespace(post=slow), proposal())
        self.assertTrue(cancelled.is_set())
