"""
Sora Redis Queue — персистентная очередь задач генерации.
При перезапуске контейнера незавершённые задачи восстанавливаются из Redis.
"""
import json
import asyncio
import structlog
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional
import redis.asyncio as aioredis

from app.core.config import settings

log = structlog.get_logger()

QUEUE_KEY     = "sora:queue"       # список задач в очереди
ACTIVE_KEY    = "sora:active"      # задачи в процессе генерации
RESULT_KEY    = "sora:result:{id}" # результат задачи
TASK_TTL      = 60 * 60 * 24      # 24 часа


class SoraJobStatus(str, Enum):
    QUEUED     = "queued"
    GENERATING = "generating"
    DONE       = "done"
    FAILED     = "failed"


@dataclass
class SoraJob:
    job_id: str
    project_id: int
    content_item_id: int
    prompt: str
    gen_type: str           # "video" | "image"
    aspect_ratio: str       # "9:16" | "16:9" | "1:1"
    duration_seconds: int   # только для видео
    status: str = SoraJobStatus.QUEUED
    result_path: Optional[str] = None
    error: Optional[str] = None

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, data: str) -> "SoraJob":
        return cls(**json.loads(data))


class SoraRedisQueue:
    """Персистентная очередь задач Sora через Redis."""

    def __init__(self):
        self._redis: Optional[aioredis.Redis] = None

    async def connect(self):
        self._redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    async def disconnect(self):
        if self._redis:
            await self._redis.close()

    async def enqueue(self, job: SoraJob) -> None:
        """Добавить задачу в очередь."""
        await self._redis.rpush(QUEUE_KEY, job.to_json())
        log.info("Sora job enqueued", job_id=job.job_id, type=job.gen_type)

    async def dequeue(self, timeout: int = 30) -> Optional[SoraJob]:
        """Взять задачу из очереди (блокирующий pop)."""
        result = await self._redis.blpop(QUEUE_KEY, timeout=timeout)
        if result:
            _, data = result
            job = SoraJob.from_json(data)
            # Помечаем как активную
            await self._redis.hset(ACTIVE_KEY, job.job_id, job.to_json())
            return job
        return None

    async def mark_generating(self, job: SoraJob) -> None:
        job.status = SoraJobStatus.GENERATING
        await self._redis.hset(ACTIVE_KEY, job.job_id, job.to_json())

    async def mark_done(self, job: SoraJob, result_path: str) -> None:
        job.status = SoraJobStatus.DONE
        job.result_path = result_path
        await self._redis.hdel(ACTIVE_KEY, job.job_id)
        await self._redis.setex(
            RESULT_KEY.format(id=job.job_id),
            TASK_TTL,
            job.to_json(),
        )
        log.info("Sora job done", job_id=job.job_id, path=result_path)

    async def mark_failed(self, job: SoraJob, error: str) -> None:
        job.status = SoraJobStatus.FAILED
        job.error = error
        await self._redis.hdel(ACTIVE_KEY, job.job_id)
        await self._redis.setex(
            RESULT_KEY.format(id=job.job_id),
            TASK_TTL,
            job.to_json(),
        )
        log.error("Sora job failed", job_id=job.job_id, error=error)

    async def get_result(self, job_id: str) -> Optional[SoraJob]:
        data = await self._redis.get(RESULT_KEY.format(id=job_id))
        if data:
            return SoraJob.from_json(data)
        # Может быть активной
        data = await self._redis.hget(ACTIVE_KEY, job_id)
        if data:
            return SoraJob.from_json(data)
        return None

    async def active_video_count(self) -> int:
        """Сколько видео-генераций сейчас активно."""
        active = await self._redis.hgetall(ACTIVE_KEY)
        return sum(
            1 for v in active.values()
            if json.loads(v).get("gen_type") == "video"
               and json.loads(v).get("status") == SoraJobStatus.GENERATING
        )

    async def queue_length(self) -> int:
        return await self._redis.llen(QUEUE_KEY)

    async def restore_interrupted(self) -> list[SoraJob]:
        """
        При старте воркера — восстановить задачи которые были в процессе (упал контейнер).
        Они зависли в ACTIVE_KEY — возвращаем их в очередь.
        """
        active = await self._redis.hgetall(ACTIVE_KEY)
        restored = []
        for job_id, data in active.items():
            job = SoraJob.from_json(data)
            job.status = SoraJobStatus.QUEUED
            await self._redis.hdel(ACTIVE_KEY, job_id)
            await self._redis.lpush(QUEUE_KEY, job.to_json())  # в начало очереди
            restored.append(job)
            log.info("Sora job restored from crash", job_id=job_id)
        return restored


# Глобальный экземпляр
sora_queue = SoraRedisQueue()
