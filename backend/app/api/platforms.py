"""platforms.py — подключение и настройка платформ per-проект."""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timezone

from app.core.database import get_db, ProjectPlatform
from app.core.security import get_current_user, encrypt_credentials, decrypt_credentials

router = APIRouter()

SUPPORTED_PLATFORMS = ["vk", "telegram", "youtube", "rutube", "instagram", "dzen"]
CONTENT_TYPES = ["post", "video", "carousel", "story", "short", "article"]


class PlatformConfig(BaseModel):
    platform: str
    is_enabled: bool = True
    content_types: List[str] = []
    credentials: Optional[dict] = None  # токены/ключи


@router.get("/{project_id}")
async def list_platforms(project_id: int, db=Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(ProjectPlatform).where(ProjectPlatform.project_id == project_id))
    platforms = result.scalars().all()
    return [_platform_dict(p) for p in platforms]


@router.post("/{project_id}/configure")
async def configure_platform(project_id: int, body: PlatformConfig, db=Depends(get_db), _=Depends(get_current_user)):
    if body.platform not in SUPPORTED_PLATFORMS:
        raise HTTPException(400, f"Unsupported platform. Supported: {SUPPORTED_PLATFORMS}")

    result = await db.execute(
        select(ProjectPlatform).where(
            ProjectPlatform.project_id == project_id,
            ProjectPlatform.platform == body.platform,
        )
    )
    platform = result.scalar_one_or_none()

    credentials_encrypted = None
    verified_at = None

    if body.credentials:
        # Проверяем ключи перед сохранением
        ok, error = await _verify_credentials(body.platform, body.credentials)
        if not ok:
            raise HTTPException(400, f"Credentials verification failed: {error}")
        credentials_encrypted = encrypt_credentials(json.dumps(body.credentials))
        verified_at = datetime.now(timezone.utc)

    if platform:
        platform.is_enabled = body.is_enabled
        platform.content_types = body.content_types
        if credentials_encrypted:
            platform.credentials_encrypted = credentials_encrypted
            platform.credentials_verified_at = verified_at
    else:
        platform = ProjectPlatform(
            project_id=project_id,
            platform=body.platform,
            is_enabled=body.is_enabled,
            content_types=body.content_types,
            credentials_encrypted=credentials_encrypted,
            credentials_verified_at=verified_at,
        )
        db.add(platform)

    await db.commit()
    return _platform_dict(platform)


async def _verify_credentials(platform: str, credentials: dict) -> tuple[bool, Optional[str]]:
    """Проверить работоспособность ключей."""
    import httpx
    try:
        if platform == "vk":
            token = credentials.get("group_token") or credentials.get("user_token")
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get("https://api.vk.com/method/groups.getById", params={"access_token": token, "v": "5.199"})
                data = r.json()
                if "error" in data:
                    return False, data["error"]["error_msg"]
            return True, None

        elif platform == "telegram":
            token = credentials.get("bot_token")
            async with httpx.AsyncClient(timeout=5) as c:
                r = await c.get(f"https://api.telegram.org/bot{token}/getMe")
                data = r.json()
                if not data.get("ok"):
                    return False, data.get("description", "Invalid token")
            return True, None

        elif platform == "youtube":
            # OAuth проверка — пока заглушка
            return True, None

        return True, None
    except Exception as e:
        return False, str(e)


def _platform_dict(p: ProjectPlatform) -> dict:
    return {
        "id": p.id, "project_id": p.project_id, "platform": p.platform,
        "is_enabled": p.is_enabled, "content_types": p.content_types,
        "credentials_set": bool(p.credentials_encrypted),
        "credentials_verified_at": p.credentials_verified_at.isoformat() if p.credentials_verified_at else None,
    }
