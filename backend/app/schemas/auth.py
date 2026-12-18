"""Auth and user-administration schemas."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "analyst", "viewer"]

# Deliberately permissive (the demo accounts use the reserved ``.local`` domain), but it
# rejects anything that is clearly not an address.
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[A-Za-z0-9-]{2,63}$")


def _normalise_email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL_RE.match(value):
        raise ValueError("not a valid email address")
    return value


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=256)

    _email = field_validator("email")(_normalise_email)


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=10, max_length=256)
    full_name: str = Field(default="", max_length=120)

    _email = field_validator("email")(_normalise_email)

    @field_validator("password")
    @classmethod
    def _strong_enough(cls, value: str) -> str:
        if value.strip() != value or len(set(value)) < 4:
            raise ValueError("password is too weak")
        return value


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime
    is_guest: bool = False


class SessionOut(BaseModel):
    """Returned by login, refresh and me. ``csrf_token`` must be echoed in X-CSRF-Token."""

    user: UserOut
    csrf_token: str


class UserUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None
    full_name: str | None = Field(default=None, max_length=120)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    user_email: str | None = None
    action: str
    target: str
    details: dict[str, object]
    ip: str | None
    created_at: datetime
