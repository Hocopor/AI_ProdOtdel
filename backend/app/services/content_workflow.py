"""
Content Workflow — оркестрирует полный цикл создания контента.
От контент-плана до запланированной публикации.

Вызывается CMO-агентом или вручную из API.
"""
import asyncio
import structlog
from datetime import datetime, timedelta, timezone, date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import (
    AsyncSessionLocal, Project, ProjectPlatform, ProjectAgent,
    ContentPlan, ContentItem, Publication, Approval, Strategy,
)
from app.core.llm_router import LLMProvider
from app.agents.registry import get_agent
from app.agents.base import AgentType
from app.services.vk_notifier import notify_approval_needed, send_vk_notify, NotifyLevel

log = structlog.get_logger()


async def run_full_pipeline(project_id: int) -> dict:
    """
    Запустить полный цикл для проекта:
    1. Аналитик рынка → исследование
    2. Стратег → стратегия (на утверждение)
    3. (после утверждения) Контент-плановик → план
    4. Копирайтер + Визуальный продюсер → контент
    5. SEO → оптимизация
    6. На утверждение → в очередь
    """
    async with AsyncSessionLocal() as db:
        proj = await db.execute(select(Project).where(Project.id == project_id))
        project = proj.scalar_one_or_none()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        log.info("Starting full pipeline", project=project.name)

        # 1. Исследование рынка
        analyst = await _get_agent(db, project_id, project.name, AgentType.MARKET_ANALYST)
        research = await analyst.research(
            project.description or f"Проект: {project.name}"
        )
        await _save_agent_task(db, project_id, AgentType.MARKET_ANALYST, "research", research)

        # 2. Стратегия
        strategist = await _get_agent(db, project_id, project.name, AgentType.STRATEGIST)
        strategy_content = await strategist.build_strategy(research)

        from app.core.database import Strategy as StrategyModel
        last = await db.execute(
            select(StrategyModel).where(StrategyModel.project_id == project_id)
            .order_by(StrategyModel.version.desc()).limit(1)
        )
        last_s = last.scalar_one_or_none()
        version = (last_s.version + 1) if last_s else 1

        strategy = StrategyModel(
            project_id=project_id,
            version=version,
            content=strategy_content,
            status="pending_approval",
        )
        db.add(strategy)
        await db.flush()

        approval = Approval(
            project_id=project_id,
            approval_type="strategy",
            entity_id=strategy.id,
            entity_type="strategy",
            title=f"Стратегия v{version}",
            message="Стратег подготовил маркетинговую стратегию. Требует утверждения перед созданием контент-плана.",
            data=strategy_content,
            status="pending",
        )
        db.add(approval)
        await db.commit()

        await notify_approval_needed(
            entity_type="Стратегия",
            entity_title=f"v{version}",
            entity_id=strategy.id,
            project_name=project.name,
        )

        log.info("Strategy created, waiting for approval", project=project.name, strategy_id=strategy.id)
        return {
            "status": "waiting_approval",
            "strategy_id": strategy.id,
            "message": "Исследование и стратегия готовы. Жди уведомления в ВК для утверждения.",
        }


async def run_content_creation(project_id: int, plan_data: dict, platforms: list[str]) -> dict:
    """
    Создать контент по утверждённому плану.
    Вызывается после утверждения стратегии и контент-плана.
    """
    async with AsyncSessionLocal() as db:
        proj = await db.execute(select(Project).where(Project.id == project_id))
        project = proj.scalar_one_or_none()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        copywriter     = await _get_agent(db, project_id, project.name, AgentType.COPYWRITER)
        visual         = await _get_agent(db, project_id, project.name, AgentType.VISUAL_PRODUCER)
        seo            = await _get_agent(db, project_id, project.name, AgentType.SEO)
        content_items  = []

        for entry in plan_data.get("plan", []):
            platform     = entry.get("platform", "vk")
            content_type = entry.get("content_type", "post")
            topic        = entry.get("topic", "")
            angle        = entry.get("angle", "")
            publish_date = entry.get("date", str(date.today()))
            publish_time = entry.get("publish_time", "10:00")

            log.info("Creating content item", platform=platform, topic=topic)

            brief = {
                "topic": topic,
                "angle": angle,
                "platform": platform,
                "content_type": content_type,
                "format_notes": entry.get("format_notes", ""),
                "hashtags": entry.get("hashtags", []),
            }

            # Текст
            body_text = await copywriter.write(brief, platform)

            # SEO-оптимизация для текстового контента
            if content_type in ("post", "article"):
                keywords = await seo.generate_keywords(topic, project.name)
                body_text = await seo.optimize_content(body_text, platform, keywords[:5])

            # Планируем визуал (если нужен)
            visual_plan = None
            if content_type in ("video", "carousel", "short", "reel", "story"):
                visual_plan = await visual.plan_visual(str(brief))

            # Сохраняем контент-единицу
            scheduled_dt = datetime.strptime(
                f"{publish_date} {publish_time}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=timezone.utc)

            item = ContentItem(
                project_id=project_id,
                content_type=content_type,
                title=topic,
                body_text=body_text,
                metadata={
                    "hashtags": entry.get("hashtags", []),
                    "platform": platform,
                    "visual_plan": visual_plan,
                    "scheduled_for": scheduled_dt.isoformat(),
                },
                status="pending_approval",
                created_by_agent=AgentType.COPYWRITER,
            )
            db.add(item)
            await db.flush()

            # Approval для каждой единицы контента
            approval = Approval(
                project_id=project_id,
                approval_type="content",
                entity_id=item.id,
                entity_type="content",
                title=f"{platform.upper()}: {topic[:60]}",
                message=f"Контент для {platform} на {publish_date}. Проверь текст и параметры.",
                data={
                    "body_text": body_text,
                    "platform": platform,
                    "content_type": content_type,
                    "scheduled_for": scheduled_dt.isoformat(),
                    "visual_plan": visual_plan,
                },
                status="pending",
            )
            db.add(approval)
            content_items.append(item.id)

        await db.commit()

        await send_vk_notify(
            f"Готово {len(content_items)} единиц контента — ждут утверждения в дашборде.",
            NotifyLevel.APPROVAL,
            project.name,
        )

        log.info("Content batch created", count=len(content_items))
        return {"created": len(content_items), "item_ids": content_items}


async def schedule_approved_content(project_id: int, content_id: int, platform: str, scheduled_for: datetime) -> Publication:
    """После утверждения контента — поставить в очередь публикации."""
    async with AsyncSessionLocal() as db:
        pub = Publication(
            content_id=content_id,
            project_id=project_id,
            platform=platform,
            status="scheduled",
            scheduled_for=scheduled_for,
        )
        db.add(pub)
        await db.commit()
        log.info("Publication scheduled", content_id=content_id, platform=platform, at=scheduled_for)
        return pub


# ─── Helpers ──────────────────────────────────────────────
async def _get_agent(db: AsyncSession, project_id: int, project_name: str, agent_type: AgentType):
    result = await db.execute(
        select(ProjectAgent).where(
            ProjectAgent.project_id == project_id,
            ProjectAgent.agent_type == agent_type,
        )
    )
    cfg = result.scalar_one_or_none()
    provider = LLMProvider(cfg.llm_provider) if cfg else LLMProvider.DEEPSEEK
    return get_agent(agent_type, project_id, project_name, provider)


async def _save_agent_task(db: AsyncSession, project_id: int, agent_type: AgentType, task_type: str, output: dict):
    from app.core.database import AgentTask
    task = AgentTask(
        project_id=project_id,
        agent_type=agent_type,
        task_type=task_type,
        status="completed",
        output_data=output,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(task)
    await db.flush()
