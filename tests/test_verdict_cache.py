from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from redis.exceptions import ConnectionError

from contracts.verdict import VerdictRequest
from services.verdict.cache import CACHE_TTL_SECONDS, cache_key, cached_verdict
from services.verdict.rules import load_rules

FIXTURE = (
    Path(__file__).resolve().parents[1] / "contracts" / "fixtures" / "portfolio.json"
)


class VerdictCacheTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.body = VerdictRequest.model_validate_json(
            FIXTURE.read_text(encoding="utf-8")
        ).model_copy(update={"idea_fingerprint": "a" * 64})
        self.rules = load_rules()

    def test_key_changes_with_decision_inputs_and_keeps_legacy_ideas_separate(self):
        key = cache_key(self.body, self.rules)
        variants = [
            self.body.model_copy(update={"idea_fingerprint": "b" * 64}),
            self.body.model_copy(update={"version": 2}),
            self.body.model_copy(
                update={"profile": self.body.profile.model_copy(update={"version": 2})}
            ),
            self.body.model_copy(
                update={
                    "profile": self.body.profile.model_copy(update={"user_id": "other"})
                }
            ),
            self.body.model_copy(
                update={
                    "scores": [
                        self.body.scores[0].model_copy(
                            update={"rubric_version": "updated@2"}
                        ),
                        *self.body.scores[1:],
                    ]
                }
            ),
            self.body.model_copy(
                update={
                    "evidence": [
                        self.body.evidence[0].model_copy(
                            update={"quote": "Changed evidence"}
                        ),
                        *self.body.evidence[1:],
                    ]
                }
            ),
        ]
        for change in variants:
            self.assertNotEqual(cache_key(change, self.rules), key)
        self.assertNotEqual(
            cache_key(self.body, self.rules.model_copy(update={"t_go": 71})), key
        )
        legacy = self.body.model_copy(update={"idea_fingerprint": None})
        self.assertNotEqual(
            cache_key(legacy, self.rules),
            cache_key(legacy.model_copy(update={"idea_id": "other"}), self.rules),
        )

    async def test_hit_rebinds_identity_and_replay_bypasses_redis(self):
        redis = AsyncMock()
        redis.get.return_value = None
        original, status = await cached_verdict(self.body, self.rules, redis, False)
        self.assertEqual(status, "miss")
        self.assertEqual(redis.set.call_args.kwargs["ex"], CACHE_TTL_SECONDS)
        redis.get.return_value = original.model_dump_json()
        repeated = self.body.model_copy(
            update={"run_id": "new-run", "idea_id": "new-idea"}
        )
        cached, status = await cached_verdict(repeated, self.rules, redis, False)
        self.assertEqual(redis.get.call_args_list[0], redis.get.call_args_list[1])
        self.assertEqual(
            (cached.run_id, cached.idea_id, status), ("new-run", "new-idea", "hit")
        )
        computed, status = await cached_verdict(repeated, self.rules, redis, True)
        self.assertEqual((computed, status), (cached, "bypass"))
        self.assertEqual(redis.get.await_count, 2)
        self.assertEqual(redis.set.await_count, 1)

    async def test_redis_failure_and_invalid_entry_recompute(self):
        redis = AsyncMock()
        redis.get.side_effect = ConnectionError("Redis unavailable")
        original, status = await cached_verdict(self.body, self.rules, redis, False)
        self.assertEqual(status, "unavailable")
        redis.get.side_effect = None
        redis.get.return_value = "invalid cache data"
        repaired, status = await cached_verdict(self.body, self.rules, redis, False)
        self.assertEqual((repaired, status), (original, "miss"))
