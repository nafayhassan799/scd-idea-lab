from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from contracts.agentops import (
    MetricsDashboard,
    ObservedRun,
    RunTrace,
    VerdictFingerprint,
)
from contracts.verdict import VerdictResponse

RUN_COLUMNS = "id, title, idea_version AS version, status, created_at"


def observed(row: DictRow) -> ObservedRun:
    return ObservedRun.model_validate(
        {
            "run_id": row["id"].hex,
            "title": row["title"],
            "version": row["version"],
            "status": row["status"],
            "created_at": row["created_at"],
        }
    )


def fingerprint(result: VerdictResponse) -> VerdictFingerprint:
    return VerdictFingerprint(
        verdict=result.verdict,
        score=result.score,
        rules_version=result.rules_version,
        engine_version=result.engine_version,
    )


class OperationalReads:
    @staticmethod
    async def configure(connection: AsyncConnection[DictRow]) -> None:
        await connection.set_read_only(True)

    def __init__(self, database_url: str) -> None:
        self.pool = AsyncConnectionPool[AsyncConnection[DictRow]](
            conninfo=database_url,
            open=False,
            min_size=1,
            max_size=5,
            timeout=5,
            kwargs={"row_factory": dict_row},
            configure=self.configure,
        )

    async def ready(self) -> None:
        async with self.pool.connection() as connection:
            await connection.execute(
                "SELECT recorded_at FROM validation_run_events LIMIT 1"
            )

    async def saved_inputs(self, run_id: UUID, owner: UUID) -> DictRow | None:
        async with self.pool.connection() as connection:
            return await (
                await connection.execute(
                    "SELECT request, result FROM validation_runs WHERE id = %s AND owner_id = %s",
                    (run_id, owner),
                )
            ).fetchone()

    async def trace(self, run_id: UUID, owner: UUID) -> RunTrace | None:
        async with self.pool.connection() as connection:
            await connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            row = await (
                await connection.execute(
                    f"SELECT {RUN_COLUMNS}, result FROM validation_runs WHERE id = %s AND owner_id = %s",
                    (run_id, owner),
                )
            ).fetchone()
            if row is None:
                return None
            events = await (
                await connection.execute(
                    "SELECT recorded_at, event FROM validation_run_events WHERE run_id = %s ORDER BY sequence",
                    (run_id,),
                )
            ).fetchall()
            reviews = await (
                await connection.execute(
                    "SELECT review FROM validation_claim_challenges WHERE run_id = %s ORDER BY reviewed_at, dimension",
                    (run_id,),
                )
            ).fetchall()
            producer = await (await connection.execute(
                "SELECT event FROM agentops_producer_steps WHERE run_id = %s "
                "ORDER BY occurred_at, step_id LIMIT 250",
                (run_id,),
            )).fetchall()
        result = row["result"]
        return RunTrace.model_validate(
            {
                "run": observed(row),
                "events": events,
                "challenges": [entry["review"] for entry in reviews],
                "producer_steps": [entry["event"] for entry in producer],
                "verdict": fingerprint(VerdictResponse.model_validate(result))
                if result is not None
                else None,
            }
        )

    async def metrics(self, owner: UUID) -> MetricsDashboard:
        async with self.pool.connection() as connection:
            await connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            statuses = await (
                await connection.execute(
                    "SELECT status, count(*) AS total FROM validation_runs WHERE owner_id = %s GROUP BY status",
                    (owner,),
                )
            ).fetchall()
            verdicts = await (
                await connection.execute(
                    "SELECT result->>'verdict' AS verdict, count(*) AS total FROM validation_runs "
                    "WHERE owner_id = %s AND result IS NOT NULL GROUP BY result->>'verdict'",
                    (owner,),
                )
            ).fetchall()
            budget = await (
                await connection.execute(
                    "SELECT count(*) FILTER (WHERE g.approval = 'approve') AS approved, "
                    "count(*) FILTER (WHERE g.approval = 'decline') AS declined, "
                    "count(*) FILTER (WHERE r.status = 'waiting_approval') AS waiting "
                    "FROM validation_runs r LEFT JOIN validation_guidance g ON r.id = g.run_id WHERE r.owner_id = %s",
                    (owner,),
                )
            ).fetchone()
            spend = await (
                await connection.execute(
                    "SELECT COALESCE(sum((e.event->>'spend_usd')::numeric), 0) AS actual_usd, "
                    "COALESCE(sum((e.event->'recorded_usage'->>'cost_cents')::integer), 0) AS recorded_cents, "
                    "count(*) FILTER (WHERE e.event->>'verdict_cache' = 'hit') AS cache_hits, "
                    "count(*) FILTER (WHERE e.event->>'verdict_cache' = 'miss') AS cache_misses "
                    "FROM validation_run_events e JOIN validation_runs r ON e.run_id = r.id WHERE r.owner_id = %s",
                    (owner,),
                )
            ).fetchone()
            latency = await (
                await connection.execute(
                    "WITH calls AS ("
                    "SELECT e.event->>'agent' AS agent, (e.event->>'duration_ms')::double precision AS duration "
                    "FROM validation_run_events e JOIN validation_runs r ON e.run_id = r.id WHERE r.owner_id = %s "
                    "UNION ALL "
                    "SELECT 'critic' AS agent, (c.review->>'duration_ms')::double precision AS duration "
                    "FROM validation_claim_challenges c JOIN validation_runs r ON c.run_id = r.id WHERE r.owner_id = %s "
                    "UNION ALL "
                    "SELECT p.event->>'agent', (p.event->>'latency_ms')::double precision "
                    "FROM agentops_producer_steps p JOIN validation_runs r ON p.run_id = r.id "
                    "WHERE r.owner_id = %s AND COALESCE(p.event->>'status', '') <> 'reused'"
                    ") SELECT agent, count(*) AS calls, avg(duration) AS average_ms, "
                    "percentile_cont(0.95) WITHIN GROUP (ORDER BY duration) AS p95_ms "
                    "FROM calls WHERE duration IS NOT NULL GROUP BY agent ORDER BY agent",
                    (owner, owner, owner),
                )
            ).fetchall()
            recent = await (
                await connection.execute(
                    f"SELECT {RUN_COLUMNS} FROM validation_runs WHERE owner_id = %s "
                    "ORDER BY created_at DESC, id DESC LIMIT 20",
                    (owner,),
                )
            ).fetchall()
            drift = await (await connection.execute(
                "SELECT summary FROM agentops_drift_reports ORDER BY observed_at DESC, run_id DESC LIMIT 1",
            )).fetchone()
        return MetricsDashboard.model_validate(
            {
                "run_counts": {row["status"]: row["total"] for row in statuses},
                "verdict_counts": {row["verdict"]: row["total"] for row in verdicts},
                "budget": budget,
                "spend": {key: spend[key] for key in ("actual_usd", "recorded_cents")}
                if spend
                else None,
                "verdict_cache_hits": spend["cache_hits"] if spend else 0,
                "verdict_cache_misses": spend["cache_misses"] if spend else 0,
                "latency": latency,
                "recent_runs": list(map(observed, recent)),
                "corpus_drift": drift["summary"] if drift else None,
            }
        )
