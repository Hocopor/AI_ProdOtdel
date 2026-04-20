"""
LLM Router — единая точка доступа к языковым моделям.
Поддерживает DeepSeek API и Codex OAuth (ChatGPT).
Переключение per-агент или глобально.
"""
import time
import httpx
import structlog
from enum import Enum
from typing import Optional
from openai import AsyncOpenAI

from app.core.config import settings

log = structlog.get_logger()


class LLMProvider(str, Enum):
    DEEPSEEK = "deepseek"
    CODEX = "codex"


class CodexOAuthClient:
    """
    Аутентификация через Codex OAuth (как в CodexMonitor / Dimillian).
    Использует refresh_token для получения access_token.
    """
    TOKEN_URL = "https://auth.openai.com/oauth/token"
    _access_token: Optional[str] = None
    _expires_at: float = 0

    def __init__(self):
        self.client_id = settings.CODEX_CLIENT_ID
        self.client_secret = settings.CODEX_CLIENT_SECRET
        self.refresh_token = settings.CODEX_REFRESH_TOKEN

    async def get_access_token(self) -> str:
        if self._access_token and time.time() < self._expires_at - 60:
            return self._access_token

        async with httpx.AsyncClient() as client:
            resp = await client.post(self.TOKEN_URL, json={
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "refresh_token": self.refresh_token,
            })
            resp.raise_for_status()
            data = resp.json()

        self._access_token = data["access_token"]
        self._expires_at = time.time() + data.get("expires_in", 3600)
        log.debug("Codex OAuth token refreshed")
        return self._access_token

    async def get_openai_client(self) -> AsyncOpenAI:
        token = await self.get_access_token()
        return AsyncOpenAI(
            api_key=token,
            base_url="https://api.openai.com/v1",
        )


# Синглтоны
_deepseek_client = AsyncOpenAI(
    api_key=settings.DEEPSEEK_API_KEY,
    base_url=settings.DEEPSEEK_BASE_URL,
)
_codex_oauth = CodexOAuthClient()


async def get_llm_client(provider: LLMProvider) -> tuple[AsyncOpenAI, str]:
    """
    Возвращает (клиент, модель) для нужного провайдера.
    """
    if provider == LLMProvider.DEEPSEEK:
        return _deepseek_client, settings.DEEPSEEK_MODEL
    elif provider == LLMProvider.CODEX:
        client = await _codex_oauth.get_openai_client()
        return client, settings.CODEX_MODEL
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")


async def chat_completion(
    messages: list[dict],
    provider: LLMProvider = LLMProvider.DEEPSEEK,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    fallback: bool = True,
) -> str:
    """
    Универсальный вызов. При ошибке основного провайдера — fallback на другой.
    """
    client, model = await get_llm_client(provider)

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content

    except Exception as e:
        log.warning("LLM provider failed", provider=provider, error=str(e))

        if fallback:
            fallback_provider = (
                LLMProvider.CODEX if provider == LLMProvider.DEEPSEEK
                else LLMProvider.DEEPSEEK
            )
            log.info("Falling back to", provider=fallback_provider)
            client, model = await get_llm_client(fallback_provider)
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return response.choices[0].message.content

        raise
