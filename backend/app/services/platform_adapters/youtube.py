"""
YouTube Data API v3 адаптер.
"""
import aiofiles
import httpx
import structlog
from pathlib import Path
from app.core.database import ContentItem

log = structlog.get_logger()


class YouTubeAdapter:
    """YouTube Data API v3 — загрузка видео через resumable upload."""

    def __init__(self, credentials: dict):
        self.client_id     = credentials.get("client_id", "")
        self.client_secret = credentials.get("client_secret", "")
        self.refresh_token = credentials.get("refresh_token", "")
        self._access_token: str | None = None

    async def _get_access_token(self) -> str:
        if self._access_token:
            return self._access_token
        async with httpx.AsyncClient() as client:
            resp = await client.post("https://oauth2.googleapis.com/token", json={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
                "grant_type": "refresh_token",
            })
            data = resp.json()
        self._access_token = data["access_token"]
        return self._access_token

    async def publish(self, content: ContentItem) -> tuple[str, str]:
        """Загрузить видео на YouTube."""
        if not content.media_local_paths:
            raise ValueError("YouTube requires video file")

        token = await self._get_access_token()
        p = Path(content.media_local_paths[0])

        # Метаданные видео
        body = {
            "snippet": {
                "title": (content.title or "Без названия")[:100],
                "description": content.body_text or "",
                "tags": content.metadata.get("tags", []) if content.metadata else [],
                "categoryId": "22",  # People & Blogs
            },
            "status": {"privacyStatus": "public"},
        }

        async with httpx.AsyncClient(timeout=600) as client:
            # Инициируем загрузку
            init_resp = await client.post(
                "https://www.googleapis.com/upload/youtube/v3/videos",
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "X-Upload-Content-Type": "video/*",
                },
                json=body,
            )
            upload_url = init_resp.headers.get("Location")
            if not upload_url:
                raise RuntimeError("Failed to get YouTube upload URL")

            # Загружаем файл
            async with aiofiles.open(p, "rb") as f:
                video_data = await f.read()

            upload_resp = await client.put(
                upload_url,
                headers={"Content-Type": "video/*"},
                content=video_data,
            )
            result = upload_resp.json()

        video_id = result.get("id", "")
        return video_id, f"https://youtu.be/{video_id}"

    async def get_metrics(self, video_id: str) -> dict:
        token = await self._get_access_token()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "statistics", "id": video_id},
                headers={"Authorization": f"Bearer {token}"},
            )
            data = resp.json()

        items = data.get("items", [])
        if not items:
            return {}
        stats = items[0].get("statistics", {})
        return {
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
        }


class RuTubeAdapter:
    """RuTube API адаптер."""

    def __init__(self, credentials: dict):
        self.access_token = credentials.get("access_token", "")

    async def publish(self, content: ContentItem) -> tuple[str, str]:
        if not content.media_local_paths:
            raise ValueError("RuTube requires video file")

        p = Path(content.media_local_paths[0])
        async with aiofiles.open(p, "rb") as f:
            video_data = await f.read()

        async with httpx.AsyncClient(timeout=600) as client:
            resp = await client.post(
                "https://rutube.ru/api/video/",
                headers={"Authorization": f"Token {self.access_token}"},
                data={
                    "title": (content.title or "Без названия")[:200],
                    "description": content.body_text or "",
                    "is_hidden": False,
                },
                files={"video": (p.name, video_data, "video/mp4")},
            )
            data = resp.json()

        video_id = data.get("id", "")
        return str(video_id), f"https://rutube.ru/video/{video_id}/"


class InstagramAdapter:
    """Meta Graph API адаптер для Instagram."""

    GRAPH = "https://graph.instagram.com/v19.0"

    def __init__(self, credentials: dict):
        self.access_token = credentials.get("access_token", "")
        self.account_id   = credentials.get("account_id", "")

    async def _api_get(self, path: str, params: dict = None) -> dict:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.GRAPH}{path}",
                params={"access_token": self.access_token, **(params or {})},
            )
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"Instagram API: {data['error']['message']}")
        return data

    async def _api_post(self, path: str, data: dict) -> dict:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self.GRAPH}{path}",
                params={"access_token": self.access_token},
                json=data,
            )
        result = resp.json()
        if "error" in result:
            raise RuntimeError(f"Instagram API: {result['error']['message']}")
        return result

    async def publish(self, content: ContentItem) -> tuple[str, str]:
        """Опубликовать через двухшаговый процесс: создать контейнер → опубликовать."""
        media_url = content.media_urls[0] if content.media_urls else None
        caption = content.body_text or ""

        if not media_url:
            raise ValueError("Instagram requires public media URL (upload to CDN first)")

        # Шаг 1: создаём контейнер
        is_video = content.content_type in ("video", "reel", "short")
        container_data: dict = {
            "caption": caption[:2200],
        }

        if is_video:
            container_data["media_type"] = "REELS" if content.content_type == "reel" else "VIDEO"
            container_data["video_url"] = media_url
        else:
            container_data["image_url"] = media_url

        container = await self._api_post(f"/{self.account_id}/media", container_data)
        creation_id = container["id"]

        # Шаг 2: ждём обработки
        import asyncio
        for _ in range(30):
            await asyncio.sleep(10)
            status = await self._api_get(f"/{creation_id}", {"fields": "status_code"})
            if status.get("status_code") == "FINISHED":
                break

        # Шаг 3: публикуем
        result = await self._api_post(f"/{self.account_id}/media_publish", {"creation_id": creation_id})
        media_id = result["id"]
        return media_id, f"https://www.instagram.com/p/{media_id}/"


class DzenAdapter:
    """Яндекс.Дзен адаптер — публикация статей."""

    def __init__(self, credentials: dict):
        self.channel_id  = credentials.get("channel_id", "")
        self.oauth_token = credentials.get("oauth_token", "")

    async def publish(self, content: ContentItem) -> tuple[str, str]:
        """Опубликовать статью на Дзен."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://dzen.ru/api/v3/publisher/article",
                headers={
                    "Authorization": f"OAuth {self.oauth_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "channel_id": self.channel_id,
                    "title": content.title or "Без названия",
                    "content": content.body_text or "",
                    "status": "published",
                },
            )
            data = resp.json()

        article_id = data.get("id", "")
        return str(article_id), data.get("url")
