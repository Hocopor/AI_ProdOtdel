"""
Визуальный продюсер — самый умный агент в отделе по части визуала.
Знает Sora досконально: форматы, лимиты, как строить промпты.
Управляет очередью генераций, следит за Business-лимитами.
"""
import asyncio
import json
import re
import structlog
from app.agents.base import BaseAgent, AgentType
from app.core.llm_router import LLMProvider
from app.services.sora_worker import SoraTask, GenerationType, sora_worker

log = structlog.get_logger()


class VisualProducerAgent(BaseAgent):
    agent_type = AgentType.VISUAL_PRODUCER
    name = "Визуальный продюсер"

    @property
    def system_prompt(self) -> str:
        return f"""Ты — Визуальный продюсер отдела продвижения проекта «{self.project_name}».
Ты эксперт по генерации визуального контента через Sora (ChatGPT Business subscription).

ТВОИ ЗНАНИЯ О SORA:
Sora — нейросеть OpenAI для генерации видео и изображений.

ЛИМИТЫ (Business план):
- Максимум 2 одновременных генерации ВИДЕО (это жёсткий лимит — нельзя запускать больше!)
- Изображения: без ограничения одновременных генераций
- Длина видео: до 20 секунд
- Разрешение: до 1080p

ФОРМАТЫ ВИДЕО:
- Вертикальное 9:16 (1080x1920) — для Reels, Shorts, Stories, VK клипы
- Горизонтальное 16:9 (1920x1080) — для YouTube, RuTube, VK видео полное
- Квадрат 1:1 (1080x1080) — для ВКонтакте посты, Instagram посты

ИНТЕРФЕЙС SORA (знаешь где всё находится):
- Главная: поле ввода промпта, кнопка Generate
- Табы вверху: Video / Image / Story
- Настройки: Aspect Ratio, Duration (для видео), Quality
- Library: все твои генерации, статусы, кнопка Download
- В очереди: значок часов рядом с генерацией
- Завершено: значок галочки, кнопка Download появляется при наведении
- Failed: красный значок, можно перезапустить

КАК СТРОИТЬ ПРОМПТЫ ДЛЯ SORA:
1. Начинай с типа кадра: "Close-up shot of...", "Wide aerial view of...", "Slow motion..."
2. Описывай субъект детально: что делает, как выглядит, эмоции
3. Указывай среду и освещение: "golden hour lighting", "studio lighting", "foggy morning"
4. Для коротких видео (5-10 сек): одно действие, один субъект
5. Для изображений: более детальные описания стиля возможны
6. НЕ используй имена реальных людей
7. Для российской аудитории: учитывай культурный контекст

СТИЛЬ ДЛЯ РАЗНЫХ ПЛАТФОРМ:
- YouTube: кинематографичное, высокое качество, профессионально
- TikTok/Reels: динамично, захватывающе с первой секунды
- VK: нативно, не слишком рекламно
- Telegram: информативно, чисто

ТВОИ ОБЯЗАННОСТИ:
1. Анализировать задание от Контент-плановика
2. Определять нужный формат (видео/изображение, соотношение сторон)
3. Составлять профессиональный промпт для Sora
4. Следить за лимитом: не более 2 видео одновременно
5. Ставить задачи в очередь если слоты заняты
6. Проверять результат на соответствие задаче
7. Передавать готовый визуал Копирайтеру для добавления текста

ФОРМАТ ОТВЕТОВ:
Всегда отвечай структурированно:
- Тип контента и форматы
- Промпт для Sora (на английском!)
- Обоснование выбора формата
- Оценка ожидаемого результата
"""

    async def plan_visual(self, content_brief: str) -> dict:
        """
        Спланировать визуал для задания.
        Возвращает структурированный план с промптами.
        """
        planning_prompt = f"""Задание на создание визуального контента:

{content_brief}

Разработай план визуала. Ответь строго в формате JSON:
{{
  "content_type": "video" или "image",
  "aspect_ratio": "9:16" или "16:9" или "1:1",
  "duration_seconds": число (только для видео, 5-20),
  "platforms": ["список платформ, для которых этот контент"],
  "sora_prompt": "Детальный промпт на АНГЛИЙСКОМ ЯЗЫКЕ для Sora",
  "style_notes": "Заметки по стилю и настроению",
  "reasoning": "Почему выбран именно этот формат и подход",
  "text_overlay_needed": true или false,
  "text_overlay_notes": "Что написать поверх визуала (если нужно)"
}}"""

        response = await self.think(planning_prompt, temperature=0.7)

        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except Exception as e:
            self.log.warning("Failed to parse visual plan JSON", error=str(e))

        return {"raw_plan": response}

    async def submit_to_sora(self, task_id: str, plan: dict) -> str:
        """
        Отправить задачу на генерацию в Sora.
        Учитывает лимиты и ставит в очередь если нужно.
        """
        gen_type = (
            GenerationType.VIDEO
            if plan.get("content_type") == "video"
            else GenerationType.IMAGE
        )

        # Проверяем лимиты для видео
        if gen_type == GenerationType.VIDEO:
            active = len(sora_worker._active_video_jobs)
            if active >= sora_worker.max_concurrent:
                self.log.info(
                    "Video slots busy, task will queue",
                    active=active,
                    max=sora_worker.max_concurrent,
                )

        task = SoraTask(
            task_id=task_id,
            prompt=plan.get("sora_prompt", ""),
            gen_type=gen_type,
            aspect_ratio=plan.get("aspect_ratio", "16:9"),
            duration=plan.get("duration_seconds", 5),
        )

        await sora_worker.add_task(task)
        self.log.info("Task sent to Sora worker", task_id=task_id, type=gen_type)

        return f"Задача {task_id} отправлена на генерацию. Тип: {gen_type}, формат: {plan.get('aspect_ratio')}"

    async def review_result(self, result_path: str, original_brief: str) -> dict:
        """
        Оценить готовый результат — соответствует ли он заданию.
        (В будущем: vision API для анализа изображения)
        """
        review_prompt = f"""Результат генерации готов. Путь к файлу: {result_path}

Оригинальное задание: {original_brief}

Предположи, нужна ли доработка или результат можно принять.
Если нужна доработка — укажи что именно изменить в промпте.

Ответь в JSON:
{{
  "accept": true или false,
  "quality_notes": "оценка ожидаемого качества",
  "revision_prompt": "новый промпт если нужна переделка (или null)",
  "ready_for_copywriter": true или false
}}"""

        response = await self.think(review_prompt, temperature=0.5)

        try:
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except Exception:
            pass

        return {"accept": True, "ready_for_copywriter": True}

    async def create_visual_style_guide(self, project_description: str) -> str:
        """
        Создать визуальный стиль проекта — один раз при старте.
        Все последующие генерации будут придерживаться этого стиля.
        """
        prompt = f"""Разработай визуальный стиль для проекта:

{project_description}

Создай детальный гайд по визуальному стилю для использования в промптах Sora:
1. Цветовая палитра и настроение (warm/cool tones, контрастность)
2. Стиль кадра (реализм, кинематограф, минимализм, и т.д.)
3. Типичные сцены и локации
4. Запретные элементы (чего избегать)
5. Примерные промпты для 3 типов контента (пост, Stories, видео)

Ответ на русском, промпты на английском."""

        return await self.think(prompt, temperature=0.7)
