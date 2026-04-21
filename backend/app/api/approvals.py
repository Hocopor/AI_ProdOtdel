"""approvals.py"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone

from app.core.database import get_db, Approval, ContentItem, Strategy, ContentPlan
from app.core.security import get_current_user

router = APIRouter()


class ApprovalDecision(BaseModel):
    decision: str          # approved / rejected / revision_requested
    feedback: Optional[str] = None


@router.get("/{project_id}")
async def list_approvals(
    project_id: int, status: str = "pending",
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(
        select(Approval)
        .where(Approval.project_id == project_id, Approval.status == status)
        .order_by(Approval.created_at.desc())
    )
    approvals = result.scalars().all()
    return [_approval_dict(a) for a in approvals]


@router.post("/{project_id}/{approval_id}/decide")
async def decide_approval(
    project_id: int, approval_id: int, body: ApprovalDecision,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(select(Approval).where(Approval.id == approval_id))
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(404, "Approval not found")

    approval.status = body.decision
    approval.feedback_text = body.feedback
    approval.resolved_at = datetime.now(timezone.utc)

    # Применяем решение к сущности
    if body.decision == "approved":
        await _apply_approval(db, approval)
    elif body.decision in ("rejected", "revision_requested") and body.feedback:
        await _handle_rejection(db, approval, body.feedback)

    await db.commit()
    return {"ok": True, "status": body.decision}


async def _apply_approval(db: AsyncSession, approval: Approval):
    now = datetime.now(timezone.utc)
    if approval.entity_type == "content":
        await db.execute(
            update(ContentItem).where(ContentItem.id == approval.entity_id)
            .values(status="approved", approved_at=now)
        )
        # Автоматически создаём запись в очереди публикаций
        await _auto_schedule_content(db, approval)
    elif approval.entity_type == "strategy":
        await db.execute(
            update(Strategy).where(Strategy.id == approval.entity_id)
            .values(status="approved", approved_at=now)
        )
    elif approval.entity_type == "content_plan":
        await db.execute(
            update(ContentPlan).where(ContentPlan.id == approval.entity_id)
            .values(status="approved", approved_at=now)
        )


async def _auto_schedule_content(db: AsyncSession, approval: Approval):
    """При утверждении контента — поставить в очередь публикаций."""
    from app.core.database import Publication
    data = approval.data or {}
    scheduled_for_str = data.get("scheduled_for")
    platform = data.get("platform")

    if not scheduled_for_str or not platform:
        return  # Нет данных для планирования

    try:
        scheduled_for = datetime.fromisoformat(scheduled_for_str)
        if scheduled_for.tzinfo is None:
            scheduled_for = scheduled_for.replace(tzinfo=timezone.utc)

        pub = Publication(
            content_id=approval.entity_id,
            project_id=approval.project_id,
            platform=platform,
            status="scheduled",
            scheduled_for=scheduled_for,
        )
        db.add(pub)
    except Exception:
        pass  # Ошибка парсинга даты — пропускаем


async def _handle_rejection(db: AsyncSession, approval: Approval, feedback: str):
    """Запускаем доработку через CMO."""
    # TODO: создать agent_task на доработку
    pass


def _approval_dict(a: Approval) -> dict:
    return {
        "id": a.id, "project_id": a.project_id, "approval_type": a.approval_type,
        "entity_id": a.entity_id, "entity_type": a.entity_type, "title": a.title,
        "message": a.message, "data": a.data, "status": a.status,
        "feedback_text": a.feedback_text,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
