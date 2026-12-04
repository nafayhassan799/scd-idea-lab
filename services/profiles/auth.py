from asyncio import to_thread
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from contracts.accounts import Account, Credentials, Session
from services.profiles.repository import PostgresAccounts

PASSWORD_HASHER = PasswordHasher()


def token_hash(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, repository: PostgresAccounts, dummy_hash: str) -> None:
        self.repository = repository
        self.dummy_hash = dummy_hash

    @classmethod
    async def create(cls, repository: PostgresAccounts) -> "Accounts":
        dummy_hash = await to_thread(PASSWORD_HASHER.hash, token_urlsafe(32))
        return cls(repository, dummy_hash)

    async def register(self, credentials: Credentials) -> Account | None:
        account = Account.model_validate(
            {"user_id": uuid4(), "email": credentials.email.casefold()}
        )
        signed_password = await to_thread(
            PASSWORD_HASHER.hash, credentials.password.get_secret_value()
        )
        if await self.repository.create(account, signed_password):
            return account
        return None

    async def login(self, credentials: Credentials) -> Session | None:
        stored = await self.repository.lookup_credentials(credentials.email.casefold())
        password_hash = self.dummy_hash if stored is None else stored[1]
        try:
            await to_thread(
                PASSWORD_HASHER.verify,
                password_hash,
                credentials.password.get_secret_value(),
            )
        except VerifyMismatchError:
            return None
        if stored is None:
            return None
        account = stored[0]
        token = token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(hours=12)
        await self.repository.add_session(
            account.user_id, token_hash(token), expires_at
        )
        return Session(account=account, access_token=token, expires_at=expires_at)
