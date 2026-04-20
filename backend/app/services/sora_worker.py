"""
Sora Worker — автоматизация Sora через Playwright.
Знает интерфейс Sora: где промпт, где очередь, где скачать.
Соблюдает лимит Business: макс 2 одновременные генерации видео.
"""
import asyncio
import json
import re
import structlog
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from playwright.async_api import async_playwright, Page, Browser

from app.core.config import settings

log = structlog.get_logger()

SORA_URL = "https://sora.com"
MEDIA_DIR = Path("/app/media/sora")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)


class GenerationType(str, Enum):
    VIDEO = "video"
    IMAGE = "image"


class GenerationStatus(str, Enum):
    QUEUED = "queued"          # в нашей внутренней очереди
    SUBMITTED = "submitted"    # отправлено в Sora
    GENERATING = "generating"  # Sora генерирует
    READY = "ready"            # готово, можно скачать
    DOWNLOADED = "downloaded"  # скачано
    FAILED = "failed"


@dataclass
class SoraTask:
    task_id: str
    prompt: str
    gen_type: GenerationType
    aspect_ratio: str = "16:9"    # 16:9 / 9:16 / 1:1
    duration: int = 5             # секунды, для видео
    quality: str = "high"
    sora_job_id: str | None = None
    status: GenerationStatus = GenerationStatus.QUEUED
    result_path: str | None = None


class SoraWorker:
    """
    Управляет браузером с Sora.
    - Авторизуется (один раз, хранит сессию)
    - Принимает задачи из внутренней очереди
    - Соблюдает лимит concurrent генераций
    - Скачивает результаты
    """

    def __init__(self):
        self.max_concurrent = settings.SORA_MAX_CONCURRENT
        self._active_video_jobs: set[str] = set()  # sora_job_id активных видео
        self._queue: asyncio.Queue[SoraTask] = asyncio.Queue()
        self._browser: Browser | None = None
        self._page: Page | None = None
        self._logged_in = False
        self._lock = asyncio.Lock()

    async def start(self):
        """Запустить воркер (долгоживущий процесс)."""
        async with async_playwright() as pw:
            self._browser = await pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox"],
            )
            context = await self._browser.new_context(
                viewport={"width": 1280, "height": 900},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            )
            self._page = await context.new_page()

            await self._login()
            log.info("Sora worker started, logged in")

            # Запускаем параллельно: обработчик очереди + монитор статусов
            await asyncio.gather(
                self._process_queue(),
                self._monitor_active_jobs(),
            )

    async def _login(self):
        """Войти в Sora через ChatGPT аккаунт."""
        await self._page.goto(f"{SORA_URL}", wait_until="networkidle")

        # Проверяем — может уже залогинены (кэш сессии)
        if await self._page.locator("[data-testid='prompt-input']").count() > 0:
            self._logged_in = True
            log.info("Sora: already logged in (session cache)")
            return

        # Кликаем Log in
        await self._page.get_by_role("button", name="Log in").click()
        await self._page.wait_for_url("**/auth/**", timeout=10_000)

        # Вводим email
        await self._page.get_by_label("Email").fill(settings.SORA_EMAIL)
        await self._page.get_by_role("button", name="Continue").click()
        await self._page.wait_for_timeout(1000)

        # Вводим пароль
        await self._page.get_by_label("Password").fill(settings.SORA_PASSWORD)
        await self._page.get_by_role("button", name="Continue").click()

        # Ждём редиректа обратно на Sora
        await self._page.wait_for_url(f"{SORA_URL}/**", timeout=30_000)
        await self._page.wait_for_selector("[data-testid='prompt-input']", timeout=15_000)

        self._logged_in = True
        log.info("Sora: login successful")

    async def add_task(self, task: SoraTask):
        """Добавить задачу в очередь."""
        await self._queue.put(task)
        log.info("Sora task queued", task_id=task.task_id, type=task.gen_type)

    async def _can_start_video(self) -> bool:
        """Можем ли запустить ещё одну генерацию видео?"""
        return len(self._active_video_jobs) < self.max_concurrent

    async def _process_queue(self):
        """Основной цикл обработки очереди."""
        while True:
            task = await self._queue.get()

            # Для видео — ждём свободного слота
            if task.gen_type == GenerationType.VIDEO:
                while not await self._can_start_video():
                    log.debug("Sora: all video slots busy, waiting", active=len(self._active_video_jobs))
                    await asyncio.sleep(10)

            try:
                await self._submit_task(task)
            except Exception as e:
                log.error("Sora submit failed", task_id=task.task_id, error=str(e))
                task.status = GenerationStatus.FAILED

            self._queue.task_done()

    async def _submit_task(self, task: SoraTask):
        """Отправить задачу в Sora."""
        async with self._lock:
            page = self._page

            # Переходим на главную
            await page.goto(SORA_URL, wait_until="networkidle")
            await page.wait_for_timeout(2000)

            # --- Выбираем тип контента ---
            if task.gen_type == GenerationType.VIDEO:
                # Нажимаем на таб "Video" если есть
                video_tab = page.get_by_role("tab", name="Video")
                if await video_tab.count() > 0:
                    await video_tab.click()
                    await page.wait_for_timeout(500)
            elif task.gen_type == GenerationType.IMAGE:
                image_tab = page.get_by_role("tab", name="Image")
                if await image_tab.count() > 0:
                    await image_tab.click()
                    await page.wait_for_timeout(500)

            # --- Настраиваем параметры ---
            # Aspect ratio
            ratio_btn = page.get_by_label("Aspect ratio")
            if await ratio_btn.count() > 0:
                await ratio_btn.click()
                await page.get_by_text(task.aspect_ratio).click()
                await page.wait_for_timeout(300)

            # Длительность видео
            if task.gen_type == GenerationType.VIDEO:
                duration_btn = page.get_by_label("Duration")
                if await duration_btn.count() > 0:
                    await duration_btn.click()
                    await page.get_by_text(f"{task.duration}s").click()
                    await page.wait_for_timeout(300)

            # --- Вводим промпт ---
            prompt_input = page.locator("[data-testid='prompt-input']")
            await prompt_input.click()
            await prompt_input.fill(task.prompt)
            await page.wait_for_timeout(500)

            # --- Отправляем ---
            submit_btn = page.get_by_role("button", name="Generate")
            if await submit_btn.count() == 0:
                submit_btn = page.locator("[data-testid='generate-button']")
            await submit_btn.click()

            task.status = GenerationStatus.SUBMITTED
            log.info("Sora task submitted", task_id=task.task_id, prompt=task.prompt[:50])

            # Запоминаем как активное видео
            if task.gen_type == GenerationType.VIDEO:
                self._active_video_jobs.add(task.task_id)

            # Ищем job_id в URL или DOM
            await page.wait_for_timeout(3000)
            current_url = page.url
            job_match = re.search(r'/jobs/([a-zA-Z0-9_-]+)', current_url)
            if job_match:
                task.sora_job_id = job_match.group(1)
                log.info("Sora job ID found", job_id=task.sora_job_id)

            task.status = GenerationStatus.GENERATING

    async def _monitor_active_jobs(self):
        """Периодически проверяет статус активных генераций."""
        while True:
            await asyncio.sleep(15)

            if not self._active_video_jobs:
                continue

            try:
                await self._check_completed_jobs()
            except Exception as e:
                log.error("Sora monitor error", error=str(e))

    async def _check_completed_jobs(self):
        """Проверить страницу 'My creations' на предмет готовых работ."""
        page = self._page

        # Переходим на страницу своих работ
        await page.goto(f"{SORA_URL}/library", wait_until="networkidle")
        await page.wait_for_timeout(2000)

        # Ищем завершённые видео (не имеют индикатора загрузки)
        completed = await page.locator("[data-status='completed'], [data-generation-status='completed']").all()

        for item in completed:
            try:
                job_id = await item.get_attribute("data-job-id")
                if job_id and job_id in self._active_video_jobs:
                    # Скачиваем
                    download_path = await self._download_generation(item, job_id)
                    if download_path:
                        self._active_video_jobs.discard(job_id)
                        log.info("Sora: video downloaded", job_id=job_id, path=download_path)
                        # TODO: уведомить backend о готовности (через Redis)
            except Exception as e:
                log.warning("Sora item check failed", error=str(e))

    async def _download_generation(self, item, job_id: str) -> str | None:
        """Скачать готовую генерацию."""
        page = self._page

        # Наводим мышь — появляется кнопка скачивания
        await item.hover()
        await page.wait_for_timeout(500)

        download_btn = item.get_by_role("button", name="Download")
        if await download_btn.count() == 0:
            download_btn = item.locator("[aria-label='Download']")

        if await download_btn.count() == 0:
            log.warning("Sora: download button not found", job_id=job_id)
            return None

        # Инициируем скачивание
        async with page.expect_download(timeout=120_000) as dl:
            await download_btn.click()

        download = await dl.value
        save_path = MEDIA_DIR / f"{job_id}_{download.suggested_filename}"
        await download.save_as(str(save_path))

        return str(save_path)


# --- Глобальный экземпляр ---
sora_worker = SoraWorker()


if __name__ == "__main__":
    # Запускается как отдельный контейнер (playwright service в docker-compose)
    asyncio.run(sora_worker.start())
