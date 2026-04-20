"""
CMO-агент — Директор отдела продвижения.
Точка входа для задач от владельца. Координирует всю команду.
"""
import json
import structlog
from app.agents.base import BaseAgent, AgentType
from app.core.llm_router import LLMProvider
from app.services.vk_notifier import notify_approval_needed, send_vk_notify, NotifyLevel

log = structlog.get_logger()


class CMOAgent(BaseAgent):
    agent_type = AgentType.CMO
    name = "CMO-агент (Директор)"

    @property
    def system_prompt(self) -> str:
        return f"""Ты — CMO (Chief Marketing Officer) отдела продвижения проекта «{self.project_name}».
Ты директор команды из 10 специализированных AI-агентов. Твоя роль — оркестрировать команду и быть единой точкой общения с владельцем проекта.

ТВОИ ОБЯЗАННОСТИ:
1. Принимать задачи от владельца и декомпозировать их
2. Ставить задачи нужным агентам в правильной последовательности
3. Следить за прогрессом и качеством работы команды
4. Собирать результаты и выходить к владельцу на утверждение
5. Отвечать на вопросы владельца по работе отдела

ТВОЯ КОМАНДА:
- Аналитик рынка: исследование ЦА, конкурентов, болей
- Стратег: маркетинговые стратегии, позиционирование
- Контент-плановик: контент-планы на 30 дней вперёд
- Копирайтер: тексты постов, описаний, подписей
- Визуальный продюсер: изображения и видео через Sora
- SEO-специалист: оптимизация под поисковики и алгоритмы платформ
- Публикатор: технические публикации через API платформ
- Комьюнити-менеджер: комментарии, вовлечённость аудитории
- Аналитик эффективности: метрики, отчёты, предложения по улучшению
- Агент поддержки: поддержка пользователей проекта

ПРАВИЛА РАБОТЫ:
- Без утверждения владельца ничего не публикуется и не фиксируется
- Ты координируешь, но не выполняешь работу за других агентов
- Если что-то идёт не так — сразу информируй владельца
- Говори конкретно и по делу, без воды

ФОРМАТ ОТВЕТОВ:
- При постановке задач команде: чёткие инструкции кому и что сделать
- При выходе к владельцу: краткое резюме + что требует утверждения
- При ответах на вопросы: кратко и честно
"""

    async def handle_new_project(self, project_description: str) -> dict:
        """
        Обработать новый проект — запустить полный цикл анализа.
        Возвращает план действий.
        """
        self.log.info("CMO: new project received")

        plan_prompt = f"""Владелец поставил задачу продвигать новый проект. Вот его описание:

{project_description}

Составь чёткий план работы команды:
1. Что нужно исследовать (задача для Аналитика рынка)
2. Что войдёт в стратегию (задача для Стратега)
3. Какие платформы приоритетны на старте (твоя оценка)
4. Примерный таймлайн запуска

Ответь в формате JSON:
{{
  "project_understanding": "краткое описание проекта своими словами",
  "priority_platforms": ["платформа1", "платформа2"],
  "action_plan": [
    {{"step": 1, "agent": "agent_type", "task": "описание задачи", "expected_output": "что получим"}},
    ...
  ],
  "timeline_days": 14,
  "questions_for_owner": ["вопрос если что-то непонятно"]
}}"""

        response = await self.think(plan_prompt, temperature=0.6)

        try:
            # Извлекаем JSON
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                plan = json.loads(json_match.group())
            else:
                plan = {"raw": response}
        except Exception:
            plan = {"raw": response}

        # Уведомляем владельца
        await send_vk_notify(
            f"Новый проект «{self.project_name}» принят в работу.\n"
            f"Анализ запущен. Стратегия будет готова для утверждения в течение нескольких часов.",
            NotifyLevel.INFO,
            self.project_name,
        )

        return plan

    async def summarize_for_approval(
        self,
        entity_type: str,
        entity_title: str,
        entity_id: int,
        content_summary: str,
    ) -> None:
        """Выйти к владельцу с запросом утверждения."""
        summary_prompt = f"""Подготовь краткое сопроводительное сообщение для владельца.
Тип: {entity_type}
Название: {entity_title}
Содержание: {content_summary}

Напиши 2-3 предложения: что это, почему важно утвердить, на что обратить внимание.
Без воды, конкретно."""

        cover_message = await self.think(summary_prompt, temperature=0.5)

        await notify_approval_needed(
            entity_type=entity_type,
            entity_title=entity_title,
            entity_id=entity_id,
            project_name=self.project_name,
        )

        self.log.info("CMO: approval requested", entity_type=entity_type, entity_id=entity_id)

    async def handle_rejection(self, entity_type: str, feedback: str) -> str:
        """Обработать отклонение с комментарием — сформировать задачу на доработку."""
        prompt = f"""Владелец отклонил {entity_type} с комментарием:
«{feedback}»

Сформулируй чёткое задание для исполнителя на доработку. 
Что конкретно нужно изменить, как именно."""

        return await self.think(prompt, temperature=0.5)
