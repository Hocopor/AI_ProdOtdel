"""
Celery задачи агентов: мониторинг буфера контента и комментариев.
"""
import asyncio
import structlog
from celery import shared_task

log = structlog.get_logger()


@shared_task(name="app.tasks.agents.check_content_buffer")
def check_content_buffer():
    asyncio.run(_check_buffer_async())


async def _check_buffer_async():
    """Проверить буфер контента — если < 25 дней, запросить создание нового."""
    from app.core.database import AsyncSessionLocal, Project, Publication
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.services.vk_notifier import send_vk_notify, NotifyLevel
    from sqlalchemy import select, func, and_
    from datetime import date

    async with AsyncSessionLocal() as db:
        projects = await db.execute(select(Project).where(Project.status == "active"))

        for project in projects.scalars().all():
            # Считаем дней в очереди
            result = await db.execute(
                select(func.max(Publication.scheduled_for))
                .where(
                    and_(
                        Publication.project_id == project.id,
                        Publication.status == "scheduled",
                    )
                )
            )
            max_date = result.scalar()
            days_ahead = (max_date.date() - date.today()).days if max_date else 0

            log.info("Buffer check", project=project.name, days_ahead=days_ahead)

            if days_ahead < 25:
                log.warning("Buffer low, requesting content generation", project=project.name, days_ahead=days_ahead)

                # Уведомляем CMO — нужен новый контент
                cmo = get_agent(AgentType.CMO, project.id, project.name, LLMProvider.DEEPSEEK)
                message = await cmo.think(
                    f"Буфер публикаций критически низкий: {days_ahead} дней. "
                    f"Нужно срочно создать контент ещё на {30 - days_ahead} дней. "
                    f"Поставь задачи Контент-плановику и попроси ускориться.",
                    temperature=0.5,
                )

                # Уведомляем владельца
                await send_vk_notify(
                    f"⚠️ Буфер контента низкий: {days_ahead} дней\nАгенты уже работают над пополнением очереди.",
                    NotifyLevel.WARNING,
                    project.name,
                )


@shared_task(name="app.tasks.agents.monitor_community")
def monitor_community():
    asyncio.run(_monitor_community_async())


async def _monitor_community_async():
    """Мониторить комментарии на всех платформах и отвечать."""
    from app.core.database import AsyncSessionLocal, Project, ProjectPlatform, Publication, CommunityActivity
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.services.platform_adapters.dispatcher import get_new_comments, post_comment_reply
    from app.services.vk_notifier import notify_agent_needs_you
    from sqlalchemy import select, and_

    async with AsyncSessionLocal() as db:
        projects = await db.execute(select(Project).where(Project.status == "active"))

        for project in projects.scalars().all():
            # Получаем активные платформы проекта
            platforms_result = await db.execute(
                select(ProjectPlatform).where(
                    and_(
                        ProjectPlatform.project_id == project.id,
                        ProjectPlatform.is_enabled == True,
                    )
                )
            )
            platforms = platforms_result.scalars().all()

            community = get_agent(AgentType.COMMUNITY, project.id, project.name, LLMProvider.DEEPSEEK)

            for platform in platforms:
                try:
                    # Получаем новые комментарии с платформы
                    new_comments = await get_new_comments(
                        platform=platform.platform,
                        project_id=project.id,
                        db=db,
                    )

                    for comment in new_comments:
                        # Определяем тональность
                        sentiment = await community.analyze_sentiment(comment["text"])

                        # Сохраняем в БД
                        activity = CommunityActivity(
                            project_id=project.id,
                            platform=platform.platform,
                            external_id=comment["id"],
                            author_name=comment.get("author_name"),
                            author_id=comment.get("author_id"),
                            content=comment["text"],
                            sentiment=sentiment,
                            status="pending",
                        )
                        db.add(activity)
                        await db.flush()

                        # Формируем ответ
                        reply = await community.draft_reply(
                            comment=comment["text"],
                            context=f"Проект: {project.name}",
                        )

                        # Проверяем — нужно ли звать владельца
                        escalation_keywords = ["возврат", "обман", "суд", "претензия", "мошенник"]
                        needs_escalation = any(kw in comment["text"].lower() for kw in escalation_keywords)

                        if needs_escalation:
                            await notify_agent_needs_you(
                                agent_name="Комьюнити-менеджер",
                                situation=f"Серьёзный комментарий на {platform.platform}:\n«{comment['text'][:300]}»",
                                project_name=project.name,
                            )
                            activity.status = "escalated"
                        else:
                            # Публикуем ответ
                            try:
                                await post_comment_reply(
                                    platform=platform.platform,
                                    comment_id=comment["id"],
                                    reply_text=reply,
                                    project_id=project.id,
                                    db=db,
                                )
                                activity.our_reply = reply
                                activity.status = "replied"
                                from datetime import datetime, timezone
                                activity.replied_at = datetime.now(timezone.utc)
                            except Exception as e:
                                log.warning("Reply failed", error=str(e))
                                activity.status = "failed"

                        await db.commit()

                except Exception as e:
                    log.error("Community monitoring failed", platform=platform.platform, project=project.name, error=str(e))
