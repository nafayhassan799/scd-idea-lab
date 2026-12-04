from datetime import datetime
from pathlib import Path
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from contracts.accounts import Account
from contracts.verdict import ProfileDetails, StudentProfile

MIGRATIONS = Path(__file__).with_name("migrations")


class PostgresAccounts:
    def __init__(self, database_url: str) -> None:
        self.pool = AsyncConnectionPool[AsyncConnection[DictRow]](
            conninfo=database_url,
            kwargs={"row_factory": dict_row},
            min_size=1,
            max_size=5,
            open=False,
            timeout=5,
        )

    async def migrate(self) -> None:
        async with self.pool.connection() as connection:
            await connection.execute("SELECT pg_advisory_xact_lock(4032002)")
            await connection.execute(
                "CREATE TABLE IF NOT EXISTS accounts_migrations (filename text PRIMARY KEY)"
            )
            rows = await (
                await connection.execute("SELECT filename FROM accounts_migrations")
            ).fetchall()
            applied = {row["filename"] for row in rows}
            for migration in sorted(MIGRATIONS.glob("*.sql")):
                if migration.name in applied:
                    continue
                await connection.execute(migration.read_text(encoding="utf-8"))
                await connection.execute(
                    "INSERT INTO accounts_migrations (filename) VALUES (%s)",
                    (migration.name,),
                )

    async def ready(self) -> None:
        async with self.pool.connection() as connection:
            await connection.execute("SELECT 1 FROM accounts_migrations LIMIT 1")

    async def create(self, account: Account, password_hash: str) -> bool:
        async with self.pool.connection() as connection:
            result = await connection.execute(
                "INSERT INTO users (id, email, password_hash) VALUES (%s, %s, %s) "
                "ON CONFLICT (email) DO NOTHING",
                (account.user_id, account.email, password_hash),
            )
            return result.rowcount == 1

    async def lookup_credentials(self, email: str) -> tuple[Account, str] | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "SELECT id AS user_id, email, password_hash FROM users WHERE email = %s",
                    (email,),
                )
            ).fetchone()
        if row is None:
            return None
        return Account(user_id=row["user_id"], email=row["email"]), row["password_hash"]

    async def add_session(
        self, user_id: UUID, digest: str, expires_at: datetime
    ) -> None:
        async with self.pool.connection() as connection:
            await connection.execute("DELETE FROM sessions WHERE expires_at <= now()")
            await connection.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                (digest, user_id, expires_at),
            )

    async def session_account(self, digest: str) -> Account | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "SELECT u.id AS user_id, u.email FROM sessions s "
                    "JOIN users u ON s.user_id = u.id WHERE s.token_hash = %s AND s.expires_at > now()",
                    (digest,),
                )
            ).fetchone()
        return Account.model_validate(row) if row else None

    async def delete_session(self, digest: str) -> None:
        async with self.pool.connection() as connection:
            await connection.execute(
                "DELETE FROM sessions WHERE token_hash = %s", (digest,)
            )

    async def profile(self, user_id: UUID) -> StudentProfile | None:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "SELECT version, details FROM profiles WHERE user_id = %s",
                    (user_id,),
                )
            ).fetchone()
        if row is None:
            return None
        return StudentProfile.model_validate(
            {
                **row["details"],
                "user_id": str(user_id),
                "version": row["version"],
            }
        )

    async def save_profile(
        self, user_id: UUID, details: ProfileDetails
    ) -> StudentProfile:
        async with self.pool.connection() as connection:
            row = await (
                await connection.execute(
                    "INSERT INTO profiles (user_id, details, version) VALUES (%s, %s, 1) "
                    "ON CONFLICT (user_id) DO UPDATE SET details = excluded.details, "
                    "version = profiles.version + (profiles.details IS DISTINCT FROM excluded.details)::int "
                    "RETURNING version",
                    (user_id, Jsonb(details.model_dump(mode="json"))),
                )
            ).fetchone()
        assert row is not None
        return StudentProfile(
            **details.model_dump(), user_id=str(user_id), version=row["version"]
        )
