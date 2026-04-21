"""
support.py — API для управления ботами поддержки.
Каждый проект имеет своего Агента поддержки с уникальной базой знаний.
"""
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db, Project, ProjectAgent
from app.core.security import get_current_user, encrypt_credentials, decrypt_credentials

router = APIRouter()


class SupportConfig(BaseModel):
    knowledge_base: str = ""          # Описание проекта для агента поддержки
    telegram_token: Optional[str] = None
    vk_group_token: Optional[str] = None
    vk_group_id: Optional[str] = None
    greeting: Optional[str] = None    # Кастомное приветствие


class SupportMessage(BaseModel):
    message: str
    user_id: str = "test_user"
    platform: str = "dashboard"       # Источник сообщения


@router.get("/{project_id}/config")
async def get_config(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Получить конфигурацию агента поддержки."""
    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == "support",
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        return {"configured": False, "knowledge_base": "", "platforms": {}}

    config = agent.config or {}
    platforms = {}
    if config.get("telegram_configured"):
        platforms["telegram"] = True
    if config.get("vk_configured"):
        platforms["vk"] = True

    return {
        "configured": bool(config.get("knowledge_base")),
        "knowledge_base": config.get("knowledge_base", ""),
        "greeting": config.get("greeting", ""),
        "platforms": platforms,
        "llm_provider": agent.llm_provider,
        "is_enabled": agent.is_enabled,
    }


@router.post("/{project_id}/configure")
async def configure_support(
    project_id: int,
    body: SupportConfig,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Настроить агента поддержки."""
    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == "support",
        )
    )
    agent = result.scalar_one_or_none()
    if not agent:
        raise HTTPException(404, "Support agent not found for this project")

    config = dict(agent.config or {})
    config["knowledge_base"] = body.knowledge_base
    config["greeting"] = body.greeting or ""

    # Telegram bot
    if body.telegram_token:
        ok, err = await _verify_telegram(body.telegram_token)
        if not ok:
            raise HTTPException(400, f"Telegram token invalid: {err}")
        config["telegram_token_encrypted"] = encrypt_credentials(body.telegram_token)
        config["telegram_configured"] = True

    # VK group
    if body.vk_group_token:
        ok, err = await _verify_vk(body.vk_group_token)
        if not ok:
            raise HTTPException(400, f"VK token invalid: {err}")
        config["vk_token_encrypted"] = encrypt_credentials(body.vk_group_token)
        config["vk_group_id"] = body.vk_group_id or ""
        config["vk_configured"] = True

    agent.config = config
    agent.is_enabled = True
    await db.commit()
    return {"ok": True, "message": "Support agent configured"}


@router.post("/{project_id}/test")
async def test_support(
    project_id: int,
    body: SupportMessage,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Протестировать агента поддержки — отправить сообщение и получить ответ."""
    from app.agents.all_agents import SupportAgent
    from app.core.llm_router import LLMProvider

    proj_result = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_result.scalar_one_or_none()
    if not project:
        raise HTTPException(404)

    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == "support",
        )
    )
    agent_cfg = result.scalar_one_or_none()
    config = agent_cfg.config or {} if agent_cfg else {}
    knowledge_base = config.get("knowledge_base", "")
    provider = LLMProvider(agent_cfg.llm_provider) if agent_cfg else LLMProvider.DEEPSEEK

    support = SupportAgent(
        project_id=project_id,
        project_name=project.name,
        llm_provider=provider,
        knowledge_base=knowledge_base,
    )

    result_data = await support.handle_message(body.message)
    return {
        "reply": result_data["reply"],
        "needs_owner": result_data["needs_owner"],
        "platform": body.platform,
    }


@router.get("/{project_id}/dialogs")
async def get_dialogs(
    project_id: int,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Получить историю обращений в поддержку."""
    from app.core.database import CommunityActivity
    result = await db.execute(
        select(CommunityActivity)
        .where(
            CommunityActivity.project_id == project_id,
            CommunityActivity.activity_type == "support_dialog",
        )
        .order_by(CommunityActivity.created_at.desc())
        .limit(limit)
    )
    dialogs = result.scalars().all()
    return [
        {
            "id": d.id,
            "platform": d.platform,
            "author_name": d.author_name,
            "content": d.content,
            "our_reply": d.our_reply,
            "status": d.status,
            "created_at": d.created_at.isoformat(),
        }
        for d in dialogs
    ]


async def _verify_telegram(token: str) -> tuple[bool, str]:
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"https://api.telegram.org/bot{token}/getMe")
            data = r.json()
            if data.get("ok"):
                return True, ""
            return False, data.get("description", "Unknown error")
    except Exception as e:
        return False, str(e)


async def _verify_vk(token: str) -> tuple[bool, str]:
    import httpx
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(
                "https://api.vk.com/method/groups.getById",
                params={"access_token": token, "v": "5.199"},
            )
            data = r.json()
            if "error" in data:
                return False, data["error"]["error_msg"]
            return True, ""
    except Exception as e:
        return False, str(e)
