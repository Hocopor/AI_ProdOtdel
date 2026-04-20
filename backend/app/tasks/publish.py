"""
Основная задача Celery: проверять очередь и публиковать когда пришло время.
Запускается каждую минуту через Celery Beat.
"""
import asyncio
import structlog
from datetime import datetime, timezone
from celery import shared_task
from sqlalchemy import select, update

log = structlog.get_logger()


@shared_task(name="app.tasks.publish.check_and_publish", bind=True, max_retries=3)
def check_and_publish(self):
    """Синхронная обёртка для запуска async логики в Celery."""
    asyncio.run(_check_and_publish_async())


async def _check_and_publish_async():
    from app.core.database import AsyncSessionLocal, Publication, ContentItem
    from app.services.platform_adapters.dispatcher import publish_to_platform
    from app.services.vk_notifier import notify_published, notify_error
    from sqlalchemy import and_

    now = datetime.now(timezone.utc)
    log.info("Checking publication queue", time=now.isoformat())

    async with AsyncSessionLocal() as db:
        # Берём все запланированные публикации, у которых время пришло
        result = await db.execute(
            select(Publication)
            .where(
                and_(
                    Publication.status == "scheduled",
                    Publication.scheduled_for <= now,
                )
            )
            .order_by(Publication.scheduled_for)
            .limit(10)  # батч по 10, чтобы не перегрузить
        )
        due = result.scalars().all()

        if not due:
            log.debug("No publications due")
            return

        log.info("Found publications to publish", count=len(due))

        for pub in due:
            # Помечаем как "в процессе" сразу — защита от двойной публикации
            pub.status = "publishing"
            await db.commit()

            try:
                # Загружаем контент
                content_result = await db.execute(
                    select(ContentItem).where(ContentItem.id == pub.content_id)
                )
                content = content_result.scalar_one_or_none()

                # Публикуем
                platform_post_id, platform_url = await publish_to_platform(
                    platform=pub.platform,
                    content=content,
                    project_id=pub.project_id,
                    db=db,
                )

                # Успех
                pub.status = "published"
                pub.published_at = datetime.now(timezone.utc)
                pub.platform_post_id = platform_post_id
                pub.platform_url = platform_url
                await db.commit()

                log.info("Published", platform=pub.platform, post_id=platform_post_id)

                # Уведомляем владельца
                await notify_published(
                    platform=pub.platform,
                    content_title=content.title or "Публикация",
                    project_name=f"проект #{pub.project_id}",
                )

                # Архивируем или удаляем медиа
                await _archive_or_delete_media(pub, content, db)

            except Exception as e:
                pub.retry_count = (pub.retry_count or 0) + 1
                log.error("Publication failed", platform=pub.platform, error=str(e), retry=pub.retry_count)

                if pub.retry_count >= 3:
                    pub.status = "failed"
                    pub.error_message = str(e)
                    await notify_error(
                        f"Не удалось опубликовать на {pub.platform} после 3 попыток: {str(e)[:200]}",
                        project_name=f"проект #{pub.project_id}",
                    )
                else:
                    pub.status = "scheduled"
                    # Следующая попытка через 15 минут
                    from datetime import timedelta
                    pub.scheduled_for = datetime.now(timezone.utc) + timedelta(minutes=15 * pub.retry_count)

                await db.commit()


async def _archive_or_delete_media(pub, content, db):
    """Архивировать медиа на облако после публикации, затем удалить с сервера."""
    import os
    from pathlib import Path

    if not content or not content.media_local_paths:
        return

    for local_path in content.media_local_paths:
        p = Path(local_path)
        if not p.exists():
            continue

        try:
            # Пытаемся загрузить на облако
            from app.services.cloud_storage import upload_file
            cloud_url = await upload_file(p)
            if cloud_url:
                pub.archived_url = cloud_url

            # Удаляем с сервера
            p.unlink()
            pub.media_deleted = True
            await db.commit()
            log.info("Media archived and deleted", path=str(p))

        except Exception as e:
            log.warning("Media cleanup failed", path=str(p), error=str(e))
