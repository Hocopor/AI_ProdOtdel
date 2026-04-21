"""content_plans.py — CRUD контент-планов и запуск генерации."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime, timezone

from app.core.database import get_db, ContentPlan, Strategy, Project, Approval, ProjectAgent
from app.core.security import get_current_user

router = APIRouter()


class ContentPlanCreate(BaseModel):
    period_start: str   # YYYY-MM-DD
    period_end: str
    plan_data: dict
    submit_for_approval: bool = False


@router.get("/{project_id}")
async def list_plans(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(ContentPlan)
        .where(ContentPlan.project_id == project_id)
        .order_by(ContentPlan.created_at.desc())
    )
    return [_plan_dict(p) for p in result.scalars().all()]


@router.get("/{project_id}/active")
async def get_active_plan(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(ContentPlan)
        .where(ContentPlan.project_id == project_id, ContentPlan.status == "approved")
        .order_by(ContentPlan.period_start.desc())
        .limit(1)
    )
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(404, "No approved content plan")
    return _plan_dict(p)


@router.post("/{project_id}")
async def create_plan(
    project_id: int,
    body: ContentPlanCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    status = "pending_approval" if body.submit_for_approval else "draft"
    plan = ContentPlan(
        project_id=project_id,
        period_start=date.fromisoformat(body.period_start),
        period_end=date.fromisoformat(body.period_end),
        plan_data=body.plan_data,
        status=status,
    )
    db.add(plan)
    await db.flush()

    if body.submit_for_approval:
        await _create_approval(db, plan, project_id)

    await db.commit()
    return _plan_dict(plan)


@router.patch("/{project_id}/{plan_id}")
async def update_plan(
    project_id: int,
    plan_id: int,
    body: ContentPlanCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    result = await db.execute(
        select(ContentPlan).where(ContentPlan.id == plan_id, ContentPlan.project_id == project_id)
    )
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404)
    plan.plan_data = body.plan_data
    if body.submit_for_approval:
        plan.status = "pending_approval"
        await _create_approval(db, plan, project_id)
    await db.commit()
    return _plan_dict(plan)


@router.post("/{project_id}/generate")
async def generate_plan(
    project_id: int,
    days: int = 30,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Запустить Контент-плановика для создания плана на N дней."""
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider

    proj = await db.execute(select(Project).where(Project.id == project_id))
    project = proj.scalar_one_or_none()
    if not project:
        raise HTTPException(404)

    # Берём активную стратегию
    strat = await db.execute(
        select(Strategy)
        .where(Strategy.project_id == project_id, Strategy.status == "approved")
        .order_by(Strategy.version.desc()).limit(1)
    )
    strategy = strat.scalar_one_or_none()
    strategy_content = strategy.content if strategy else {"note": "Стратегия ещё не утверждена"}

    # Активные платформы
    from app.core.database import ProjectPlatform
    from sqlalchemy import and_
    plat = await db.execute(
        select(ProjectPlatform).where(
            and_(ProjectPlatform.project_id == project_id, ProjectPlatform.is_enabled == True)
        )
    )
    platforms = [p.platform for p in plat.scalars().all()] or ["vk", "telegram"]

    # LLM провайдер
    ag = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == AgentType.CONTENT_PLANNER,
        )
    )
    ag_cfg = ag.scalar_one_or_none()
    provider = LLMProvider(ag_cfg.llm_provider) if ag_cfg else LLMProvider.DEEPSEEK

    planner = get_agent(AgentType.CONTENT_PLANNER, project_id, project.name, provider)
    plan_data = await planner.create_plan(strategy_content, platforms, days)

    # Вычисляем период
    today = date.today()
    from datetime import timedelta
    period_end = today + timedelta(days=days)

    plan = ContentPlan(
        project_id=project_id,
        period_start=today,
        period_end=period_end,
        plan_data=plan_data,
        status="pending_approval",
    )
    db.add(plan)
    await db.flush()
    await _create_approval(db, plan, project_id)
    await db.commit()

    from app.services.vk_notifier import notify_approval_needed
    await notify_approval_needed(
        entity_type="Контент-план",
        entity_title=f"{today} — {period_end}",
        entity_id=plan.id,
        project_name=project.name,
    )

    return _plan_dict(plan)


@router.post("/{project_id}/{plan_id}/generate-content")
async def generate_content_from_plan(
    project_id: int,
    plan_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """После утверждения плана — запустить создание контента по нему."""
    result = await db.execute(
        select(ContentPlan).where(ContentPlan.id == plan_id, ContentPlan.project_id == project_id)
    )
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404)
    if plan.status != "approved":
        raise HTTPException(400, "Plan must be approved before generating content")

    from app.core.database import ProjectPlatform
    from sqlalchemy import and_
    plat = await db.execute(
        select(ProjectPlatform).where(
            and_(ProjectPlatform.project_id == project_id, ProjectPlatform.is_enabled == True)
        )
    )
    platforms = [p.platform for p in plat.scalars().all()]

    from app.services.content_workflow import run_content_creation
    result_data = await run_content_creation(project_id, plan.plan_data, platforms)
    return result_data


async def _create_approval(db: AsyncSession, plan: ContentPlan, project_id: int):
    approval = Approval(
        project_id=project_id,
        approval_type="content_plan",
        entity_id=plan.id,
        entity_type="content_plan",
        title=f"Контент-план {plan.period_start} — {plan.period_end}",
        message="Контент-плановик подготовил план публикаций. Проверь темы, форматы и расписание.",
        data=plan.plan_data,
        status="pending",
    )
    db.add(approval)


def _plan_dict(p: ContentPlan) -> dict:
    return {
        "id": p.id, "project_id": p.project_id,
        "period_start": str(p.period_start), "period_end": str(p.period_end),
        "plan_data": p.plan_data, "status": p.status,
        "approved_at": p.approved_at.isoformat() if p.approved_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
