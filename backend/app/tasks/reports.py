"""
Долгосрочные отчёты: месячный, квартальный, полугодовой, годовой.
Добавляются в Celery Beat расписание.
"""
import asyncio
import structlog
from datetime import date, timedelta
from celery import shared_task

log = structlog.get_logger()


def get_period_dates(period_type: str):
    """Вернуть (start, end) для нужного периода."""
    today = date.today()
    if period_type == "monthly":
        # Прошлый месяц
        first_this = today.replace(day=1)
        last_month_end = first_this - timedelta(days=1)
        return last_month_end.replace(day=1), last_month_end
    elif period_type == "quarterly":
        # Прошлый квартал
        month = today.month
        quarter = (month - 1) // 3
        if quarter == 0:
            year, q_start = today.year - 1, 10
        else:
            year, q_start = today.year, (quarter - 1) * 3 + 1
        start = date(year, q_start, 1)
        end_month = q_start + 2
        end = date(year, end_month, 1) + timedelta(days=32)
        end = end.replace(day=1) - timedelta(days=1)
        return start, end
    elif period_type == "biweekly":
        end = today - timedelta(days=1)
        start = end - timedelta(days=13)
        return start, end
    elif period_type == "yearly":
        last_year = today.year - 1
        return date(last_year, 1, 1), date(last_year, 12, 31)
    return today - timedelta(days=30), today


@shared_task(name="app.tasks.analytics.generate_periodic_report")
def generate_periodic_report(period_type: str = "monthly"):
    asyncio.run(_generate_periodic_async(period_type))


async def _generate_periodic_async(period_type: str):
    from app.core.database import AsyncSessionLocal, Project, AnalyticsReport, Approval
    from app.core.database import Publication, PublicationMetric
    from app.agents.registry import get_agent
    from app.agents.base import AgentType
    from app.core.llm_router import LLMProvider
    from app.services.vk_notifier import notify_approval_needed, send_vk_notify, NotifyLevel
    from sqlalchemy import select, func, and_
    from datetime import datetime, timezone

    start, end = get_period_dates(period_type)
    log.info("Generating periodic report", period=period_type, start=start, end=end)

    async with AsyncSessionLocal() as db:
        projects = await db.execute(select(Project).where(Project.status == "active"))

        for project in projects.scalars().all():
            try:
                # Собираем метрики за период
                result = await db.execute(
                    select(
                        func.sum(PublicationMetric.views).label("views"),
                        func.sum(PublicationMetric.likes).label("likes"),
                        func.sum(PublicationMetric.comments).label("comments"),
                        func.sum(PublicationMetric.shares).label("shares"),
                        func.sum(PublicationMetric.saves).label("saves"),
                        func.sum(PublicationMetric.reach).label("reach"),
                        func.avg(PublicationMetric.er_percent).label("avg_er"),
                        func.count(Publication.id).label("publications_count"),
                    )
                    .join(Publication, PublicationMetric.publication_id == Publication.id)
                    .where(
                        and_(
                            Publication.project_id == project.id,
                            func.date(Publication.published_at).between(start, end),
                        )
                    )
                )
                row = result.one()

                # Топ по платформам
                by_platform_result = await db.execute(
                    select(
                        Publication.platform,
                        func.sum(PublicationMetric.views).label("views"),
                        func.sum(PublicationMetric.likes).label("likes"),
                        func.count(Publication.id).label("posts"),
                        func.avg(PublicationMetric.er_percent).label("er"),
                    )
                    .join(PublicationMetric, PublicationMetric.publication_id == Publication.id)
                    .where(
                        and_(
                            Publication.project_id == project.id,
                            func.date(Publication.published_at).between(start, end),
                        )
                    )
                    .group_by(Publication.platform)
                )

                metrics_data = {
                    "period": period_type,
                    "start": str(start),
                    "end": str(end),
                    "views": int(row.views or 0),
                    "likes": int(row.likes or 0),
                    "comments": int(row.comments or 0),
                    "shares": int(row.shares or 0),
                    "saves": int(row.saves or 0),
                    "reach": int(row.reach or 0),
                    "avg_er": float(row.avg_er or 0),
                    "publications_count": int(row.publications_count or 0),
                    "by_platform": [
                        {
                            "platform": r.platform,
                            "views": int(r.views or 0),
                            "likes": int(r.likes or 0),
                            "posts": r.posts,
                            "er": float(r.er or 0),
                        }
                        for r in by_platform_result
                    ],
                }

                # KPI-аналитик пишет глубокий анализ
                analyst = get_agent(AgentType.KPI_ANALYST, project.id, project.name, LLMProvider.DEEPSEEK)
                analysis = await analyst.analyze_period(metrics_data, period_type)

                # Сохраняем отчёт
                report = AnalyticsReport(
                    project_id=project.id,
                    period_type=period_type,
                    period_start=start,
                    period_end=end,
                    report_data=metrics_data,
                    suggestions=analysis.get("suggestions", []),
                    status="pending_approval",
                )
                db.add(report)
                await db.flush()

                # Создаём approval
                approval = Approval(
                    project_id=project.id,
                    approval_type="report",
                    entity_id=report.id,
                    entity_type="analytics_report",
                    title=f"Отчёт за {_period_label(period_type)}: {start} — {end}",
                    message=analysis.get("summary", "Аналитик подготовил отчёт с рекомендациями."),
                    data={
                        "report_data": metrics_data,
                        "analysis": analysis,
                    },
                    status="pending",
                )
                db.add(approval)
                await db.commit()

                await notify_approval_needed(
                    entity_type=f"Отчёт ({_period_label(period_type)})",
                    entity_title=f"{start} — {end}",
                    entity_id=report.id,
                    project_name=project.name,
                )
                log.info("Periodic report created", project=project.name, period=period_type)

            except Exception as e:
                log.error("Periodic report failed", project=project.id, period=period_type, error=str(e))


def _period_label(period_type: str) -> str:
    return {
        "biweekly": "полмесяца",
        "monthly": "месяц",
        "quarterly": "квартал",
        "yearly": "год",
    }.get(period_type, period_type)
