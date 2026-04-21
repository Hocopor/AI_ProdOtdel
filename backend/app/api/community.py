"""
community.py — управление активностью комьюнити: комментарии, ответы, эскалации.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone

from app.core.database import get_db, CommunityActivity
from app.core.security import get_current_user

router = APIRouter()


class ReplyRequest(BaseModel):
    reply_text: str
    publish: bool = True  # True = опубликовать на платформе, False = только сохранить


@router.get("/{project_id}")
async def list_activity(
    project_id: int,
    status: Optional[str] = None,
    platform: Optional[str] = None,
    sentiment: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    q = select(CommunityActivity).where(CommunityActivity.project_id == project_id)
    if status:
        q = q.where(CommunityActivity.status == status)
    if platform:
        q = q.where(CommunityActivity.platform == platform)
    if sentiment:
        q = q.where(CommunityActivity.sentiment == sentiment)
    q = q.order_by(CommunityActivity.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    return [_activity_dict(a) for a in result.scalars().all()]


@router.get("/{project_id}/stats")
async def community_stats(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Статистика по комментариям: тональность, статусы, платформы."""
    from sqlalchemy import func

    sentiment_result = await db.execute(
        select(CommunityActivity.sentiment, func.count().label("cnt"))
        .where(CommunityActivity.project_id == project_id)
        .group_by(CommunityActivity.sentiment)
    )
    by_sentiment = {r.sentiment: r.cnt for r in sentiment_result}

    status_result = await db.execute(
        select(CommunityActivity.status, func.count().label("cnt"))
        .where(CommunityActivity.project_id == project_id)
        .group_by(CommunityActivity.status)
    )
    by_status = {r.status: r.cnt for r in status_result}

    platform_result = await db.execute(
        select(CommunityActivity.platform, func.count().label("cnt"))
        .where(CommunityActivity.project_id == project_id)
        .group_by(CommunityActivity.platform)
    )
    by_platform = {r.platform: r.cnt for r in platform_result}

    return {
        "by_sentiment": by_sentiment,
        "by_status": by_status,
        "by_platform": by_platform,
        "pending_count": by_status.get("pending", 0),
        "escalated_count": by_status.get("escalated", 0),
    }


@router.post("/{project_id}/{activity_id}/reply")
async def reply_to_comment(
    project_id: int,
    activity_id: int,
    body: ReplyRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Ответить на комментарий (вручную или от агента)."""
    result = await db.execute(
        select(CommunityActivity).where(
            CommunityActivity.id == activity_id,
            CommunityActivity.project_id == project_id,
        )
    )
    activity = result.scalar_one_or_none()
    if not activity:
        raise HTTPException(404)

    if body.publish and activity.external_id:
        from app.services.platform_adapters.dispatcher import post_comment_reply
        await post_comment_reply(
            platform=activity.platform,
            comment_id=activity.external_id,
            reply_text=body.reply_text,
            project_id=project_id,
            db=db,
        )

    activity.our_reply = body.reply_text
    activity.status = "replied"
    activity.replied_at = datetime.now(timezone.utc)
    await db.commit()
    return _activity_dict(activity)


@router.post("/{project_id}/{activity_id}/escalate")
async def escalate_to_owner(
    project_id: int,
    activity_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Эскалировать к владельцу."""
    result = await db.execute(
        select(CommunityActivity).where(CommunityActivity.id == activity_id)
    )
    activity = result.scalar_one_or_none()
    if not activity:
        raise HTTPException(404)

    activity.status = "escalated"
    await db.commit()

    from app.services.vk_notifier import notify_agent_needs_you
    from app.core.database import Project
    proj = await db.execute(select(Project).where(Project.id == project_id))
    project = proj.scalar_one_or_none()
    await notify_agent_needs_you(
        agent_name="Комьюнити-менеджер",
        situation=f"Комментарий на {activity.platform} требует твоего ответа:\n«{activity.content[:300]}»",
        project_name=project.name if project else f"#{project_id}",
    )
    return _activity_dict(activity)


@router.post("/{project_id}/{activity_id}/ignore")
async def ignore_comment(
    project_id: int,
    activity_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(CommunityActivity).where(CommunityActivity.id == activity_id)
    )
    activity = result.scalar_one_or_none()
    if not activity:
        raise HTTPException(404)
    activity.status = "ignored"
    await db.commit()
    return _activity_dict(activity)


@router.post("/{project_id}/{activity_id}/ai-reply")
async def generate_ai_reply(
    project_id: int,
    activity_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Попросить Комьюнити-агента сформулировать ответ (без публикации)."""
    result = await db.execute(
        select(CommunityActivity).where(CommunityActivity.id == activity_id)
    )
    activity = result.scalar_one_or_none()
    if not activity:
        raise HTTPException(404)

    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.core.database import Project, ProjectAgent

    proj_result = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_result.scalar_one_or_none()

    agent_cfg_result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == AgentType.COMMUNITY,
        )
    )
    agent_cfg = agent_cfg_result.scalar_one_or_none()
    provider = LLMProvider(agent_cfg.llm_provider) if agent_cfg else LLMProvider.DEEPSEEK

    community = get_agent(AgentType.COMMUNITY, project_id, project.name if project else "", provider)
    reply = await community.draft_reply(
        comment=activity.content,
        context=f"Проект: {project.name if project else project_id}. Платформа: {activity.platform}",
    )
    return {"suggested_reply": reply}


def _activity_dict(a: CommunityActivity) -> dict:
    return {
        "id": a.id,
        "project_id": a.project_id,
        "platform": a.platform,
        "activity_type": a.activity_type,
        "author_name": a.author_name,
        "content": a.content,
        "sentiment": a.sentiment,
        "status": a.status,
        "our_reply": a.our_reply,
        "replied_at": a.replied_at.isoformat() if a.replied_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
