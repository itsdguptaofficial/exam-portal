import re
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserRecord(BaseModel):
    id: str                                # "usr_<uuid4>"
    username: str = Field(min_length=3, max_length=32)
    email: str
    full_name: str = Field(min_length=1, max_length=100)
    password_hash: str                     # bcrypt hash string
    role: Literal["student", "admin"]
    active_session_jti: Optional[str] = None  # Single-active-session lock token
    created_at: str                        # ISO-8601 UTC timestamp
    updated_at: str                        # ISO-8601 UTC timestamp


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: str = Field(min_length=5, max_length=120)
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        cleaned = value.strip()
        if not USERNAME_RE.match(cleaned):
            raise ValueError("Username must be 3-32 characters (letters, numbers, underscore only).")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name is required.")
        return cleaned


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    role: Literal["student", "admin"]

    @classmethod
    def from_record(cls, user: UserRecord) -> "UserPublic":
        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
        )
