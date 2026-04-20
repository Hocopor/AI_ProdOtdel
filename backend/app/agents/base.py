"""
Базовый класс для всех агентов отдела продвижения.
Каждый агент наследует этот класс, переопределяет system_prompt и инструменты.
"""
import structlog
from abc import ABC, abstractmethod
from typing import Any
from enum import Enum

from app.core.llm_router import LLMProvider, chat_completion
from app.services.vk_notifier import notify_agent_needs_you

log = structlog.get_logger()


class AgentType(str, Enum):
    CMO = "cmo"
    MARKET_ANALYST = "market_analyst"
    STRATEGIST = "strategist"
    CONTENT_PLANNER = "content_planner"
    COPYWRITER = "copywriter"
    VISUAL_PRODUCER = "visual_producer"
    SEO = "seo"
    PUBLISHER = "publisher"
    COMMUNITY = "community"
    KPI_ANALYST = "kpi_analyst"
    SUPPORT = "support"


class BaseAgent(ABC):
    """
    Базовый агент. Каждый агент имеет:
    - Свою роль и system_prompt
    - Выбранный LLM провайдер (переключается через UI)
    - Память в рамках задачи (список сообщений)
    - Возможность вызвать владельца
    - Возможность логировать в БД
    """

    agent_type: AgentType
    name: str  # человекочитаемое имя

    def __init__(
        self,
        project_id: int,
        project_name: str,
        llm_provider: LLMProvider = LLMProvider.DEEPSEEK,
        config: dict | None = None,
    ):
        self.project_id = project_id
        self.project_name = project_name
        self.llm_provider = llm_provider
        self.config = config or {}
        self._conversation: list[dict] = []
        self.log = log.bind(
            agent=self.agent_type,
            project_id=project_id,
        )

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Определяется в каждом агенте."""
        ...

    async def think(
        self,
        user_message: str,
        temperature: float = 0.7,
        reset_context: bool = False,
    ) -> str:
        """
        Основной метод: отправить сообщение агенту, получить ответ.
        Сохраняет историю разговора (в рамках задачи).
        """
        if reset_context:
            self._conversation = []

        self._conversation.append({"role": "user", "content": user_message})

        messages = [
            {"role": "system", "content": self.system_prompt},
            *self._conversation,
        ]

        self.log.debug("Agent thinking", provider=self.llm_provider, messages_count=len(messages))

        response = await chat_completion(
            messages=messages,
            provider=self.llm_provider,
            temperature=temperature,
        )

        self._conversation.append({"role": "assistant", "content": response})
        self.log.debug("Agent response", length=len(response))

        return response

    async def call_owner(self, situation: str) -> None:
        """Агент не может решить задачу сам — вызывает владельца."""
        self.log.info("Agent calling owner", situation=situation[:100])
        await notify_agent_needs_you(
            agent_name=self.name,
            situation=situation,
            project_name=self.project_name,
        )

    def switch_provider(self, provider: LLMProvider) -> None:
        """Переключить LLM провайдер (вызывается из UI или CMO)."""
        self.log.info("Switching LLM provider", from_=self.llm_provider, to=provider)
        self.llm_provider = provider
        self._conversation = []  # сбросить контекст при смене модели

    async def chat(self, user_message: str) -> str:
        """
        Чат-режим: ты пишешь агенту напрямую.
        Не сбрасывает рабочий контекст — отдельный диалог.
        """
        # Для чата используем отдельную историю (не трогаем рабочую)
        chat_messages = [
            {"role": "system", "content": self.system_prompt + "\n\nСейчас тебе пишет владелец напрямую. Ответь как коллега — кратко и по делу."},
            {"role": "user", "content": user_message},
        ]
        return await chat_completion(
            messages=chat_messages,
            provider=self.llm_provider,
            temperature=0.8,
        )
