from contextlib import asynccontextmanager
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.core.database import engine, Base
from app.api import auth, projects, agents, content, publications, analytics, platforms, approvals, notifications
from app.core.security import RateLimitMiddleware

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting Promo Dept backend", environment=settings.ENVIRONMENT)
    # Создать таблицы если нет (в prod используй Alembic)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    log.info("Shutting down")


app = FastAPI(
    title="Promo Dept API",
    version="1.0.0",
    docs_url="/api/docs" if settings.ENVIRONMENT == "development" else None,
    redoc_url=None,
    lifespan=lifespan,
)

# --- Middlewares ---
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["*"],  # Cloudflare Tunnel → ограничиваем на уровне Tunnel
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"https://{settings.DOMAIN}"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)

# --- Роутеры ---
app.include_router(auth.router,          prefix="/api/auth",          tags=["auth"])
app.include_router(projects.router,      prefix="/api/projects",      tags=["projects"])
app.include_router(agents.router,        prefix="/api/agents",        tags=["agents"])
app.include_router(content.router,       prefix="/api/content",       tags=["content"])
app.include_router(publications.router,  prefix="/api/publications",  tags=["publications"])
app.include_router(analytics.router,     prefix="/api/analytics",     tags=["analytics"])
app.include_router(platforms.router,     prefix="/api/platforms",     tags=["platforms"])
app.include_router(approvals.router,     prefix="/api/approvals",     tags=["approvals"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])


@app.get("/api/health")
async def health():
    return {"status": "ok"}
