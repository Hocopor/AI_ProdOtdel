"""
sora.py — HTTP API для управления очередью Sora-генераций.
Агенты и фронтенд отправляют задачи сюда, а не напрямую в воркер.
"""
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.core.security import get_current_user
from app.services.sora_queue import sora_queue, SoraJob, SoraJobStatus
from app.core.config import settings

router = APIRouter()


class SoraSubmitRequest(BaseModel):
    content_item_id: int
    project_id: int
    prompt: str
    gen_type: str = "video"          # "video" | "image"
    aspect_ratio: str = "16:9"       # "16:9" | "9:16" | "1:1"
    duration_seconds: int = 5        # только для video


class SoraStatusResponse(BaseModel):
    job_id: str
    status: str
    result_path: Optional[str] = None
    error: Optional[str] = None
    active_video_slots: int
    max_video_slots: int
    queue_length: int


@router.post("/submit")
async def submit_generation(
    body: SoraSubmitRequest,
    _=Depends(get_current_user),
):
    """Поставить задачу генерации в очередь."""
    job_id = str(uuid.uuid4())

    job = SoraJob(
        job_id=job_id,
        project_id=body.project_id,
        content_item_id=body.content_item_id,
        prompt=body.prompt,
        gen_type=body.gen_type,
        aspect_ratio=body.aspect_ratio,
        duration_seconds=body.duration_seconds,
    )

    await sora_queue.enqueue(job)

    active = await sora_queue.active_video_count()
    qlen = await sora_queue.queue_length()

    return {
        "job_id": job_id,
        "status": "queued",
        "position_in_queue": qlen,
        "active_video_slots": active,
        "max_video_slots": settings.SORA_MAX_CONCURRENT,
        "message": (
            f"Задача поставлена в очередь. Активных видео: {active}/{settings.SORA_MAX_CONCURRENT}"
            if body.gen_type == "video"
            else "Задача поставлена в очередь генерации изображений"
        ),
    }


@router.get("/status/{job_id}", response_model=SoraStatusResponse)
async def get_status(
    job_id: str,
    _=Depends(get_current_user),
):
    """Проверить статус задачи генерации."""
    job = await sora_queue.get_result(job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    active = await sora_queue.active_video_count()
    qlen = await sora_queue.queue_length()

    return SoraStatusResponse(
        job_id=job_id,
        status=job.status,
        result_path=job.result_path,
        error=job.error,
        active_video_slots=active,
        max_video_slots=settings.SORA_MAX_CONCURRENT,
        queue_length=qlen,
    )


@router.get("/queue")
async def queue_overview(_=Depends(get_current_user)):
    """Обзор состояния очереди Sora."""
    active = await sora_queue.active_video_count()
    qlen = await sora_queue.queue_length()

    return {
        "active_video_jobs": active,
        "max_concurrent_video": settings.SORA_MAX_CONCURRENT,
        "video_slots_free": max(0, settings.SORA_MAX_CONCURRENT - active),
        "pending_in_queue": qlen,
        "sora_configured": bool(settings.SORA_EMAIL and settings.SORA_PASSWORD),
    }


@router.post("/plan-visual")
async def plan_visual_for_content(
    project_id: int,
    content_item_id: int,
    brief: str,
    _=Depends(get_current_user),
):
    """Попросить Визуального продюсера спланировать и запустить генерацию."""
    from app.core.database import AsyncSessionLocal, ProjectAgent, Project
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        proj = await db.execute(select(Project).where(Project.id == project_id))
        project = proj.scalar_one_or_none()
        if not project:
            raise HTTPException(404, "Project not found")

        ag = await db.execute(
            select(ProjectAgent).where(
                ProjectAgent.project_id == project_id,
                ProjectAgent.agent_type == AgentType.VISUAL_PRODUCER,
            )
        )
        ag_cfg = ag.scalar_one_or_none()
        provider = LLMProvider(ag_cfg.llm_provider) if ag_cfg else LLMProvider.DEEPSEEK

    visual = get_agent(AgentType.VISUAL_PRODUCER, project_id, project.name, provider)
    plan = await visual.plan_visual(brief)

    # Автоматически ставим в очередь если план готов
    if plan.get("sora_prompt"):
        job_id = str(uuid.uuid4())
        job = SoraJob(
            job_id=job_id,
            project_id=project_id,
            content_item_id=content_item_id,
            prompt=plan["sora_prompt"],
            gen_type=plan.get("content_type", "image"),
            aspect_ratio=plan.get("aspect_ratio", "1:1"),
            duration_seconds=plan.get("duration_seconds", 5),
        )
        await sora_queue.enqueue(job)
        plan["job_id"] = job_id
        plan["queued"] = True

    return plan
