"""publications.py"""
import json
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import aiofiles
from pathlib import Path

from app.core.database import get_db, Publication, ContentItem
from app.core.security import get_current_user

router = APIRouter()
MEDIA_DIR = Path("/app/media/uploads")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)


class ManualPublishRequest(BaseModel):
    content_id: Optional[int] = None    # существующий контент
    body_text: Optional[str] = None     # или новый текст
    platforms: List[str]                # ["vk", "telegram", ...]
    scheduled_for: Optional[str] = None # ISO datetime или null = сейчас


@router.get("/{project_id}")
async def list_publications(
    project_id: int, status: Optional[str] = None, limit: int = 50,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    q = select(Publication).where(Publication.project_id == project_id)
    if status:
        q = q.where(Publication.status == status)
    q = q.order_by(Publication.scheduled_for.desc()).limit(limit)
    result = await db.execute(q)
    return [_pub_dict(p) for p in result.scalars().all()]


@router.post("/{project_id}/schedule")
async def schedule_publication(
    project_id: int, body: ManualPublishRequest,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    """Запланировать публикацию (ручная или из контента)."""
    from datetime import timezone

    scheduled = (
        datetime.fromisoformat(body.scheduled_for).replace(tzinfo=timezone.utc)
        if body.scheduled_for
        else datetime.now(timezone.utc)
    )

    pubs = []
    for platform in body.platforms:
        pub = Publication(
            content_id=body.content_id,
            project_id=project_id,
            platform=platform,
            status="scheduled",
            scheduled_for=scheduled,
        )
        db.add(pub)
        pubs.append(pub)

    await db.commit()
    return {"scheduled": len(pubs), "platforms": body.platforms, "scheduled_for": scheduled.isoformat()}


@router.post("/{project_id}/upload")
async def upload_media(
    project_id: int,
    file: UploadFile = File(...),
    _=Depends(get_current_user),
):
    """Загрузить медиафайл для ручной публикации."""
    suffix = Path(file.filename).suffix
    filename = f"manual_{project_id}_{int(datetime.now().timestamp())}{suffix}"
    save_path = MEDIA_DIR / filename

    async with aiofiles.open(save_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    return {"path": str(save_path), "filename": filename, "size": len(content)}


@router.delete("/{project_id}/{publication_id}")
async def cancel_publication(
    project_id: int, publication_id: int,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(select(Publication).where(Publication.id == publication_id))
    pub = result.scalar_one_or_none()
    if not pub or pub.status == "published":
        raise HTTPException(400, "Cannot cancel")
    pub.status = "cancelled"
    await db.commit()
    return {"ok": True}


@router.get("/{project_id}/queue/status")
async def queue_status(
    project_id: int,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    """Сколько дней контента в очереди."""
    from sqlalchemy import func
    from datetime import timezone, date
    result = await db.execute(
        select(func.count(), func.max(Publication.scheduled_for))
        .where(Publication.project_id == project_id, Publication.status == "scheduled")
    )
    count, max_date = result.one()
    today = date.today()
    days_ahead = (max_date.date() - today).days if max_date else 0
    return {"scheduled_count": count, "days_ahead": days_ahead, "buffer_ok": days_ahead >= 25}


def _pub_dict(p: Publication) -> dict:
    return {
        "id": p.id, "content_id": p.content_id, "platform": p.platform,
        "status": p.status,
        "scheduled_for": p.scheduled_for.isoformat() if p.scheduled_for else None,
        "published_at": p.published_at.isoformat() if p.published_at else None,
        "platform_url": p.platform_url, "error_message": p.error_message,
    }
