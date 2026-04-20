"""
VK Notifier — отправка уведомлений владельцу через VK API.
Использует токен группы, пишет личным сообщением на VK ID владельца.
Не публикует в группе, не пишет другим пользователям.
"""
import asyncio
import structlog
import httpx
from enum import Enum
from app.core.config import settings

log = structlog.get_logger()

VK_API_URL = "https://api.vk.com/method"
VK_API_VERSION = "5.199"


class NotifyLevel(str, Enum):
    INFO = "ℹ️"
    SUCCESS = "✅"
    WARNING = "⚠️"
    ERROR = "❌"
    APPROVAL = "🔔"  # требует твоего утверждения


async def send_vk_notify(
    text: str,
    level: NotifyLevel = NotifyLevel.INFO,
    project_name: str | None = None,
) -> bool:
    """
    Отправить личное сообщение владельцу от лица группы.

    Args:
        text: Текст уведомления
        level: Уровень (иконка)
        project_name: Название проекта (добавляется в заголовок)
    """
    if not settings.VK_NOTIFY_GROUP_TOKEN or not settings.VK_OWNER_USER_ID:
        log.warning("VK notify not configured, skipping")
        return False

    header = f"{level.value}"
    if project_name:
        header += f" [{project_name}]"

    full_message = f"{header}\n\n{text}"

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{VK_API_URL}/messages.send",
                data={
                    "user_id": settings.VK_OWNER_USER_ID,
                    "message": full_message,
                    "random_id": int(asyncio.get_event_loop().time() * 1000),
                    "access_token": settings.VK_NOTIFY_GROUP_TOKEN,
                    "v": VK_API_VERSION,
                },
            )
            data = resp.json()

            if "error" in data:
                log.error("VK notify failed", error=data["error"])
                return False

            log.debug("VK notify sent", message_id=data.get("response"))
            return True

    except Exception as e:
        log.error("VK notify exception", error=str(e))
        return False


async def notify_approval_needed(
    entity_type: str,
    entity_title: str,
    entity_id: int,
    project_name: str,
) -> None:
    """Уведомить что нужно утверждение."""
    text = (
        f"Требует твоего утверждения:\n"
        f"Тип: {entity_type}\n"
        f"Название: {entity_title}\n\n"
        f"Открой дашборд → Утверждения → #{entity_id}"
    )
    await send_vk_notify(text, NotifyLevel.APPROVAL, project_name)


async def notify_published(
    platform: str,
    content_title: str,
    project_name: str,
) -> None:
    """Уведомить об успешной публикации."""
    text = f"Опубликовано на {platform}:\n«{content_title}»"
    await send_vk_notify(text, NotifyLevel.SUCCESS, project_name)


async def notify_error(
    message: str,
    project_name: str | None = None,
) -> None:
    """Уведомить об ошибке."""
    await send_vk_notify(message, NotifyLevel.ERROR, project_name)


async def notify_agent_needs_you(
    agent_name: str,
    situation: str,
    project_name: str,
) -> None:
    """Агент вызывает владельца (не может решить сам)."""
    text = (
        f"Агент «{agent_name}» просит помощи:\n\n"
        f"{situation}\n\n"
        f"Открой дашборд → Агенты → {agent_name}"
    )
    await send_vk_notify(text, NotifyLevel.WARNING, project_name)


async def validate_vk_config() -> dict:
    """Проверить работоспособность VK-уведомлений (вызывается из UI при настройке)."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{VK_API_URL}/groups.getById",
                params={
                    "access_token": settings.VK_NOTIFY_GROUP_TOKEN,
                    "v": VK_API_VERSION,
                },
            )
            data = resp.json()

        if "error" in data:
            return {"ok": False, "error": data["error"]["error_msg"]}

        group = data["response"]["groups"][0]
        return {
            "ok": True,
            "group_name": group["name"],
            "group_id": group["id"],
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}
