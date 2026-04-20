"""
VK API адаптер — публикация постов, видео, каруселей. Сбор метрик. Ответы на комментарии.
"""
import time
import aiofiles
import httpx
import structlog
from pathlib import Path
from app.core.database import ContentItem

log = structlog.get_logger()
VK_API = "https://api.vk.com/method"
V = "5.199"


class VKAdapter:
    def __init__(self, credentials: dict):
        self.group_token = credentials.get("group_token", "")
        self.user_token  = credentials.get("user_token", "")
        # Группа VK: нужно знать её ID
        self._group_id: int | None = None

    async def _api(self, method: str, params: dict, use_user_token: bool = False) -> dict:
        token = self.user_token if use_user_token and self.user_token else self.group_token
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{VK_API}/{method}", data={**params, "access_token": token, "v": V})
            data = resp.json()
        if "error" in data:
            raise RuntimeError(f"VK API error {data['error']['error_code']}: {data['error']['error_msg']}")
        return data["response"]

    async def _get_group_id(self) -> int:
        if self._group_id:
            return self._group_id
        resp = await self._api("groups.getById", {})
        # Для group_token groups.getById возвращает группу токена
        groups = resp.get("groups", resp) if isinstance(resp, dict) else resp
        gid = groups[0]["id"] if isinstance(groups, list) else resp[0]["id"]
        self._group_id = gid
        return gid

    async def publish(self, content: ContentItem) -> tuple[str, str | None]:
        """Опубликовать контент в группу VK."""
        group_id = await self._get_group_id()

        if content.content_type in ("video",):
            return await self._publish_video(content, group_id)
        elif content.content_type == "carousel":
            return await self._publish_wall_with_photos(content, group_id)
        elif content.content_type == "story":
            return await self._publish_story(content, group_id)
        else:
            return await self._publish_wall(content, group_id)

    async def _publish_wall(self, content: ContentItem, group_id: int) -> tuple[str, str]:
        """Пост на стене группы."""
        params = {
            "owner_id": f"-{group_id}",
            "from_group": 1,
            "message": content.body_text or "",
        }

        # Загружаем фото если есть
        if content.media_local_paths:
            attachments = await self._upload_photos(content.media_local_paths, group_id)
            if attachments:
                params["attachments"] = ",".join(attachments)

        # Хэштеги из metadata
        hashtags = content.metadata.get("hashtags", []) if content.metadata else []
        if hashtags:
            params["message"] += "\n\n" + " ".join(f"#{tag}" for tag in hashtags)

        resp = await self._api("wall.post", params)
        post_id = resp["post_id"]
        return str(post_id), f"https://vk.com/wall-{group_id}_{post_id}"

    async def _upload_photos(self, paths: list[str], group_id: int) -> list[str]:
        """Загрузить фото и вернуть attachment-строки."""
        attachments = []

        # Получаем сервер загрузки
        server_resp = await self._api("photos.getWallUploadServer", {"group_id": group_id})
        upload_url = server_resp["upload_url"]

        for path_str in paths[:10]:  # VK лимит — 10 фото
            p = Path(path_str)
            if not p.exists():
                continue
            async with httpx.AsyncClient(timeout=60) as client:
                async with aiofiles.open(p, "rb") as f:
                    data = await f.read()
                resp = await client.post(upload_url, files={"photo": (p.name, data)})
                upload_data = resp.json()

            saved = await self._api("photos.saveWallPhoto", {
                "group_id": group_id,
                "photo": upload_data["photo"],
                "server": upload_data["server"],
                "hash": upload_data["hash"],
            })
            photo = saved[0]
            attachments.append(f"photo{photo['owner_id']}_{photo['id']}")

        return attachments

    async def _publish_video(self, content: ContentItem, group_id: int) -> tuple[str, str]:
        """Загрузить и опубликовать видео."""
        # Получаем сервер загрузки
        save_resp = await self._api("video.save", {
            "name": content.title or "Видео",
            "description": content.body_text or "",
            "group_id": group_id,
            "is_private": 0,
            "wallpost": 1,
        }, use_user_token=True)

        upload_url = save_resp["upload_url"]
        video_id = save_resp["video_id"]

        # Загружаем файл
        if content.media_local_paths:
            p = Path(content.media_local_paths[0])
            if p.exists():
                async with httpx.AsyncClient(timeout=300) as client:
                    async with aiofiles.open(p, "rb") as f:
                        data = await f.read()
                    await client.post(upload_url, files={"video_file": (p.name, data)})

        return str(video_id), f"https://vk.com/video-{group_id}_{video_id}"

    async def _publish_wall_with_photos(self, content: ContentItem, group_id: int) -> tuple[str, str]:
        """Карусель = пост с несколькими фото."""
        return await self._publish_wall(content, group_id)

    async def _publish_story(self, content: ContentItem, group_id: int) -> tuple[str, str]:
        """История ВКонтакте."""
        if not content.media_local_paths:
            raise ValueError("Story requires media file")

        p = Path(content.media_local_paths[0])
        is_video = p.suffix.lower() in (".mp4", ".mov", ".avi")

        if is_video:
            server_resp = await self._api("stories.getVideoUploadServer", {
                "add_to_news": 1, "group_id": group_id
            })
        else:
            server_resp = await self._api("stories.getPhotoUploadServer", {
                "add_to_news": 1, "group_id": group_id
            })

        upload_url = server_resp["upload_url"]
        async with httpx.AsyncClient(timeout=120) as client:
            async with aiofiles.open(p, "rb") as f:
                data = await f.read()
            key = "video_file" if is_video else "photo"
            resp = await client.post(upload_url, files={key: (p.name, data)})
            upload_resp = resp.json()

        saved = await self._api("stories.save", {"upload_results": upload_resp["upload_result"]})
        story = saved["items"][0]
        return str(story["id"]), None

    async def get_metrics(self, post_id: str) -> dict:
        """Получить статистику поста."""
        group_id = await self._get_group_id()
        try:
            resp = await self._api("stats.getPostReach", {
                "owner_id": f"-{group_id}",
                "post_id": post_id,
            })
            if isinstance(resp, list) and resp:
                r = resp[0]
                return {
                    "reach": r.get("reach", 0),
                    "views": r.get("reach_total", r.get("reach", 0)),
                    "likes": r.get("likes", 0),
                    "comments": r.get("comments", 0),
                    "shares": r.get("shares", 0),
                    "clicks": r.get("links", 0),
                }
        except Exception as e:
            log.warning("VK metrics failed", post_id=post_id, error=str(e))
        return {}

    async def get_new_comments(self, count: int = 100) -> list[dict]:
        """Получить новые комментарии со стены группы."""
        group_id = await self._get_group_id()
        try:
            resp = await self._api("wall.getComments", {
                "owner_id": f"-{group_id}",
                "count": count,
                "sort": "desc",
                "need_likes": 1,
            })
            comments = []
            for item in resp.get("items", []):
                if item.get("deleted"):
                    continue
                comments.append({
                    "id": f"{item.get('post_id', 0)}_{item['id']}",
                    "text": item.get("text", ""),
                    "author_id": str(item.get("from_id", "")),
                    "author_name": "",
                })
            return comments
        except Exception as e:
            log.warning("VK get_comments failed", error=str(e))
            return []

    async def reply_comment(self, comment_id: str, reply_text: str) -> None:
        """Ответить на комментарий."""
        group_id = await self._get_group_id()
        parts = comment_id.split("_")
        post_id, cid = parts[0], parts[1]
        await self._api("wall.addComment", {
            "owner_id": f"-{group_id}",
            "post_id": post_id,
            "reply_to_comment": cid,
            "message": reply_text,
            "from_group": group_id,
        })
