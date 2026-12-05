"""Shared fixed-window counters for authentication and run starts."""

from hashlib import sha256
from math import ceil

from fastapi import HTTPException
from redis.asyncio import Redis
from redis.exceptions import RedisError

INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('PTTL', KEYS[1])}
"""


class RateLimits:
    def __init__(self, redis: Redis, window_seconds: int = 60) -> None:
        self.redis = redis
        self.window_ms = window_seconds * 1000

    async def check(self, bucket: str, subject: str, maximum: int) -> None:
        key = f"scd:gateway:limit:{bucket}:{sha256(subject.encode()).hexdigest()}"
        try:
            count, remaining_ms = await self.redis.execute_command(
                "EVAL", INCREMENT, 1, key, self.window_ms
            )
        except RedisError as error:
            raise HTTPException(
                status_code=503,
                detail="This action is temporarily unavailable. Try again shortly.",
                headers={"Retry-After": "5"},
            ) from error
        if count > maximum:
            retry_after = max(1, ceil(remaining_ms / 1000))
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Try again in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )
