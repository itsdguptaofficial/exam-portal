from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple
from uuid import uuid4

import bcrypt
import jwt
from fastapi import HTTPException, status

from backend.config import settings
from backend.models.user import RegisterRequest, UserRecord
from backend.storage.repositories import (
    find_user_by_identifier,
    new_id,
    utc_now_iso,
    users_repo,
)


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user: UserRecord, jti: Optional[str] = None) -> Tuple[str, str, int]:
    token_jti = jti or uuid4().hex
    expires_delta = timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    now = datetime.now(timezone.utc)
    exp = now + expires_delta
    payload = {
        "sub": user.id,
        "role": user.role,
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, token_jti, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> Dict:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "TOKEN_EXPIRED", "detail": "Authentication token has expired."},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "detail": "Invalid authentication token."},
        )


def register_user(req: RegisterRequest) -> UserRecord:
    if not settings.ALLOW_SELF_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled.",
        )

    username_lower = req.username.lower()
    email_lower = req.email.lower()
    now_iso = utc_now_iso()
    pw_hash = hash_password(req.password)

    def _create(items: dict) -> UserRecord:
        for existing in items.values():
            if existing.get("username", "").lower() == username_lower:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Username is already taken.",
                )
            if existing.get("email", "").lower() == email_lower:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered.",
                )
        record = UserRecord(
            id=new_id("usr"),
            username=req.username,
            email=email_lower,
            full_name=req.full_name,
            password_hash=pw_hash,
            role="student",
            active_session_jti=None,
            created_at=now_iso,
            updated_at=now_iso,
        )
        items[record.id] = record.model_dump()
        return record

    return users_repo.transaction(_create)


def login_user(identifier: str, password: str) -> Tuple[str, int, UserRecord]:
    user = find_user_by_identifier(identifier)
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    token, jti, expires_in = create_access_token(user)
    now_iso = utc_now_iso()

    def _set_jti(items: dict) -> UserRecord:
        entry = items.get(user.id)
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found.",
            )
        entry["active_session_jti"] = jti
        entry["updated_at"] = now_iso
        return UserRecord.model_validate(entry)

    updated_user = users_repo.transaction(_set_jti)
    return token, expires_in, updated_user


def logout_user(user_id: str) -> None:
    now_iso = utc_now_iso()

    def _clear_jti(items: dict) -> None:
        entry = items.get(user_id)
        if entry is not None:
            entry["active_session_jti"] = None
            entry["updated_at"] = now_iso

    users_repo.transaction(_clear_jti)
