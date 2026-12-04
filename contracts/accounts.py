"""Credentials, identity, and session responses for the gateway and profile service."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, EmailStr, Field, SecretStr

from contracts.verdict import Contract


class Credentials(Contract):
    model_config = ConfigDict(str_strip_whitespace=False)
    email: EmailStr
    password: Annotated[SecretStr, Field(min_length=8, max_length=128)]


class Account(Contract):
    user_id: UUID
    email: EmailStr


class Session(Contract):
    account: Account
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
