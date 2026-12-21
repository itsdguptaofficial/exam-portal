from fastapi import APIRouter, Depends, status

from backend.dependencies import get_current_user
from backend.models.user import LoginRequest, RegisterRequest, UserPublic, UserRecord
from backend.services.auth_service import login_user, logout_user, register_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    user = register_user(payload)
    return {"user": UserPublic.from_record(user).model_dump()}


@router.post("/login")
def login(payload: LoginRequest):
    token, expires_in, user = login_user(payload.identifier, payload.password)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_seconds": expires_in,
        "user": UserPublic.from_record(user).model_dump(),
    }


@router.post("/logout")
def logout(current_user: UserRecord = Depends(get_current_user)):
    logout_user(current_user.id)
    return {"message": "Logged out"}


@router.get("/me")
def me(current_user: UserRecord = Depends(get_current_user)):
    return UserPublic.from_record(current_user).model_dump()
