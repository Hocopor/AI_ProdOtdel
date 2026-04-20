"""
Celery задачи аналитики: сбор метрик с платформ и генерация отчётов.
"""
import asyncio
import structlog
from datetime import date, timedelta
from celery import shared_task

log = structlog.get_logger()


@shared_task(name="app.tasks.analytics.collect_all_metrics")
def collect_all_metrics():
    asyncio.run(_collect_metrics_async())


async def _collect_metrics_async():
    """Собрать метрики со всех опубликованных постов всех проектов."""
    from app.core.database import AsyncSessionLocal, Publication, ProjectPlatform, PublicationMetric
    from app.services.platform_adapters.dispatcher import get_post_metrics
    from sqlalchemy import select, and_
    from datetime import datetime, timezone

    async with AsyncSessionLocal() as db:
        # Опубликованные посты за последние 90 дней
        since = date.today() - timedelta(days=90)
        result = await db.execute(
            select(Publication).where(
                and_(
                    Publication.status == "published",
                    Publication.published_at >= since,
                    Publication.platform_post_id.isnot(None),
                )
            ).limit(200)
        )
        publications = result.scalars().all()
        log.info("Collecting metrics", count=len(publications))

        for pub in publications:
            try:
                metrics = await get_post_metrics(
                    platform=pub.platform,
                    post_id=pub.platform_post_id,
                    project_id=pub.project_id,
                    db=db,
                )
                if not metrics:
                    continue

                # Считаем ER
                followers = metrics.get("followers", 1) or 1
                er = ((metrics.get("likes", 0) + metrics.get("comments", 0) + metrics.get("saves", 0))
                      / max(metrics.get("reach", followers), 1)) * 100

                metric = PublicationMetric(
                    publication_id=pub.id,
                    platform=pub.platform,
                    views=metrics.get("views", 0),
                    likes=metrics.get("likes", 0),
                    comments=metrics.get("comments", 0),
                    shares=metrics.get("shares", 0),
                    saves=metrics.get("saves", 0),
                    reach=metrics.get("reach", 0),
                    impressions=metrics.get("impressions", 0),
                    clicks=metrics.get("clicks", 0),
                    er_percent=round(er, 2),
                )
                db.add(metric)

            except Exception as e:
                log.warning("Metrics collection failed", pub_id=pub.id, platform=pub.platform, error=str(e))

        await db.commit()
        log.info("Metrics collected")


@shared_task(name="app.tasks.analytics.generate_daily_report")
def generate_daily_report():
    asyncio.run(_generate_daily_report_async())


async def _generate_daily_report_async():
    """Ежедневный отчёт — KPI-аналитик анализирует данные за вчера."""
    from app.core.database import AsyncSessionLocal, Project, AnalyticsReport, Approval
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.services.vk_notifier import notify_approval_needed
    from sqlalchemy import select, func
    from datetime import datetime, timezone

    yesterday = date.today() - timedelta(days=1)

    async with AsyncSessionLocal() as db:
        projects = await db.execute(select(Project).where(Project.status == "active"))
        for project in projects.scalars().all():
            try:
                # Собираем данные за вчера
                from app.core.database import Publication, PublicationMetric
                from sqlalchemy import and_
                metrics_result = await db.execute(
                    select(
                        func.sum(PublicationMetric.views),
                        func.sum(PublicationMetric.likes),
                        func.sum(PublicationMetric.comments),
                        func.sum(PublicationMetric.reach),
                        func.avg(PublicationMetric.er_percent),
                    )
                    .join(Publication, PublicationMetric.publication_id == Publication.id)
                    .where(
                        and_(
                            Publication.project_id == project.id,
                            func.date(Publication.published_at) == yesterday,
                        )
                    )
                )
                row = metrics_result.one()
                metrics_data = {
                    "date": str(yesterday),
                    "views": int(row[0] or 0),
                    "likes": int(row[1] or 0),
                    "comments": int(row[2] or 0),
                    "reach": int(row[3] or 0),
                    "avg_er": float(row[4] or 0),
                }

                # KPI-аналитик пишет отчёт
                analyst = get_agent(AgentType.KPI_ANALYST, project.id, project.name, LLMProvider.DEEPSEEK)
                analysis = await analyst.analyze_period(metrics_data, "daily")

                # Сохраняем отчёт
                report = AnalyticsReport(
                    project_id=project.id,
                    period_type="daily",
                    period_start=yesterday,
                    period_end=yesterday,
                    report_data=metrics_data,
                    suggestions=analysis.get("suggestions", []),
                    status="draft",
                )
                db.add(report)
                await db.flush()

                log.info("Daily report created", project_id=project.id, report_id=report.id)

            except Exception as e:
                log.error("Daily report failed", project_id=project.id, error=str(e))

        await db.commit()
