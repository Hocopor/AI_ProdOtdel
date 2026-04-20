"""Auth router — единственный пользователь (владелец)."""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from app.core.config import settings
from app.core.security import (
    verify_password, hash_password,
    create_access_token, create_refresh_token,
    decode_token, get_current_user,
)

router = APIRouter()

# Хэш пароля владельца — вычисляется один раз при запуске
_ADMIN_HASH = hash_password(settings.ADMIN_PASSWORD)


class LoginRequest(BaseModel):
    password: str

class RefreshRequest(BaseModel):
    refresh_token: str

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest):
    if not verify_password(body.password, _ADMIN_HASH):
        raise HTTPException(status_code=401, detail="Wrong password")

    data = {"sub": "owner"}
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest):
    payload = decode_token(body.refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Not a refresh token")

    data = {"sub": payload["sub"]}
    return TokenResponse(
        access_token=create_access_token(data),
        refresh_token=create_refresh_token(data),
    )


@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {"user": "owner", "sub": user.get("sub")}
