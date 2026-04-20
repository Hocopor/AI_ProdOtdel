"""
Безопасность: JWT-токены, шифрование API-ключей платформ, rate limiting.
"""
import time
import base64
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings

# ─── Пароли ───────────────────────────────────────────────
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_ctx.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_ctx.verify(plain, hashed)

# ─── JWT ──────────────────────────────────────────────────
def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload["type"] = "access"
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

def create_refresh_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload["type"] = "refresh"
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

# ─── Шифрование API-ключей платформ ───────────────────────
def _get_fernet() -> Fernet:
    # Fernet требует 32 байта в base64url — берём из ENCRYPTION_KEY
    key_bytes = settings.ENCRYPTION_KEY.encode()[:32].ljust(32, b"0")
    return Fernet(base64.urlsafe_b64encode(key_bytes))

def encrypt_credentials(data: str) -> str:
    return _get_fernet().encrypt(data.encode()).decode()

def decrypt_credentials(encrypted: str) -> str:
    return _get_fernet().decrypt(encrypted.encode()).decode()

# ─── Rate Limiting ─────────────────────────────────────────
class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Простой in-memory rate limiter.
    100 запросов/минуту на IP. При превышении — 429.
    """
    def __init__(self, app, requests_per_minute: int = 100):
        super().__init__(app)
        self.rpm = requests_per_minute
        self._counts: dict[str, list[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next):
        # Health check — без лимита
        if request.url.path == "/api/health":
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        now = time.time()
        window = now - 60

        timestamps = [t for t in self._counts[ip] if t > window]
        timestamps.append(now)
        self._counts[ip] = timestamps

        if len(timestamps) > self.rpm:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests"},
                headers={"Retry-After": "60"},
            )

        return await call_next(request)

# ─── Dependency: получить текущего пользователя ───────────
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return payload
