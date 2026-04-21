"""
Sora Redis listener — слушает pub/sub из sora_worker и рассылает события
через WebSocket во фронтенд (notifications.py broadcast).

Запускается как фоновая задача при старте FastAPI.
"""
import asyncio
import json
import structlog
from datetime import datetime, timezone

log = structlog.get_logger()


async def listen_sora_events():
    """Подписываемся на Redis pub/sub и проксируем события в WebSocket."""
    from app.core.config import settings
    import redis.asyncio as aioredis

    while True:
        try:
            r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
            pubsub = r.pubsub()
            await pubsub.subscribe("sora:done", "sora:failed")
            log.info("Sora Redis listener started")

            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = json.loads(message["data"])
                    channel = message["channel"]

                    if channel == "sora:done":
                        await _handle_done(data)
                    elif channel == "sora:failed":
                        await _handle_failed(data)
                except Exception as e:
                    log.warning("Sora event parse error", error=str(e))

        except asyncio.CancelledError:
            break
        except Exception as e:
            log.error("Sora listener error, reconnecting", error=str(e))
            await asyncio.sleep(5)


async def _handle_done(data: dict):
    """Генерация завершена — обновляем content_item, уведомляем владельца."""
    from app.core.database import AsyncSessionLocal, ContentItem
    from app.api.notifications import broadcast
    from sqlalchemy import select

    content_item_id = data.get("content_item_id")
    path = data.get("path")

    if content_item_id and content_item_id != 0:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(ContentItem).where(ContentItem.id == content_item_id)
            )
            item = result.scalar_one_or_none()
            if item:
                paths = list(item.media_local_paths or [])
                paths.append(path)
                item.media_local_paths = paths
                await db.commit()
                log.info("Content item updated with Sora result", item_id=content_item_id, path=path)

    # Рассылаем во фронтенд через WebSocket
    await broadcast("sora_done", {
        "job_id": data.get("job_id"),
        "content_item_id": content_item_id,
        "project_id": data.get("project_id"),
        "path": path,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


async def _handle_failed(data: dict):
    """Генерация упала — уведомляем владельца."""
    from app.api.notifications import broadcast
    from app.services.vk_notifier import notify_error

    await notify_error(
        f"Sora генерация упала:\n{data.get('error', 'Unknown error')[:200]}",
    )
    await broadcast("sora_failed", {
        "job_id": data.get("job_id"),
        "error": data.get("error"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
