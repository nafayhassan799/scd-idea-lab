from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from fastapi import HTTPException
from redis.exceptions import ConnectionError

from services.gateway.rate_limits import RateLimits


class GatewayRateLimitTests(IsolatedAsyncioTestCase):
    async def test_responds_with_retry_after_rounded_up(self):
        redis = AsyncMock()
        redis.execute_command.side_effect = [[1, 60000], [2, 2001]]
        limits = RateLimits(redis)
        await limits.check("login", "2001:db8::1", 1)
        with self.assertRaises(HTTPException) as result:
            await limits.check("login", "2001:db8::1", 1)
        self.assertEqual(result.exception.status_code, 429)
        self.assertEqual(result.exception.headers["Retry-After"], "3")
        self.assertNotIn("2001:db8::1", redis.execute_command.call_args.args[3])

    async def test_store_failure_rejects_guarded_action(self):
        redis = AsyncMock()
        redis.execute_command.side_effect = ConnectionError("unavailable")
        with self.assertRaises(HTTPException) as result:
            await RateLimits(redis).check("work", "account", 20)
        self.assertEqual(result.exception.status_code, 503)
