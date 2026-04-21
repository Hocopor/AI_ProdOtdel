"""
Sora Worker — Playwright + Redis-персистентная очередь.
Знает весь интерфейс Sora: промпт, настройки, Library, скачивание.
Соблюдает Business-лимит: макс 2 одновременных видео.
"""
import asyncio
import re
import structlog
from pathlib import Path
from playwright.async_api import async_playwright, Page, Browser, BrowserContext

from app.core.config import settings
from app.services.sora_queue import sora_queue, SoraJob, SoraJobStatus

log = structlog.get_logger()

SORA_URL  = "https://sora.com"
MEDIA_DIR = Path("/app/media/sora")
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
SESSION_PATH = Path("/root/.local/share/ms-playwright/sora_session.json")


class SoraWorker:
    def __init__(self):
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._logged_in = False
        self._submit_lock = asyncio.Lock()

    async def start(self):
        await sora_queue.connect()
        restored = await sora_queue.restore_interrupted()
        if restored:
            log.info("Restored interrupted Sora jobs", count=len(restored))

        async with async_playwright() as pw:
            self._browser = await pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            ctx_opts = {"viewport": {"width": 1280, "height": 900}}
            if SESSION_PATH.exists():
                ctx_opts["storage_state"] = str(SESSION_PATH)
            self._context = await self._browser.new_context(**ctx_opts)
            self._page = await self._context.new_page()
            await self._login()
            log.info("Sora worker ready")
            await asyncio.gather(self._queue_loop(), self._monitor_loop())

    async def _login(self):
        await self._page.goto(SORA_URL, wait_until="networkidle", timeout=30_000)
        if await self._prompt_visible():
            self._logged_in = True
            log.info("Sora: session valid")
            return
        log.info("Sora: logging in...")
        await self._page.get_by_role("button", name=re.compile("log.?in", re.I)).click(timeout=10_000)
        await self._page.wait_for_url("**/auth/**", timeout=15_000)
        await self._page.get_by_label(re.compile("email", re.I)).fill(settings.SORA_EMAIL)
        await self._page.get_by_role("button", name=re.compile("continue", re.I)).click()
        await self._page.wait_for_timeout(1500)
        await self._page.get_by_label(re.compile("password", re.I)).fill(settings.SORA_PASSWORD)
        await self._page.get_by_role("button", name=re.compile("continue|sign.?in", re.I)).click()
        await self._page.wait_for_url(f"{SORA_URL}/**", timeout=45_000)
        await self._page.wait_for_timeout(2000)
        if not await self._prompt_visible():
            raise RuntimeError("Sora login failed — prompt not found after auth")
        SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
        await self._context.storage_state(path=str(SESSION_PATH))
        self._logged_in = True
        log.info("Sora: logged in, session saved")

    async def _prompt_visible(self) -> bool:
        try:
            return await self._page.locator(
                "[data-testid='prompt-input'], textarea[placeholder], [role='textbox']"
            ).count() > 0
        except Exception:
            return False

    async def _queue_loop(self):
        while True:
            try:
                job = await sora_queue.dequeue(timeout=20)
                if job is None:
                    continue
                if job.gen_type == "video":
                    while await sora_queue.active_video_count() >= settings.SORA_MAX_CONCURRENT:
                        log.debug("Video slots full, waiting...")
                        await asyncio.sleep(15)
                await self._submit(job)
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error("Queue loop error", error=str(e))
                await asyncio.sleep(5)

    async def _submit(self, job: SoraJob):
        async with self._submit_lock:
            await sora_queue.mark_generating(job)
            try:
                await self._page.goto(SORA_URL, wait_until="domcontentloaded", timeout=20_000)
                await self._page.wait_for_timeout(1500)
                # Тип контента
                tab = "Video" if job.gen_type == "video" else "Image"
                t = self._page.get_by_role("tab", name=re.compile(tab, re.I))
                if await t.count() > 0:
                    await t.first.click(); await self._page.wait_for_timeout(400)
                # Соотношение сторон
                ar = self._page.get_by_label(re.compile("aspect.?ratio", re.I))
                if await ar.count() > 0:
                    await ar.first.click(); await self._page.wait_for_timeout(300)
                    opt = self._page.get_by_text(job.aspect_ratio, exact=True)
                    if await opt.count() > 0:
                        await opt.first.click(); await self._page.wait_for_timeout(200)
                # Длительность
                if job.gen_type == "video":
                    db = self._page.get_by_label(re.compile("duration", re.I))
                    if await db.count() > 0:
                        await db.first.click(); await self._page.wait_for_timeout(300)
                        dopt = self._page.get_by_text(re.compile(f"{job.duration_seconds}s?", re.I))
                        if await dopt.count() > 0:
                            await dopt.first.click(); await self._page.wait_for_timeout(200)
                # Промпт
                prompt = self._page.locator(
                    "[data-testid='prompt-input'], textarea[placeholder], [role='textbox']"
                ).first
                await prompt.click(); await prompt.fill(job.prompt)
                await self._page.wait_for_timeout(500)
                # Генерировать
                gb = self._page.get_by_role("button", name=re.compile("generate|create", re.I))
                if await gb.count() == 0:
                    gb = self._page.locator("[data-testid='generate-button']")
                await gb.first.click()
                await self._page.wait_for_timeout(3000)
                # Фиксируем job_id
                url = self._page.url
                m = re.search(r'/(?:jobs|g)/([a-zA-Z0-9_-]{8,})', url)
                if m:
                    job.sora_job_id = m.group(1)
                    await sora_queue.mark_generating(job)
                log.info("Sora job submitted", job_id=job.job_id, sora_id=job.sora_job_id)
            except Exception as e:
                log.error("Sora submit error", job_id=job.job_id, error=str(e))
                await sora_queue.mark_failed(job, str(e))
                await self._pub("sora:failed", {"job_id": job.job_id, "error": str(e),
                                                "content_item_id": job.content_item_id})

    async def _monitor_loop(self):
        while True:
            await asyncio.sleep(25)
            try:
                if await sora_queue.active_video_count() == 0 and await sora_queue.queue_length() == 0:
                    continue
                await self._check_library()
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.warning("Monitor error", error=str(e))

    async def _check_library(self):
        page = self._page
        await page.goto(f"{SORA_URL}/library", wait_until="domcontentloaded", timeout=20_000)
        await page.wait_for_timeout(2000)
        done_cards = page.locator(
            "[data-status='completed'], [data-generation-status='completed'], "
            ".generation-complete, [aria-label*='completed']"
        )
        n = await done_cards.count()
        for i in range(n):
            card = done_cards.nth(i)
            try:
                jid = (await card.get_attribute("data-job-id")
                       or await card.get_attribute("data-generation-id"))
                if not jid:
                    continue
                job = await sora_queue.get_result(jid)
                if not job or job.status != SoraJobStatus.GENERATING:
                    continue
                path = await self._download(card, jid)
                if path:
                    await sora_queue.mark_done(job, path)
                    await self._pub("sora:done", {
                        "job_id": jid,
                        "content_item_id": job.content_item_id,
                        "project_id": job.project_id,
                        "path": path,
                    })
            except Exception as e:
                log.warning("Library card error", error=str(e))

    async def _download(self, card, job_id: str) -> str | None:
        page = self._page
        try:
            await card.hover(); await page.wait_for_timeout(600)
            dlb = card.get_by_role("button", name=re.compile("download", re.I))
            if await dlb.count() == 0:
                dlb = card.locator("[aria-label='Download']")
            if await dlb.count() == 0:
                return None
            async with page.expect_download(timeout=120_000) as dl_info:
                await dlb.first.click()
            dl = await dl_info.value
            name = dl.suggested_filename or f"{job_id}.mp4"
            save = MEDIA_DIR / f"{job_id}_{name}"
            await dl.save_as(str(save))
            log.info("Sora file downloaded", job_id=job_id, path=str(save))
            return str(save)
        except Exception as e:
            log.error("Download error", job_id=job_id, error=str(e))
            return None

    async def _pub(self, channel: str, data: dict):
        import json
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.publish(channel, json.dumps(data))
        await r.aclose()


if __name__ == "__main__":
    worker = SoraWorker()
    asyncio.run(worker.start())
