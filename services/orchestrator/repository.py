from dataclasses import dataclass
from hashlib import sha256
from json import dumps
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from contracts.challenge import CompletedChallenge
from contracts.discovery import (
    DiscoveredIdea,
    DiscoverInput,
    DiscoverResults,
    DiscoveryRecord,
    Proposal,
)
from contracts.discussion_approval import DiscussionPlan, require_matching_approval
from contracts.guidance import Approval, Audience, GuidedBudget, Usage
from contracts.validation import (
    RecordedFixture,
    RunEvent,
    RunFixture,
    RunHistory,
    RunSnapshot,
    RunStatus,
    RunSummary,
    RunWhatIfContext,
    VerdictCacheStatus,
)
from contracts.validation_scoring import ValidationRequest, ValidationResponse
from contracts.verdict import Decision, Dimension, VerdictRequest, VerdictResponse
from services.orchestrator.discovery import ValidationCandidate
from services.orchestrator.guidance import recorded_search
from services.orchestrator.live import LIVE_BUDGET

MIGRATIONS = Path(__file__).with_name("migrations")
SUMMARY = "id AS run_id, idea_id, idea_version AS version, title, status, profile_version, created_at, updated_at"
GUIDANCE = (
    "(SELECT jsonb_build_object('budget', budget, 'audience', audience, 'approval', approval, 'mode', mode, "
    "'discussion_plan', (SELECT plan FROM discussion_approvals WHERE run_id=validation_runs.id), "
    "'discussion_hash', (SELECT plan_hash FROM discussion_approvals WHERE run_id=validation_runs.id)) "
    "FROM validation_guidance WHERE run_id = validation_runs.id) AS guidance"
)
RANK = {
    Decision.GO: 0,
    Decision.PIVOT: 1,
    Decision.NO_GO: 2,
    Decision.INSUFFICIENT: 3,
    None: 4,
}


def identifiers(row: DictRow) -> DictRow:
    return {**row, "run_id": row["run_id"].hex, "idea_id": f"idea-{row['idea_id'].hex}"}


def page(rows: list[DictRow], limit: int, offset: int) -> RunHistory:
    return RunHistory(
        items=[RunSummary.model_validate(identifiers(row)) for row in rows[:limit]],
        next_offset=offset + limit if len(rows) > limit else None,
    )


@dataclass(frozen=True)
class LiveClaim:
    scoring_request: ValidationRequest
    public_search: str | None
    approval: Approval | None
    scoring_result: ValidationResponse | None
    previous_result: ValidationResponse | None = None


@dataclass(frozen=True)
class Claim:
    run_id: UUID
    lease_id: UUID
    attempts: int
    request: VerdictRequest
    live: LiveClaim | None = None


class GuidanceConflict(Exception):
    """The requested decision does not match the run's current checkpoint."""


class PostgresRuns:
    def __init__(self, database_url: str) -> None:
        self.pool = AsyncConnectionPool[AsyncConnection[DictRow]](
            conninfo=database_url,
            open=False,
            kwargs={"row_factory": dict_row},
            min_size=1,
            max_size=8,
            timeout=5,
        )

    async def migrate(self) -> None:
        async with self.pool.connection() as connection:
            await connection.execute("SELECT pg_advisory_xact_lock(4032003)")
            await connection.execute(
                "CREATE TABLE IF NOT EXISTS orchestrator_migrations (filename text PRIMARY KEY)"
            )
            rows = await (
                await connection.execute("SELECT filename FROM orchestrator_migrations")
            ).fetchall()
            applied = {row["filename"] for row in rows}
            for migration in sorted(MIGRATIONS.glob("*.sql")):
                if migration.name not in applied:
                    await connection.execute(migration.read_text(encoding="utf-8"))
                    await connection.execute(
                        "INSERT INTO orchestrator_migrations (filename) VALUES (%s)",
                        (migration.name,),
                    )

    async def ready(self) -> None:
        async with self.pool.connection() as connection:
            await connection.execute("SELECT 1 FROM validation_runs LIMIT 1")

    async def stage_discussion_approval(self, owner: UUID, plan: DiscussionPlan) -> bool:
        """Persist one exact plan for a live run; no M5 budget is granted here."""
        if plan.scope.kind != "run":
            raise GuidanceConflict("Discussion approval requires a run scope.")
        try:
            run_id = UUID(plan.scope.id)
        except ValueError as exc:
            raise GuidanceConflict("Discussion approval requires a valid run ID.") from exc
        async with self.pool.connection() as connection:
            run = await (await connection.execute(
                "SELECT v.status FROM validation_runs v JOIN live_validation l ON l.run_id=v.id "
                "WHERE v.id=%s AND v.owner_id=%s FOR UPDATE OF v", (run_id, owner),
            )).fetchone()
            if run is None:
                return False
            if run["status"] != RunStatus.WAITING_APPROVAL:
                raise GuidanceConflict("The run is not waiting for a discussion approval.")
            await connection.execute(
                "INSERT INTO discussion_approvals (run_id,plan,plan_hash) VALUES (%s,%s,%s) "
                "ON CONFLICT (run_id) DO NOTHING", (run_id, Jsonb(plan.model_dump(mode="json")), plan.fingerprint()),
            )
            stored = await (await connection.execute(
                "SELECT plan_hash FROM discussion_approvals WHERE run_id=%s", (run_id,),
            )).fetchone()
            if stored is None or stored["plan_hash"] != plan.fingerprint():
                raise GuidanceConflict("The pending discussion scope cannot be replaced.")
        return True

    async def decide_discussion_approval(
        self, run_id: UUID, owner: UUID, decision: Approval, displayed_hash: str,
    ) -> bool:
        """Bind the owner's decision to the exact previously displayed scope."""
        async with self.pool.connection() as connection:
            row = await (await connection.execute(
                "SELECT v.status, d.plan_hash, d.decision FROM validation_runs v "
                "JOIN discussion_approvals d ON d.run_id=v.id WHERE v.id=%s AND v.owner_id=%s "
                "FOR UPDATE OF v,d", (run_id, owner),
            )).fetchone()
            if row is None:
                return False
            if row["plan_hash"] != displayed_hash:
                raise GuidanceConflict("The discussion scope changed since it was displayed.")
            if row["decision"] is not None:
                if row["decision"] == decision:
                    return True
                raise GuidanceConflict("The discussion decision has already been recorded.")
            if row["status"] != RunStatus.WAITING_APPROVAL:
                raise GuidanceConflict("The run is not waiting for a discussion approval.")
            await connection.execute(
                "UPDATE discussion_approvals SET decision=%s, decided_at=now() WHERE run_id=%s",
                (decision, run_id),
            )
        return True

    async def approved_discussion_plan(self, claim: Claim) -> DiscussionPlan | None:
        """Read an approved scope only for the worker holding the live run lease."""
        async with self.pool.connection() as connection:
            row = await (await connection.execute(
                "SELECT d.plan,d.plan_hash,d.decision FROM discussion_approvals d "
                "JOIN validation_runs v ON v.id=d.run_id "
                "WHERE v.id=%s AND v.lease_id=%s AND v.status='running' AND v.lease_until > now()",
                (claim.run_id, claim.lease_id),
            )).fetchone()
        if row is None or row["decision"] != "approve":
            return None
        plan = DiscussionPlan.model_validate(row["plan"])
        if plan.scope.kind != "run" or UUID(plan.scope.id) != claim.run_id:
            raise GuidanceConflict("The stored discussion scope does not match the run.")
        try:
            require_matching_approval(plan, row["decision"], row["plan_hash"])
        except ValueError as exc:
            raise GuidanceConflict("The stored discussion scope failed approval verification.") from exc
        return plan

    async def start_discussion(self, claim: Claim) -> bool:
        """Claim the one bounded collection attempt for a current approved run."""
        async with self.pool.connection() as connection:
            row = await (await connection.execute(
                "UPDATE discussion_approvals d SET started=true FROM validation_runs v "
                "WHERE d.run_id=v.id AND v.id=%s AND v.lease_id=%s AND v.status='running' "
                "AND v.lease_until>now() AND d.decision='approve' AND NOT d.started RETURNING d.run_id",
                (claim.run_id, claim.lease_id),
            )).fetchone()
        return row is not None

    async def enqueue(
        self,
        title: str,
        idea: str,
        request: VerdictRequest,
        fixture: RecordedFixture,
        *,
        budget: GuidedBudget | None = None,
    ) -> None:
        async with self.pool.connection() as connection:
            if budget is None:
                await self.insert_run(connection, title, idea, request, fixture)
                return
            await self.insert_run(
                connection,
                title,
                idea,
                request,
                fixture,
                status=RunStatus.WAITING_CLARIFICATION,
                message="Clarify the first users before checking for more recorded evidence.",
            )
            await connection.execute(
                "INSERT INTO validation_guidance (run_id, budget) VALUES (%s, %s)",
                (UUID(request.run_id), Jsonb(budget.model_dump(mode="json"))),
            )

    async def enqueue_live(
        self, title: str, idea: str, request: VerdictRequest, scoring: ValidationRequest,
        public_search: str | None, budget: GuidedBudget, *, discussion_plan: DiscussionPlan | None = None,
    ) -> Literal[RunStatus.QUEUED, RunStatus.WAITING_APPROVAL]:
        async with self.pool.connection() as connection:
            return await self.insert_live_run(connection, title, idea, request, scoring, public_search, budget,
                                              discussion_plan=discussion_plan)

    async def insert_live_run(
        self, connection: AsyncConnection[DictRow], title: str, idea: str, request: VerdictRequest,
        scoring: ValidationRequest, public_search: str | None, budget: GuidedBudget,
        *, previous_run_id: UUID | None = None, scored: ValidationResponse | None = None,
        discussion_plan: DiscussionPlan | None = None,
    ) -> Literal[RunStatus.QUEUED, RunStatus.WAITING_APPROVAL]:
        if discussion_plan and (public_search or discussion_plan.scope.kind != "run"
                                or UUID(discussion_plan.scope.id) != UUID(request.run_id)):
            raise GuidanceConflict("Discussion scope must be separate and match the run.")
        status: Literal[RunStatus.QUEUED, RunStatus.WAITING_APPROVAL] = (
            RunStatus.WAITING_APPROVAL if public_search or discussion_plan else RunStatus.QUEUED
        )
        run_id = UUID(request.run_id)
        await self.insert_run(
            connection, title, idea, request, "live", status=status,
            message=(
                "Critic removed an unsupported claim. A new verdict is queued." if scored
                else "Approve the proposed public discussions." if discussion_plan
                else "Approve the optional public npm search." if public_search else "Live validation queued."
            ),
            agent="critic" if scored else "orchestrator",
        )
        await connection.execute(
            "INSERT INTO live_validation (run_id, scoring_request, public_search, previous_run_id, scoring_result) "
            "VALUES (%s, %s, %s, %s, %s)",
            (run_id, Jsonb(scoring.model_dump(mode="json")), public_search, previous_run_id,
             Jsonb(scored.model_dump(mode="json")) if scored else None),
        )
        await connection.execute(
            "INSERT INTO validation_guidance (run_id, budget, mode) VALUES (%s, %s, 'live')",
            (run_id, Jsonb(budget.model_dump(mode="json"))),
        )
        if discussion_plan:
            await connection.execute(
                "INSERT INTO discussion_approvals (run_id,plan,plan_hash) VALUES (%s,%s,%s)",
                (run_id, Jsonb(discussion_plan.model_dump(mode="json")), discussion_plan.fingerprint()),
            )
        return status

    @staticmethod
    async def lock_guidance(
        connection: AsyncConnection[DictRow],
        run_id: UUID,
        owner: UUID,
    ) -> DictRow | None:
        row = await (
            await connection.execute(
                "SELECT status, request FROM validation_runs WHERE id = %s AND owner_id = %s FOR UPDATE",
                (run_id, owner),
            )
        ).fetchone()
        if row is None:
            return None
        guidance = await (
            await connection.execute(
                "SELECT budget, audience, approval, mode FROM validation_guidance WHERE run_id = %s",
                (run_id,),
            )
        ).fetchone()
        if guidance is None:
            raise GuidanceConflict(
                "This run has no clarification or approval checkpoint."
            )
        return {**row, **guidance}

    async def answer(self, run_id: UUID, owner: UUID, audience: Audience) -> bool:
        async with self.pool.connection() as connection:
            row = await self.lock_guidance(connection, run_id, owner)
            if row is None:
                return False
            if row["audience"] == audience:
                return True
            if row["status"] != RunStatus.WAITING_CLARIFICATION:
                raise GuidanceConflict("The clarification was already answered.")
            await connection.execute(
                "UPDATE validation_guidance SET audience = %s WHERE run_id = %s",
                (audience, run_id),
            )
            if audience == "student-clubs":
                await self.advance_guidance(
                    connection,
                    run_id,
                    RunStatus.WAITING_APPROVAL,
                    "Student clubs selected. The recorded deep search exceeds the run budget.",
                )
            else:
                await self.advance_guidance(
                    connection,
                    run_id,
                    RunStatus.QUEUED,
                    "No recorded deep search covers this audience. Continuing with the original evidence.",
                    fixture="thin-evidence",
                )
        return True

    async def approve(
        self,
        run_id: UUID,
        owner: UUID,
        decision: Approval,
        recorded: VerdictRequest | None,
        scope_hash: str | None = None,
    ) -> bool:
        async with self.pool.connection() as connection:
            row = await self.lock_guidance(connection, run_id, owner)
            if row is None:
                return False
            discussion = await (await connection.execute(
                "SELECT plan_hash,decision FROM discussion_approvals WHERE run_id=%s FOR UPDATE", (run_id,),
            )).fetchone()
            if discussion is not None and discussion["plan_hash"] != scope_hash:
                raise GuidanceConflict("Approve the exact displayed discussion scope.")
            if row["approval"] == decision:
                if discussion is not None and discussion["decision"] != decision:
                    raise GuidanceConflict("The recorded discussion decision does not match.")
                return True
            if row["status"] != RunStatus.WAITING_APPROVAL:
                raise GuidanceConflict("This run is not waiting for a budget decision.")
            if row["mode"] == "recorded" and recorded is None:
                raise GuidanceConflict("Recorded validation is disabled.")
            await connection.execute(
                "UPDATE validation_guidance SET approval = %s WHERE run_id = %s",
                (decision, run_id),
            )
            if discussion is not None:
                if discussion["decision"] is not None and discussion["decision"] != decision:
                    raise GuidanceConflict("The discussion decision has already been recorded.")
                await connection.execute(
                    "UPDATE discussion_approvals SET decision=%s,decided_at=now() WHERE run_id=%s AND decision IS NULL",
                    (decision, run_id),
                )
            if row["mode"] == "live":
                await self.advance_guidance(
                    connection, run_id, RunStatus.QUEUED,
                    ("Public discussion collection approved." if decision == "approve"
                     else "Public discussion collection declined. Scoring uses the indexed evidence.")
                    if discussion is not None else
                    ("Public search approved." if decision == "approve"
                     else "Public search declined. Scoring uses the indexed evidence."),
                )
                return True
            if decision == "decline":
                await self.advance_guidance(
                    connection,
                    run_id,
                    RunStatus.QUEUED,
                    "Deep search declined. Continuing with the original evidence.",
                    fixture="thin-evidence",
                )
                return True

            assert recorded is not None
            budget = GuidedBudget.model_validate(row["budget"])
            revised = recorded_search(
                VerdictRequest.model_validate(row["request"]), recorded
            )
            await self.advance_guidance(
                connection,
                run_id,
                RunStatus.QUEUED,
                "Approval received. Loaded additional recorded evidence for student clubs.",
                fixture="portfolio",
                request=revised,
                usage=budget.search,
            )
        return True

    async def advance_guidance(
        self,
        connection: AsyncConnection[DictRow],
        run_id: UUID,
        status: RunStatus,
        message: str,
        *,
        fixture: RecordedFixture | None = None,
        request: VerdictRequest | None = None,
        usage: Usage | None = None,
    ) -> None:
        row = await (
            await connection.execute(
                "UPDATE validation_runs SET status = %s, request = COALESCE(%s, request), "
                "fixture = COALESCE(%s, fixture), event_count = event_count + 1, updated_at = now() "
                "WHERE id = %s RETURNING event_count",
                (
                    status.value,
                    Jsonb(request.model_dump(mode="json")) if request else None,
                    fixture,
                    run_id,
                ),
            )
        ).fetchone()
        assert row is not None
        await self.add_event(
            connection,
            run_id,
            row["event_count"],
            status,
            "evidence_scout" if usage else "orchestrator",
            message,
            tool="recorded evidence search" if usage else None,
            recorded_usage=usage,
        )

    async def save_discovery(
        self,
        run_id: UUID,
        draft: DiscoverInput,
        record: DiscoveryRecord,
        candidates: list[ValidationCandidate],
    ) -> None:
        async with self.pool.connection() as connection:
            await connection.execute(
                "INSERT INTO discovery_runs (id, owner_id, niche, profile_version, record) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    run_id,
                    UUID(draft.profile.user_id),
                    draft.niche,
                    draft.profile.version,
                    Jsonb(record.model_dump(mode="json")),
                ),
            )
            for position, candidate in enumerate(candidates):
                proposal = candidate.proposal
                if candidate.scoring is not None:
                    await self.insert_live_run(
                        connection, proposal.title, proposal.idea, candidate.request, candidate.scoring,
                        None, LIVE_BUDGET,
                    )
                else:
                    await self.insert_run(
                        connection, proposal.title, proposal.idea, candidate.request, proposal.fixture,
                        message="Recorded proposal passed debate and is queued for Validate.",
                    )
                await connection.execute(
                    "INSERT INTO discovery_ideas (discovery_id, validation_id, candidate, position) "
                    "VALUES (%s, %s, %s, %s)",
                    (
                        run_id,
                        UUID(candidate.request.run_id),
                        Jsonb(proposal.model_dump(mode="json")),
                        position,
                    ),
                )

    async def discovery(self, run_id: UUID, owner: UUID) -> DiscoverResults | None:
        async with self.pool.connection() as connection:
            root = await (
                await connection.execute(
                    "SELECT niche, profile_version, record, created_at FROM discovery_runs "
                    "WHERE id = %s AND owner_id = %s",
                    (run_id, owner),
                )
            ).fetchone()
            if root is None:
                return None
            rows = await (
                await connection.execute(
                    "SELECT v.id, v.idea_id, v.status, v.result, v.error, i.candidate FROM discovery_ideas i "
                    "JOIN validation_runs v ON v.id = i.validation_id "
                    "WHERE i.discovery_id = %s AND v.owner_id = %s ORDER BY i.position",
                    (run_id, owner),
                )
            ).fetchall()
        ideas = []
        for row in rows:
            proposal = Proposal.model_validate(row["candidate"])
            verdict = (
                VerdictResponse.model_validate(row["result"]) if row["result"] else None
            )
            ideas.append(
                DiscoveredIdea(
                    run_id=row["id"].hex,
                    idea_id=f"idea-{row['idea_id'].hex}",
                    title=proposal.title,
                    niche=proposal.niche,
                    fit=proposal.fit,
                    gap=proposal.gap,
                    evidence=proposal.evidence,
                    status=RunStatus(row["status"]),
                    decision=verdict.verdict if verdict else None,
                    score=verdict.score if verdict else None,
                    reason=verdict.reason if verdict else row["error"],
                )
            )
        status = RunStatus.COMPLETED
        if any(idea.status in (RunStatus.QUEUED, RunStatus.RUNNING) for idea in ideas):
            status = RunStatus.RUNNING
        elif ideas and all(idea.status == RunStatus.FAILED for idea in ideas):
            status = RunStatus.FAILED
        ideas.sort(
            key=lambda idea: (
                RANK[idea.decision],
                -(idea.score if idea.score is not None else -1),
            )
        )
        return DiscoverResults(
            **root["record"],
            run_id=run_id.hex,
            niche=root["niche"],
            status=status,
            profile_version=root["profile_version"],
            started_at=root["created_at"],
            ideas=ideas,
        )

    async def enqueue_revision(
        self, title: str, idea: str, request: VerdictRequest, fixture: RecordedFixture
    ) -> bool:
        owner = UUID(request.profile.user_id)
        idea_id = UUID(request.idea_id.removeprefix("idea-"))
        async with self.pool.connection() as connection:
            if (
                await self.locked_version(connection, idea_id, owner)
                != request.version - 1
            ):
                return False
            await self.insert_run(connection, title, idea, request, fixture)
        return True

    async def enqueue_live_revision(
        self, base: RunWhatIfContext, idea: str, request: VerdictRequest, scoring: ValidationRequest,
    ) -> bool:
        owner = UUID(request.profile.user_id)
        idea_id = UUID(request.idea_id.removeprefix("idea-"))
        async with self.pool.connection() as connection:
            if await self.locked_version(connection, idea_id, owner) != base.version:
                return False
            await self.insert_live_run(
                connection, base.title, idea, request, scoring, None, LIVE_BUDGET, previous_run_id=UUID(base.run_id),
            )
        return True

    async def live_inputs(
        self, run_id: UUID, owner: UUID,
    ) -> tuple[ValidationRequest, ValidationResponse] | None:
        async with self.pool.connection() as connection:
            row = await (await connection.execute(
                "SELECT l.scoring_request, l.scoring_result FROM live_validation l "
                "JOIN validation_runs r ON r.id = l.run_id WHERE r.id = %s AND r.owner_id = %s",
                (run_id, owner),
            )).fetchone()
        if row is None or row["scoring_result"] is None:
            return None
        return (
            ValidationRequest.model_validate(row["scoring_request"]),
            ValidationResponse.model_validate(row["scoring_result"]),
        )

    @staticmethod
    async def locked_version(
        connection: AsyncConnection[DictRow], idea_id: UUID, owner: UUID
    ) -> int | None:
        root = await (
            await connection.execute(
                "SELECT id FROM validation_runs WHERE idea_id = %s AND owner_id = %s "
                "AND idea_version = 1 FOR UPDATE",
                (idea_id, owner),
            )
        ).fetchone()
        if root is None:
            return None
        latest = await (
            await connection.execute(
                "SELECT MAX(idea_version) AS version FROM validation_runs WHERE idea_id = %s AND owner_id = %s",
                (idea_id, owner),
            )
        ).fetchone()
        return latest["version"] if latest is not None else None

    async def challenge(
        self, idea_id: UUID, owner: UUID, version: int, dimension: Dimension
    ) -> CompletedChallenge | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "SELECT c.review FROM validation_claim_challenges c JOIN validation_runs r ON r.id = c.run_id "
                    "WHERE r.idea_id = %s AND r.owner_id = %s AND r.idea_version = %s AND c.dimension = %s",
                    (idea_id, owner, version, dimension.value),
                )
            ).fetchone()
        return CompletedChallenge.model_validate(row["review"]) if row else None

    async def challenges(self, run_id: UUID, owner: UUID) -> list[CompletedChallenge]:
        async with self.pool.connection() as connection:
            rows = await (
                await connection.execute(
                    "SELECT c.review FROM validation_claim_challenges c JOIN validation_runs r ON r.id = c.run_id "
                    "WHERE c.run_id = %s AND r.owner_id = %s ORDER BY c.reviewed_at, c.dimension",
                    (run_id, owner),
                )
            ).fetchall()
        return [CompletedChallenge.model_validate(row["review"]) for row in rows]

    async def record_challenge(
        self,
        base: RunWhatIfContext,
        challenge: CompletedChallenge,
        revision: VerdictRequest | None,
        live: tuple[ValidationRequest, ValidationResponse] | None = None,
    ) -> CompletedChallenge | None:
        owner = UUID(base.request.profile.user_id)
        idea_id = UUID(base.idea_id.removeprefix("idea-"))
        run_id = UUID(base.run_id)
        dimension = challenge.review.dimension.value
        async with self.pool.connection() as connection:
            latest = await self.locked_version(connection, idea_id, owner)
            if latest is None:
                return None
            row = await (
                await connection.execute(
                    "SELECT review FROM validation_claim_challenges WHERE run_id = %s AND dimension = %s",
                    (run_id, dimension),
                )
            ).fetchone()
            if row is not None:
                return CompletedChallenge.model_validate(row["review"])
            if latest != base.version:
                return None
            if revision is not None:
                if live is not None:
                    scoring, scored = live
                    await self.insert_live_run(
                        connection, base.title, base.idea, revision, scoring, None, LIVE_BUDGET, scored=scored,
                    )
                else:
                    await self.insert_run(
                        connection, base.title, base.idea, revision, base.fixture,
                        message="Critic removed an unsupported claim. A new verdict is queued.", agent="critic",
                    )
            await connection.execute(
                "INSERT INTO validation_claim_challenges (run_id, dimension, review) VALUES (%s, %s, %s)",
                (run_id, dimension, Jsonb(challenge.model_dump(mode="json"))),
            )
        return challenge

    async def insert_run(
        self,
        connection: AsyncConnection[DictRow],
        title: str,
        idea: str,
        request: VerdictRequest,
        fixture: RunFixture,
        *,
        message: str | None = None,
        agent: str = "orchestrator",
        status: RunStatus = RunStatus.QUEUED,
    ) -> None:
        run_id = UUID(request.run_id)
        request = request.model_copy(
            update={
                "idea_fingerprint": sha256(
                    dumps([title, idea], ensure_ascii=False).encode()
                ).hexdigest()
            }
        )
        await connection.execute(
            "INSERT INTO validation_runs "
            "(id, owner_id, title, idea, profile_version, request, idea_id, idea_version, fixture, status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                run_id,
                UUID(request.profile.user_id),
                title,
                idea,
                request.profile.version,
                Jsonb(request.model_dump(mode="json")),
                UUID(request.idea_id.removeprefix("idea-")),
                request.version,
                fixture,
                status.value,
            ),
        )
        await self.add_event(
            connection,
            run_id,
            1,
            status,
            agent,
            message
            or (
                "Validate request accepted."
                if request.version == 1
                else "Idea revision queued for validation."
            ),
            tool="POST /check" if agent == "critic" else None,
        )

    async def claim(self, *, live_lease_seconds: float = 60) -> Claim | None:
        lease_id = uuid4()
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "WITH next AS (SELECT id FROM validation_runs "
                    "WHERE status = 'queued' OR (status = 'running' AND lease_until <= now()) "
                    "ORDER BY created_at, id FOR UPDATE SKIP LOCKED LIMIT 1) "
                    "UPDATE validation_runs r SET status = 'running', lease_id = %s, "
                    "lease_until = now() + CASE WHEN r.fixture = 'live' THEN make_interval(secs => %s) "
                    "ELSE interval '30 seconds' END, attempts = r.attempts + 1, "
                    "event_count = r.event_count + 1, updated_at = now() FROM next WHERE r.id = next.id "
                    "RETURNING r.id, r.request, r.attempts, r.event_count, r.fixture",
                    (lease_id, live_lease_seconds),
                )
            ).fetchone()
            if row is None:
                return None
            live = None
            if row["fixture"] == "live":
                details = await (await connection.execute(
                    "SELECT l.scoring_request, l.public_search, l.scoring_result, g.approval, "
                    "previous.scoring_result AS previous_result FROM live_validation l "
                    "JOIN validation_guidance g USING (run_id) "
                    "LEFT JOIN live_validation previous ON previous.run_id = l.previous_run_id WHERE l.run_id = %s",
                    (row["id"],),
                )).fetchone()
                assert details is not None
                live = LiveClaim(
                    ValidationRequest.model_validate(details["scoring_request"]), details["public_search"],
                    details["approval"],
                    ValidationResponse.model_validate(details["scoring_result"]) if details["scoring_result"] else None,
                    ValidationResponse.model_validate(details["previous_result"]) if details["previous_result"] else None,
                )
            message = "Loaded live validation inputs." if live else "Loaded recorded evidence and scores."
            await self.add_event(
                connection,
                row["id"],
                row["event_count"],
                RunStatus.RUNNING,
                "orchestrator",
                "Recovered an interrupted validation."
                if row["attempts"] > 1
                else message,
            )
        return Claim(
            row["id"],
            lease_id,
            row["attempts"],
            VerdictRequest.model_validate(row["request"]),
            live,
        )

    async def snapshot(self, run_id: UUID, owner_id: UUID) -> RunSnapshot | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    f"SELECT {SUMMARY}, idea, result, error, {GUIDANCE} "
                    "FROM validation_runs WHERE id = %s AND owner_id = %s",
                    (run_id, owner_id),
                )
            ).fetchone()
        return RunSnapshot.model_validate(identifiers(row)) if row else None

    async def history(self, owner_id: UUID, limit: int, offset: int) -> RunHistory:
        async with self.pool.connection() as connection:
            rows = await (
                await connection.execute(
                    f"SELECT {SUMMARY} FROM validation_runs WHERE owner_id = %s "
                    "ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
                    (owner_id, limit + 1, offset),
                )
            ).fetchall()
        return page(rows, limit, offset)

    async def ideas(self, owner_id: UUID, limit: int, offset: int) -> RunHistory:
        async with self.pool.connection() as connection:
            rows = await (
                await connection.execute(
                    f"SELECT * FROM (SELECT DISTINCT ON (idea_id) {SUMMARY} FROM validation_runs "
                    "WHERE owner_id = %s ORDER BY idea_id, idea_version DESC) latest "
                    "ORDER BY created_at DESC, run_id DESC LIMIT %s OFFSET %s",
                    (owner_id, limit + 1, offset),
                )
            ).fetchall()
        return page(rows, limit, offset)

    async def versions(
        self, idea_id: UUID, owner_id: UUID, limit: int, offset: int
    ) -> RunHistory:
        async with self.pool.connection() as connection:
            rows = await (
                await connection.execute(
                    f"SELECT {SUMMARY} FROM validation_runs WHERE idea_id = %s AND owner_id = %s "
                    "ORDER BY idea_version DESC LIMIT %s OFFSET %s",
                    (idea_id, owner_id, limit + 1, offset),
                )
            ).fetchall()
        return page(rows, limit, offset)

    async def latest(self, idea_id: UUID, owner_id: UUID) -> RunWhatIfContext | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    f"SELECT {SUMMARY}, idea, result, error, fixture, request FROM validation_runs "
                    "WHERE idea_id = %s AND owner_id = %s ORDER BY idea_version DESC LIMIT 1",
                    (idea_id, owner_id),
                )
            ).fetchone()
        return RunWhatIfContext.model_validate(identifiers(row)) if row else None

    async def events(
        self, run_id: UUID, cursor: int
    ) -> tuple[RunStatus, list[RunEvent]] | None:
        async with self.pool.connection() as connection:
            state = await (
                await connection.execute(
                    "SELECT status FROM validation_runs WHERE id = %s", (run_id,)
                )
            ).fetchone()
            if state is None:
                return None
            rows = await (
                await connection.execute(
                    "SELECT event FROM validation_run_events WHERE run_id = %s AND sequence > %s ORDER BY sequence",
                    (run_id, cursor),
                )
            ).fetchall()
        return RunStatus(state["status"]), [
            RunEvent.model_validate(row["event"]) for row in rows
        ]

    async def record_tool_call(self, claim: Claim) -> bool:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "UPDATE validation_runs SET event_count = event_count + 1, updated_at = now() "
                    "WHERE id = %s AND lease_id = %s AND lease_until > now() RETURNING event_count",
                    (claim.run_id, claim.lease_id),
                )
            ).fetchone()
            if row is None:
                return False
            await self.add_event(
                connection,
                claim.run_id,
                row["event_count"],
                RunStatus.RUNNING,
                "verdict",
                "Evaluating the live scores." if claim.live else "Evaluating the recorded scores.",
                tool="POST /verdict",
            )
        return True

    async def start_live_scout(self, claim: Claim) -> bool:
        async with self.pool.connection() as connection:
            cursor = await connection.execute(
                "UPDATE live_validation l SET scout_started = true FROM validation_runs r "
                "WHERE l.run_id = r.id AND r.id = %s AND r.lease_id = %s AND r.lease_until > now() "
                "AND NOT l.scout_started",
                (claim.run_id, claim.lease_id),
            )
            return cursor.rowcount == 1

    async def save_live_scores(self, claim: Claim, result: ValidationResponse, request: VerdictRequest) -> bool:
        async with self.pool.connection() as connection:
            cursor = await connection.execute(
                "UPDATE validation_runs SET request = %s WHERE id = %s AND lease_id = %s AND lease_until > now()",
                (Jsonb(request.model_dump(mode="json")), claim.run_id, claim.lease_id),
            )
            if cursor.rowcount != 1:
                return False
            await connection.execute(
                "UPDATE live_validation SET scoring_result = %s WHERE run_id = %s",
                (Jsonb(result.model_dump(mode="json")), claim.run_id),
            )
            return True

    async def live_event(self, claim: Claim, agent: str, message: str, tool: str, usage: Usage | None = None) -> None:
        async with self.pool.connection() as connection:
            row = await (await connection.execute(
                "UPDATE validation_runs SET event_count = event_count + 1, updated_at = now() "
                "WHERE id = %s AND lease_id = %s AND lease_until > now() RETURNING event_count",
                (claim.run_id, claim.lease_id),
            )).fetchone()
            if row:
                await self.add_event(
                    connection, claim.run_id, row["event_count"], RunStatus.RUNNING,
                    agent, message, tool=tool, live_usage=usage,
                )

    async def finish(
        self,
        claim: Claim,
        message: str,
        result: VerdictResponse | None = None,
        *,
        duration_ms: float | None = None,
        verdict_cache: VerdictCacheStatus | None = None,
    ) -> None:
        status = RunStatus.COMPLETED if result else RunStatus.FAILED
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "UPDATE validation_runs SET status = %s, result = %s, error = %s, "
                    "lease_id = NULL, lease_until = NULL, event_count = event_count + 1, updated_at = now() "
                    "WHERE id = %s AND lease_id = %s AND lease_until > now() RETURNING event_count",
                    (
                        status.value,
                        Jsonb(result.model_dump(mode="json")) if result else None,
                        None if result else message,
                        claim.run_id,
                        claim.lease_id,
                    ),
                )
            ).fetchone()
            if row is not None:
                await self.add_event(
                    connection,
                    claim.run_id,
                    row["event_count"],
                    status,
                    "verdict"
                    if duration_ms is not None or result is None
                    else "orchestrator",
                    message,
                    tool="POST /verdict" if duration_ms is not None else None,
                    duration_ms=duration_ms,
                    verdict_cache=verdict_cache,
                )

    @staticmethod
    async def add_event(
        connection: AsyncConnection[DictRow],
        run_id: UUID,
        sequence: int,
        status: RunStatus,
        agent: str,
        message: str,
        *,
        tool: str | None = None,
        recorded_usage: Usage | None = None,
        live_usage: Usage | None = None,
        duration_ms: float | None = None,
        verdict_cache: VerdictCacheStatus | None = None,
    ) -> None:
        event = RunEvent(
            sequence=sequence,
            run_id=run_id.hex,
            status=status,
            agent=agent,
            message=message,
            tool=tool,
            recorded_usage=recorded_usage,
            live_usage=live_usage,
            duration_ms=duration_ms,
            verdict_cache=verdict_cache,
        )
        await connection.execute(
            "INSERT INTO validation_run_events (run_id, sequence, event) VALUES (%s, %s, %s)",
            (run_id, sequence, Jsonb(event.model_dump(mode="json"))),
        )
