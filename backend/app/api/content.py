"""content.py"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional, List

from app.core.database import get_db, ContentItem
from app.core.security import get_current_user

router = APIRouter()


class ContentCreate(BaseModel):
    content_type: str
    title: Optional[str] = None
    body_text: Optional[str] = None
    media_urls: List[str] = []
    metadata: dict = {}


@router.get("/{project_id}")
async def list_content(
    project_id: int, status: Optional[str] = None, content_type: Optional[str] = None,
    limit: int = 50, offset: int = 0,
    db=Depends(get_db), _=Depends(get_current_user),
):
    q = select(ContentItem).where(ContentItem.project_id == project_id)
    if status:
        q = q.where(ContentItem.status == status)
    if content_type:
        q = q.where(ContentItem.content_type == content_type)
    q = q.order_by(ContentItem.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    return [_content_dict(c) for c in result.scalars().all()]


@router.get("/{project_id}/{content_id}")
async def get_content(project_id: int, content_id: int, db=Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(
        select(ContentItem).where(ContentItem.id == content_id, ContentItem.project_id == project_id)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(404)
    return _content_dict(c)


@router.patch("/{project_id}/{content_id}")
async def update_content(
    project_id: int, content_id: int, body: ContentCreate,
    db=Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(select(ContentItem).where(ContentItem.id == content_id))
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(404)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(c, field, value)
    await db.commit()
    return _content_dict(c)


def _content_dict(c: ContentItem) -> dict:
    return {
        "id": c.id, "project_id": c.project_id, "content_type": c.content_type,
        "title": c.title, "body_text": c.body_text, "media_urls": c.media_urls,
        "metadata": c.metadata, "status": c.status,
        "created_by_agent": c.created_by_agent,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }
