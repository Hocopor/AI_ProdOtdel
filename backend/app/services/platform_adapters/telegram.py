"""
Telegram Bot API адаптер — публикация постов, медиагрупп, видео в каналы и группы.
"""
import aiofiles
import httpx
import structlog
from pathlib import Path
from app.core.database import ContentItem

log = structlog.get_logger()
TG_API = "https://api.telegram.org/bot{token}"


class TelegramAdapter:
    def __init__(self, credentials: dict):
        self.bot_token = credentials.get("bot_token", "")
        self.channel_id = credentials.get("channel_id", "")
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"

    async def _post(self, method: str, data: dict = None, files=None) -> dict:
        async with httpx.AsyncClient(timeout=120) as client:
            if files:
                resp = await client.post(f"{self.base_url}/{method}", data=data or {}, files=files)
            else:
                resp = await client.post(f"{self.base_url}/{method}", json=data or {})
        result = resp.json()
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API error: {result.get('description', 'Unknown')}")
        return result["result"]

    async def publish(self, content: ContentItem) -> tuple[str, str | None]:
        """Опубликовать контент в Telegram канал."""
        if content.content_type in ("video", "short", "reel"):
            return await self._send_video(content)
        elif content.content_type == "carousel":
            return await self._send_media_group(content)
        else:
            return await self._send_message(content)

    async def _send_message(self, content: ContentItem) -> tuple[str, str]:
        """Текстовый пост или пост с одним фото."""
        text = content.body_text or ""

        # Хэштеги
        hashtags = content.metadata.get("hashtags", []) if content.metadata else []
        if hashtags:
            text += "\n\n" + " ".join(f"#{tag}" for tag in hashtags)

        if content.media_local_paths:
            # Пост с фото
            p = Path(content.media_local_paths[0])
            if p.exists():
                async with aiofiles.open(p, "rb") as f:
                    data = await f.read()
                result = await self._post(
                    "sendPhoto",
                    data={"chat_id": self.channel_id, "caption": text[:1024], "parse_mode": "HTML"},
                    files={"photo": (p.name, data)},
                )
                msg_id = result["message_id"]
                return str(msg_id), f"https://t.me/c/{self.channel_id}/{msg_id}"

        # Только текст
        result = await self._post("sendMessage", {
            "chat_id": self.channel_id,
            "text": text[:4096],
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        })
        msg_id = result["message_id"]
        return str(msg_id), f"https://t.me/c/{self.channel_id}/{msg_id}"

    async def _send_video(self, content: ContentItem) -> tuple[str, str]:
        """Видео в канал."""
        if not content.media_local_paths:
            raise ValueError("Video content requires media file")

        p = Path(content.media_local_paths[0])
        caption = (content.body_text or "")[:1024]

        async with aiofiles.open(p, "rb") as f:
            data = await f.read()

        result = await self._post(
            "sendVideo",
            data={
                "chat_id": self.channel_id,
                "caption": caption,
                "parse_mode": "HTML",
                "supports_streaming": "true",
            },
            files={"video": (p.name, data, "video/mp4")},
        )
        msg_id = result["message_id"]
        return str(msg_id), f"https://t.me/c/{self.channel_id}/{msg_id}"

    async def _send_media_group(self, content: ContentItem) -> tuple[str, str]:
        """Карусель — медиагруппа (до 10 элементов)."""
        if not content.media_local_paths:
            return await self._send_message(content)

        media = []
        files = {}
        caption_added = False

        for i, path_str in enumerate(content.media_local_paths[:10]):
            p = Path(path_str)
            if not p.exists():
                continue
            key = f"file{i}"
            async with aiofiles.open(p, "rb") as f:
                files[key] = (p.name, await f.read())

            item = {"type": "photo", "media": f"attach://{key}"}
            if not caption_added and content.body_text:
                item["caption"] = content.body_text[:1024]
                item["parse_mode"] = "HTML"
                caption_added = True
            media.append(item)

        if not media:
            return await self._send_message(content)

        import json
        result = await self._post(
            "sendMediaGroup",
            data={"chat_id": self.channel_id, "media": json.dumps(media)},
            files=files,
        )
        msg_id = result[0]["message_id"]
        return str(msg_id), f"https://t.me/c/{self.channel_id}/{msg_id}"

    async def get_new_comments(self) -> list[dict]:
        """
        Telegram Bot API не даёт доступ к комментариям канала напрямую.
        Можно мониторить через getUpdates если бот добавлен в группу-обсуждение.
        """
        try:
            updates = await self._post("getUpdates", {"limit": 100, "allowed_updates": ["message"]})
            comments = []
            for upd in (updates if isinstance(updates, list) else []):
                msg = upd.get("message", {})
                if msg.get("text"):
                    comments.append({
                        "id": str(msg["message_id"]),
                        "text": msg["text"],
                        "author_id": str(msg["from"]["id"]),
                        "author_name": msg["from"].get("first_name", ""),
                    })
            return comments
        except Exception as e:
            log.warning("TG get_comments failed", error=str(e))
            return []

    async def reply_comment(self, comment_id: str, reply_text: str) -> None:
        await self._post("sendMessage", {
            "chat_id": self.channel_id,
            "text": reply_text,
            "reply_to_message_id": int(comment_id),
        })
