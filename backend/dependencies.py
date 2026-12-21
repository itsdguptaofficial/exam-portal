from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse

from backend.models.user import UserRecord
from backend.services.auth_service import decode_access_token
from backend.storage.repositories import users_repo


def _extract_bearer_token(authorization: Optional[str]) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header.",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected Bearer token.",
        )
    return parts[1].strip()


def get_current_user(authorization: Optional[str] = Header(default=None)) -> UserRecord:
    token = _extract_bearer_token(authorization)
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    token_jti = payload.get("jti")
    if not user_id or not token_jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )
    user = users_repo.get(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists.",
        )
    if user.active_session_jti is None or user.active_session_jti != token_jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "SESSION_SUPERSEDED", "detail": "Logged in from another device"},
        )
    return user


def require_admin(current_user: UserRecord = Depends(get_current_user)) -> UserRecord:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )
    return current_user


def require_student(current_user: UserRecord = Depends(get_current_user)) -> UserRecord:
    if current_user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student account required.",
        )
    return current_user


def session_error_response(code: str, detail: str, http_status: int = 403) -> JSONResponse:
    return JSONResponse(status_code=http_status, content={"code": code, "detail": detail})
