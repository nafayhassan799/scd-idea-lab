from hashlib import sha256
from json import dumps

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

from contracts.verdict import VerdictRequest, VerdictResponse
from services.verdict.engine import ENGINE_VERSION, evaluate
from services.verdict.rules import VerdictRules

CACHE_TTL_SECONDS = 300
CACHE_HEADER = "X-Verdict-Cache"


def cache_key(body: VerdictRequest, rules: VerdictRules) -> str:
    excluded = {"run_id"}
    if body.idea_fingerprint is not None:
        excluded.add("idea_id")
    material = {
        "engine": ENGINE_VERSION,
        "rules": rules.model_dump(mode="json"),
        "request": body.model_dump(mode="json", exclude=excluded),
    }
    digest = sha256(
        dumps(material, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"scd:verdict:v1:{digest}"


async def cached_verdict(
    body: VerdictRequest,
    rules: VerdictRules,
    redis: Redis | None,
    recompute: bool,
) -> tuple[VerdictResponse, str]:
    if recompute or redis is None:
        return await run_in_threadpool(
            evaluate, body, rules
        ), "bypass" if recompute else "disabled"

    key = cache_key(body, rules)
    try:
        saved = await redis.get(key)
    except RedisError:
        return await run_in_threadpool(evaluate, body, rules), "unavailable"
    if saved is not None:
        try:
            cached = VerdictResponse.model_validate_json(saved)
        except ValidationError:
            pass
        else:
            return cached.model_copy(
                update={"run_id": body.run_id, "idea_id": body.idea_id}
            ), "hit"

    result = await run_in_threadpool(evaluate, body, rules)
    try:
        await redis.set(key, result.model_dump_json(), ex=CACHE_TTL_SECONDS)
    except RedisError:
        return result, "unavailable"
    return result, "miss"
