"""
Dispatcher — маршрутизирует вызовы к нужному адаптеру платформы.
Добавляй новые платформы сюда.
"""
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import ContentItem
from app.core.security import decrypt_credentials
import json

log = structlog.get_logger()


async def _get_credentials(platform: str, project_id: int, db: AsyncSession) -> dict:
    """Получить расшифрованные credentials для платформы."""
    from app.core.database import ProjectPlatform
    from sqlalchemy import select, and_

    result = await db.execute(
        select(ProjectPlatform).where(
            and_(
                ProjectPlatform.project_id == project_id,
                ProjectPlatform.platform == platform,
                ProjectPlatform.is_enabled == True,
            )
        )
    )
    platform_cfg = result.scalar_one_or_none()
    if not platform_cfg or not platform_cfg.credentials_encrypted:
        raise ValueError(f"No credentials for platform {platform} in project {project_id}")

    return json.loads(decrypt_credentials(platform_cfg.credentials_encrypted))


async def publish_to_platform(
    platform: str,
    content: ContentItem,
    project_id: int,
    db: AsyncSession,
) -> tuple[str, str | None]:
    """
    Опубликовать контент на платформу.
    Возвращает (post_id, post_url).
    """
    creds = await _get_credentials(platform, project_id, db)

    if platform == "vk":
        from app.services.platform_adapters.vk import VKAdapter
        adapter = VKAdapter(creds)
        return await adapter.publish(content)

    elif platform == "telegram":
        from app.services.platform_adapters.telegram import TelegramAdapter
        adapter = TelegramAdapter(creds)
        return await adapter.publish(content)

    elif platform == "youtube":
        from app.services.platform_adapters.youtube import YouTubeAdapter
        adapter = YouTubeAdapter(creds)
        return await adapter.publish(content)

    elif platform == "rutube":
        from app.services.platform_adapters.rutube import RuTubeAdapter
        adapter = RuTubeAdapter(creds)
        return await adapter.publish(content)

    elif platform == "instagram":
        from app.services.platform_adapters.instagram import InstagramAdapter
        adapter = InstagramAdapter(creds)
        return await adapter.publish(content)

    elif platform == "dzen":
        from app.services.platform_adapters.dzen import DzenAdapter
        adapter = DzenAdapter(creds)
        return await adapter.publish(content)

    else:
        raise ValueError(f"Unknown platform: {platform}")


async def get_post_metrics(
    platform: str, post_id: str, project_id: int, db: AsyncSession,
) -> dict | None:
    """Получить метрики конкретного поста."""
    try:
        creds = await _get_credentials(platform, project_id, db)

        if platform == "vk":
            from app.services.platform_adapters.vk import VKAdapter
            return await VKAdapter(creds).get_metrics(post_id)
        elif platform == "telegram":
            # Telegram не даёт метрики через Bot API — возвращаем None
            return None
        elif platform == "youtube":
            from app.services.platform_adapters.youtube import YouTubeAdapter
            return await YouTubeAdapter(creds).get_metrics(post_id)
        # Остальные — заглушки пока не реализованы
        return None
    except Exception as e:
        log.warning("get_post_metrics failed", platform=platform, post_id=post_id, error=str(e))
        return None


async def get_new_comments(
    platform: str, project_id: int, db: AsyncSession,
) -> list[dict]:
    """Получить новые комментарии с платформы."""
    try:
        creds = await _get_credentials(platform, project_id, db)

        if platform == "vk":
            from app.services.platform_adapters.vk import VKAdapter
            return await VKAdapter(creds).get_new_comments()
        elif platform == "telegram":
            from app.services.platform_adapters.telegram import TelegramAdapter
            return await TelegramAdapter(creds).get_new_comments()
        return []
    except Exception as e:
        log.warning("get_new_comments failed", platform=platform, error=str(e))
        return []


async def post_comment_reply(
    platform: str, comment_id: str, reply_text: str, project_id: int, db: AsyncSession,
) -> bool:
    """Ответить на комментарий."""
    try:
        creds = await _get_credentials(platform, project_id, db)

        if platform == "vk":
            from app.services.platform_adapters.vk import VKAdapter
            await VKAdapter(creds).reply_comment(comment_id, reply_text)
            return True
        elif platform == "telegram":
            from app.services.platform_adapters.telegram import TelegramAdapter
            await TelegramAdapter(creds).reply_comment(comment_id, reply_text)
            return True
        return False
    except Exception as e:
        log.error("reply failed", platform=platform, error=str(e))
        return False
