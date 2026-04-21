"""
strategies.py — управление маркетинговыми стратегиями.
Стратегии создаются агентами, утверждаются владельцем, хранятся с версиями.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone

from app.core.database import get_db, Strategy, Approval, Project
from app.core.security import get_current_user

router = APIRouter()


class StrategyCreate(BaseModel):
    content: dict
    submit_for_approval: bool = False


class StrategyUpdate(BaseModel):
    content: Optional[dict] = None
    status: Optional[str] = None


@router.get("/{project_id}")
async def list_strategies(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(Strategy)
        .where(Strategy.project_id == project_id)
        .order_by(Strategy.version.desc())
    )
    return [_strategy_dict(s) for s in result.scalars().all()]


@router.get("/{project_id}/active")
async def get_active_strategy(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Вернуть последнюю утверждённую стратегию."""
    result = await db.execute(
        select(Strategy)
        .where(Strategy.project_id == project_id, Strategy.status == "approved")
        .order_by(Strategy.version.desc())
        .limit(1)
    )
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(404, "No approved strategy found")
    return _strategy_dict(s)


@router.post("/{project_id}")
async def create_strategy(
    project_id: int,
    body: StrategyCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    # Определяем номер версии
    result = await db.execute(
        select(Strategy)
        .where(Strategy.project_id == project_id)
        .order_by(Strategy.version.desc())
        .limit(1)
    )
    last = result.scalar_one_or_none()
    version = (last.version + 1) if last else 1

    status = "pending_approval" if body.submit_for_approval else "draft"
    strategy = Strategy(
        project_id=project_id,
        version=version,
        content=body.content,
        status=status,
    )
    db.add(strategy)
    await db.flush()

    if body.submit_for_approval:
        await _create_approval(db, strategy, project_id)
        await _notify_owner(strategy, project_id, db)

    await db.commit()
    return _strategy_dict(strategy)


@router.patch("/{project_id}/{strategy_id}")
async def update_strategy(
    project_id: int,
    strategy_id: int,
    body: StrategyUpdate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(Strategy).where(Strategy.id == strategy_id, Strategy.project_id == project_id)
    )
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(404)
    if body.content is not None:
        s.content = body.content
    if body.status is not None:
        s.status = body.status
        if body.status == "approved":
            s.approved_at = datetime.now(timezone.utc)
    await db.commit()
    return _strategy_dict(s)


@router.post("/{project_id}/{strategy_id}/generate")
async def generate_strategy(
    project_id: int,
    strategy_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Запустить Стратега для генерации/обновления стратегии."""
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.core.database import ProjectAgent

    # Получаем проект
    proj_result = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_result.scalar_one_or_none()
    if not project:
        raise HTTPException(404)

    # LLM провайдер стратега
    agent_cfg_result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == AgentType.STRATEGIST,
        )
    )
    agent_cfg = agent_cfg_result.scalar_one_or_none()
    provider = LLMProvider(agent_cfg.llm_provider) if agent_cfg else LLMProvider.DEEPSEEK

    strategist = get_agent(AgentType.STRATEGIST, project_id, project.name, provider)

    # Берём данные исследования из последней задачи аналитика рынка
    from app.core.database import AgentTask
    research_result = await db.execute(
        select(AgentTask).where(
            AgentTask.project_id == project_id,
            AgentTask.agent_type == AgentType.MARKET_ANALYST,
            AgentTask.status == "completed",
        ).order_by(AgentTask.completed_at.desc()).limit(1)
    )
    research_task = research_result.scalar_one_or_none()
    research_data = research_task.output_data if research_task else {"note": "No research available yet"}

    strategy_content = await strategist.build_strategy(research_data)

    # Обновляем стратегию
    result = await db.execute(select(Strategy).where(Strategy.id == strategy_id))
    s = result.scalar_one_or_none()
    if s:
        s.content = strategy_content
        s.status = "pending_approval"
        await _create_approval(db, s, project_id)
        await _notify_owner(s, project_id, db)
        await db.commit()
        return _strategy_dict(s)

    raise HTTPException(404)


async def _create_approval(db: AsyncSession, strategy: Strategy, project_id: int):
    # Удаляем старый pending approval для этой стратегии если есть
    old_result = await db.execute(
        select(Approval).where(
            Approval.project_id == project_id,
            Approval.entity_type == "strategy",
            Approval.status == "pending",
        )
    )
    for old in old_result.scalars().all():
        old.status = "superseded"

    approval = Approval(
        project_id=project_id,
        approval_type="strategy",
        entity_id=strategy.id,
        entity_type="strategy",
        title=f"Стратегия v{strategy.version}",
        message="Стратег подготовил маркетинговую стратегию. Требует утверждения.",
        data=strategy.content,
        status="pending",
    )
    db.add(approval)


async def _notify_owner(strategy: Strategy, project_id: int, db: AsyncSession):
    from app.services.vk_notifier import notify_approval_needed
    proj_result = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_result.scalar_one_or_none()
    project_name = project.name if project else f"Проект #{project_id}"
    await notify_approval_needed(
        entity_type="Стратегия",
        entity_title=f"v{strategy.version}",
        entity_id=strategy.id,
        project_name=project_name,
    )


def _strategy_dict(s: Strategy) -> dict:
    return {
        "id": s.id,
        "project_id": s.project_id,
        "version": s.version,
        "content": s.content,
        "status": s.status,
        "approved_at": s.approved_at.isoformat() if s.approved_at else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }
