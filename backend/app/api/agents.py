"""
agents.py — управление агентами: статус, переключение LLM, чат, логи.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db, ProjectAgent, AgentLog, AgentTask
from app.core.security import get_current_user
from app.core.llm_router import LLMProvider

router = APIRouter()


class AgentUpdate(BaseModel):
    is_enabled: Optional[bool] = None
    llm_provider: Optional[str] = None
    custom_system_prompt: Optional[str] = None

class ChatMessage(BaseModel):
    message: str


@router.get("/{project_id}")
async def list_agents(project_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(select(ProjectAgent).where(ProjectAgent.project_id == project_id))
    return [_agent_dict(a) for a in result.scalars().all()]


@router.patch("/{project_id}/{agent_type}")
async def update_agent(
    project_id: int, agent_type: str, body: AgentUpdate,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == agent_type,
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(404, "Agent not found")

    for field, value in body.model_dump(exclude_none=True).items():
        setattr(agent, field, value)
    await db.commit()
    return _agent_dict(agent)


@router.post("/{project_id}/{agent_type}/chat")
async def chat_with_agent(
    project_id: int, agent_type: str, body: ChatMessage,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    """Чат с конкретным агентом напрямую."""
    from app.agents.registry import get_agent
    from sqlalchemy import select
    from app.core.database import Project

    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(404, "Project not found")

    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == agent_type,
        )
    )
    agent_cfg = result.scalar_one_or_none()
    provider = LLMProvider(agent_cfg.llm_provider) if agent_cfg else LLMProvider.DEEPSEEK

    agent = get_agent(agent_type, project_id, project.name, provider)
    reply = await agent.chat(body.message)
    return {"reply": reply}


@router.get("/{project_id}/{agent_type}/logs")
async def agent_logs(
    project_id: int, agent_type: str, limit: int = 50,
    db: AsyncSession = Depends(get_db), _=Depends(get_current_user),
):
    result = await db.execute(
        select(AgentLog)
        .where(AgentLog.project_id == project_id, AgentLog.agent_type == agent_type)
        .order_by(AgentLog.created_at.desc())
        .limit(limit)
    )
    logs = result.scalars().all()
    return [{"id": l.id, "level": l.level, "action": l.action, "details": l.details, "created_at": l.created_at.isoformat()} for l in logs]


def _agent_dict(a: ProjectAgent) -> dict:
    return {
        "id": a.id, "project_id": a.project_id, "agent_type": a.agent_type,
        "is_enabled": a.is_enabled, "llm_provider": a.llm_provider,
        "last_active_at": a.last_active_at.isoformat() if a.last_active_at else None,
    }
