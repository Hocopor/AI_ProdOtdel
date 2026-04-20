from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db, Project, ProjectAgent
from app.core.security import get_current_user
from app.agents.base import AgentType

router = APIRouter()

AGENT_TYPES = [t.value for t in AgentType]


# ─── Схемы ────────────────────────────────────────────────
class ProjectCreate(BaseModel):
    name: str
    description: Optional[str] = None

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    settings: Optional[dict] = None


# ─── Эндпоинты ────────────────────────────────────────────
@router.get("/")
async def list_projects(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    result = await db.execute(
        select(Project).where(Project.status != "deleted").order_by(Project.created_at.desc())
    )
    projects = result.scalars().all()
    return [_project_dict(p) for p in projects]


@router.post("/")
async def create_project(
    body: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    project = Project(name=body.name, description=body.description)
    db.add(project)
    await db.flush()

    # Создаём агентов для проекта (все выключены по умолчанию, кроме CMO)
    for agent_type in AGENT_TYPES:
        agent = ProjectAgent(
            project_id=project.id,
            agent_type=agent_type,
            is_enabled=(agent_type == AgentType.CMO),
            llm_provider="deepseek",
        )
        db.add(agent)

    await db.commit()
    await db.refresh(project)
    return _project_dict(project)


@router.get("/{project_id}")
async def get_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    project = await _get_or_404(db, project_id)
    return _project_dict(project)


@router.patch("/{project_id}")
async def update_project(
    project_id: int,
    body: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    project = await _get_or_404(db, project_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(project, field, value)
    await db.commit()
    return _project_dict(project)


@router.delete("/{project_id}")
async def delete_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    project = await _get_or_404(db, project_id)
    project.status = "deleted"
    await db.commit()
    return {"ok": True}


# ─── Задача CMO: начать продвижение проекта ───────────────
class StartPromotionRequest(BaseModel):
    description: str        # текст / содержимое .md
    source_path: Optional[str] = None  # путь к исходникам

@router.post("/{project_id}/start-promotion")
async def start_promotion(
    project_id: int,
    body: StartPromotionRequest,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """Запускает полный цикл: CMO → Аналитик → Стратег → ..."""
    from app.agents.cmo import CMOAgent
    from app.core.llm_router import LLMProvider

    project = await _get_or_404(db, project_id)

    # Получаем конфиг агента CMO
    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == AgentType.CMO,
        )
    )
    agent_config = result.scalar_one_or_none()
    provider = LLMProvider(agent_config.llm_provider) if agent_config else LLMProvider.DEEPSEEK

    cmo = CMOAgent(project_id=project.id, project_name=project.name, llm_provider=provider)
    plan = await cmo.handle_new_project(body.description)

    return {"status": "started", "plan": plan}


# ─── Helpers ──────────────────────────────────────────────
async def _get_or_404(db: AsyncSession, project_id: int) -> Project:
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project or project.status == "deleted":
        raise HTTPException(status_code=404, detail="Project not found")
    return project

def _project_dict(p: Project) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "description": p.description,
        "status": p.status,
        "settings": p.settings,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
