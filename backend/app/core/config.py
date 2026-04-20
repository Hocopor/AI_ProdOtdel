from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Literal


class Settings(BaseSettings):
    # Окружение
    ENVIRONMENT: Literal["development", "production"] = "production"
    LOG_LEVEL: str = "INFO"
    DOMAIN: str = "promo.yourdomain.com"

    # БД
    DATABASE_URL: str
    POSTGRES_DB: str = "promo_dept"
    POSTGRES_USER: str = "promo"
    POSTGRES_PASSWORD: str

    # Redis
    REDIS_URL: str
    REDIS_PASSWORD: str

    # Безопасность
    SECRET_KEY: str
    ENCRYPTION_KEY: str  # 32 байта, для Fernet
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Владелец
    ADMIN_PASSWORD: str

    # LLM — DeepSeek
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    # LLM — Codex OAuth
    CODEX_CLIENT_ID: str = ""
    CODEX_CLIENT_SECRET: str = ""
    CODEX_REFRESH_TOKEN: str = ""
    CODEX_MODEL: str = "gpt-4.5-preview"

    # VK уведомления
    VK_NOTIFY_GROUP_TOKEN: str = ""
    VK_OWNER_USER_ID: str = ""

    # Sora
    SORA_EMAIL: str = ""
    SORA_PASSWORD: str = ""
    SORA_MAX_CONCURRENT: int = 2

    # Cloudflare
    CLOUDFLARE_TUNNEL_TOKEN: str = ""

    # Google Drive
    GOOGLE_DRIVE_CREDENTIALS_JSON: str = ""

    # Яндекс.Диск
    YANDEX_DISK_TOKEN: str = ""

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
