"""analytics.py"""
from fastapi import APIRouter, Depends
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import date, timedelta

from app.core.database import get_db, Publication, PublicationMetric, ContentItem, AnalyticsReport
from app.core.security import get_current_user

router = APIRouter()


@router.get("/{project_id}/dashboard")
async def dashboard(project_id: int, days: int = 30, db=Depends(get_db), _=Depends(get_current_user)):
    """Сводная аналитика за N дней."""
    since = date.today() - timedelta(days=days)

    # Агрегированные метрики
    result = await db.execute(
        select(
            func.sum(PublicationMetric.views).label("total_views"),
            func.sum(PublicationMetric.likes).label("total_likes"),
            func.sum(PublicationMetric.comments).label("total_comments"),
            func.sum(PublicationMetric.shares).label("total_shares"),
            func.sum(PublicationMetric.reach).label("total_reach"),
            func.avg(PublicationMetric.er_percent).label("avg_er"),
        )
        .join(Publication, PublicationMetric.publication_id == Publication.id)
        .where(
            Publication.project_id == project_id,
            Publication.published_at >= since,
        )
    )
    totals = result.one()

    # По платформам
    by_platform = await db.execute(
        select(
            Publication.platform,
            func.sum(PublicationMetric.views).label("views"),
            func.sum(PublicationMetric.likes).label("likes"),
            func.count(Publication.id).label("posts"),
            func.avg(PublicationMetric.er_percent).label("er"),
        )
        .join(PublicationMetric, PublicationMetric.publication_id == Publication.id)
        .where(Publication.project_id == project_id, Publication.published_at >= since)
        .group_by(Publication.platform)
    )

    # По дням (для графика)
    daily = await db.execute(
        select(
            func.date(Publication.published_at).label("day"),
            func.sum(PublicationMetric.views).label("views"),
            func.sum(PublicationMetric.likes).label("likes"),
        )
        .join(PublicationMetric, PublicationMetric.publication_id == Publication.id)
        .where(Publication.project_id == project_id, Publication.published_at >= since)
        .group_by(func.date(Publication.published_at))
        .order_by(func.date(Publication.published_at))
    )

    # Топ-5 публикаций
    top = await db.execute(
        select(Publication, PublicationMetric)
        .join(PublicationMetric, PublicationMetric.publication_id == Publication.id)
        .where(Publication.project_id == project_id, Publication.published_at >= since)
        .order_by(PublicationMetric.views.desc())
        .limit(5)
    )

    return {
        "period_days": days,
        "totals": {
            "views": int(totals.total_views or 0),
            "likes": int(totals.total_likes or 0),
            "comments": int(totals.total_comments or 0),
            "shares": int(totals.total_shares or 0),
            "reach": int(totals.total_reach or 0),
            "avg_er": round(float(totals.avg_er or 0), 2),
        },
        "by_platform": [
            {"platform": r.platform, "views": int(r.views or 0), "likes": int(r.likes or 0),
             "posts": r.posts, "er": round(float(r.er or 0), 2)}
            for r in by_platform
        ],
        "daily": [
            {"day": str(r.day), "views": int(r.views or 0), "likes": int(r.likes or 0)}
            for r in daily
        ],
    }


@router.get("/{project_id}/reports")
async def list_reports(project_id: int, db=Depends(get_db), _=Depends(get_current_user)):
    result = await db.execute(
        select(AnalyticsReport).where(AnalyticsReport.project_id == project_id)
        .order_by(AnalyticsReport.created_at.desc()).limit(20)
    )
    return [
        {"id": r.id, "period_type": r.period_type, "period_start": str(r.period_start),
         "period_end": str(r.period_end), "status": r.status,
         "created_at": r.created_at.isoformat()}
        for r in result.scalars().all()
    ]
