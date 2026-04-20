"""
Celery приложение — планировщик и исполнитель задач.
Главная задача: каждую минуту проверять очередь публикаций и публиковать в срок.
"""
from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

app = Celery(
    "promo_dept",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.tasks.publish", "app.tasks.analytics", "app.tasks.agents"],
)

app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Europe/Moscow",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,

    # RedBeat scheduler (надёжнее чем встроенный)
    redbeat_redis_url=settings.REDIS_URL,

    beat_schedule={
        # Проверка очереди публикаций — каждую минуту
        "check-publication-queue": {
            "task": "app.tasks.publish.check_and_publish",
            "schedule": 60.0,
        },
        # Сбор метрик — каждые 6 часов
        "collect-metrics": {
            "task": "app.tasks.analytics.collect_all_metrics",
            "schedule": crontab(minute=0, hour="*/6"),
        },
        # Ежедневный отчёт — в 09:00 по Москве
        "daily-report": {
            "task": "app.tasks.analytics.generate_daily_report",
            "schedule": crontab(hour=9, minute=0),
        },
        # Проверка буфера контента — каждые 4 часа
        "check-content-buffer": {
            "task": "app.tasks.agents.check_content_buffer",
            "schedule": crontab(minute=0, hour="*/4"),
        },
        # Мониторинг комментариев — каждые 30 минут
        "monitor-comments": {
            "task": "app.tasks.agents.monitor_community",
            "schedule": 1800.0,
        },
    },
)
