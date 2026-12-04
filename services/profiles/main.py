from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from os import environ
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import OperationalError
from psycopg_pool import PoolTimeout

from contracts.accounts import Account, Credentials, Session
from contracts.verdict import ProfileDetails, StudentProfile
from services.profiles.auth import Accounts, token_hash
from services.profiles.repository import PostgresAccounts
from services.request_errors import redact_invalid_input

bearer = HTTPBearer(auto_error=False)


def unauthorized(detail: str = "Invalid or expired session.") -> HTTPException:
    return HTTPException(
        status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        url = database_url or environ.get("DATABASE_URL")
        if not url and not environ.get("PGHOST"):
            raise RuntimeError("DATABASE_URL is required for the profiles service.")
        repository = PostgresAccounts(url or "")
        await repository.pool.open()
        try:
            await repository.pool.wait(timeout=10)
            await repository.migrate()
            application.state.repository = repository
            application.state.accounts = await Accounts.create(repository)
            yield
        finally:
            await repository.pool.close()

    application = FastAPI(title="Idea Generator Profiles", lifespan=lifespan)
    redact_invalid_input(application)

    def repository() -> PostgresAccounts:
        return application.state.repository

    def accounts() -> Accounts:
        return application.state.accounts

    async def session_digest(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    ) -> str:
        if credentials is None or len(credentials.credentials) != 43:
            raise unauthorized()
        return token_hash(credentials.credentials)

    async def current_user(digest: Annotated[str, Depends(session_digest)]) -> Account:
        account = await repository().session_account(digest)
        if account is None:
            raise unauthorized()
        return account

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/ready")
    async def ready() -> dict[str, str]:
        try:
            await repository().ready()
        except (OperationalError, PoolTimeout) as error:
            raise HTTPException(
                status_code=503, detail="Profile database is unavailable."
            ) from error
        return {"status": "ready"}

    @application.post("/auth/register", status_code=201)
    async def register(body: Credentials) -> Account:
        account = await accounts().register(body)
        if account is None:
            raise HTTPException(
                status_code=409, detail="This email is already registered."
            )
        return account

    @application.post("/auth/login")
    async def login(body: Credentials) -> Session:
        session = await accounts().login(body)
        if session is None:
            raise unauthorized("Invalid email or password.")
        return session

    @application.post("/auth/logout", status_code=204)
    async def logout(digest: Annotated[str, Depends(session_digest)]) -> Response:
        await repository().delete_session(digest)
        return Response(status_code=204)

    @application.get("/profile")
    async def get_profile(
        user: Annotated[Account, Depends(current_user)],
    ) -> StudentProfile:
        profile = await repository().profile(user.user_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="Save a profile first.")
        return profile

    @application.put("/profile")
    async def save_profile(
        body: ProfileDetails, user: Annotated[Account, Depends(current_user)]
    ) -> StudentProfile:
        return await repository().save_profile(user.user_id, body)

    @application.get("/auth/session")
    async def get_session(user: Annotated[Account, Depends(current_user)]) -> Account:
        return user

    return application


app = create_app()
