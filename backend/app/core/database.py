"""
SQLAlchemy ORM модели — полное зеркало init.sql.
Используют asyncpg для асинхронной работы.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime,
    ForeignKey, JSON, Numeric, Date, Index
)
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.sql import func

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_async_engine(settings.DATABASE_URL, echo=settings.ENVIRONMENT == "development")
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


# ─── Модели ───────────────────────────────────────────────

class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text)
    status = Column(String(50), default="active")
    settings = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    platforms = relationship("ProjectPlatform", back_populates="project", cascade="all, delete")
    agents = relationship("ProjectAgent", back_populates="project", cascade="all, delete")
    content_items = relationship("ContentItem", back_populates="project", cascade="all, delete")
    approvals = relationship("Approval", back_populates="project", cascade="all, delete")


class ProjectPlatform(Base):
    __tablename__ = "project_platforms"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    platform = Column(String(100), nullable=False)
    is_enabled = Column(Boolean, default=False)
    content_types = Column(JSON, default=[])
    credentials_encrypted = Column(Text)
    credentials_verified_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("Project", back_populates="platforms")


class ProjectAgent(Base):
    __tablename__ = "project_agents"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    agent_type = Column(String(100), nullable=False)
    is_enabled = Column(Boolean, default=True)
    llm_provider = Column(String(50), default="deepseek")
    custom_system_prompt = Column(Text)
    config = Column(JSON, default={})
    last_active_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("Project", back_populates="agents")


class AgentTask(Base):
    __tablename__ = "agent_tasks"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    agent_type = Column(String(100))
    task_type = Column(String(100))
    status = Column(String(50), default="pending")
    input_data = Column(JSON)
    output_data = Column(JSON)
    error_message = Column(Text)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgentLog(Base):
    __tablename__ = "agent_logs"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer)
    agent_type = Column(String(100))
    level = Column(String(20), default="info")
    action = Column(String(255))
    details = Column(JSON)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("idx_agent_logs_project", "project_id", "created_at"),
    )


class Strategy(Base):
    __tablename__ = "strategies"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    version = Column(Integer, default=1)
    content = Column(JSON, nullable=False)
    status = Column(String(50), default="draft")
    approved_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ContentPlan(Base):
    __tablename__ = "content_plans"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    period_start = Column(Date)
    period_end = Column(Date)
    plan_data = Column(JSON, nullable=False)
    status = Column(String(50), default="draft")
    approved_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ContentItem(Base):
    __tablename__ = "content_items"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    content_plan_id = Column(Integer, ForeignKey("content_plans.id"))
    content_type = Column(String(50))
    title = Column(String(500))
    body_text = Column(Text)
    media_urls = Column(JSON, default=[])
    media_local_paths = Column(JSON, default=[])
    metadata = Column(JSON, default={})
    status = Column(String(50), default="draft")
    created_by_agent = Column(String(100))
    approved_at = Column(DateTime(timezone=True))
    rejection_reason = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    project = relationship("Project", back_populates="content_items")
    publications = relationship("Publication", back_populates="content_item", cascade="all, delete")

    __table_args__ = (
        Index("idx_content_items_project", "project_id", "status"),
    )


class Publication(Base):
    __tablename__ = "publications"
    id = Column(Integer, primary_key=True)
    content_id = Column(Integer, ForeignKey("content_items.id"))
    project_id = Column(Integer)
    platform = Column(String(100), nullable=False)
    status = Column(String(50), default="scheduled")
    scheduled_for = Column(DateTime(timezone=True), nullable=False)
    published_at = Column(DateTime(timezone=True))
    platform_post_id = Column(String(255))
    platform_url = Column(Text)
    error_message = Column(Text)
    retry_count = Column(Integer, default=0)
    archived_url = Column(Text)
    media_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    content_item = relationship("ContentItem", back_populates="publications")
    metrics = relationship("PublicationMetric", back_populates="publication", cascade="all, delete")

    __table_args__ = (
        Index("idx_publications_scheduled", "scheduled_for", "status"),
    )


class PublicationMetric(Base):
    __tablename__ = "publication_metrics"
    id = Column(Integer, primary_key=True)
    publication_id = Column(Integer, ForeignKey("publications.id"))
    platform = Column(String(100))
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments = Column(Integer, default=0)
    shares = Column(Integer, default=0)
    saves = Column(Integer, default=0)
    reach = Column(Integer, default=0)
    impressions = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    er_percent = Column(Numeric(5, 2))
    collected_at = Column(DateTime(timezone=True), server_default=func.now())

    publication = relationship("Publication", back_populates="metrics")

    __table_args__ = (
        Index("idx_metrics_publication", "publication_id"),
    )


class Approval(Base):
    __tablename__ = "approvals"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    approval_type = Column(String(100), nullable=False)
    entity_id = Column(Integer)
    entity_type = Column(String(100))
    title = Column(String(500))
    message = Column(Text)
    data = Column(JSON)
    status = Column(String(50), default="pending")
    feedback_text = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))

    project = relationship("Project", back_populates="approvals")

    __table_args__ = (
        Index("idx_approvals_pending", "project_id", "status"),
    )


class AnalyticsReport(Base):
    __tablename__ = "analytics_reports"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    period_type = Column(String(50))
    period_start = Column(Date)
    period_end = Column(Date)
    report_data = Column(JSON)
    suggestions = Column(JSON)
    status = Column(String(50), default="draft")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CommunityActivity(Base):
    __tablename__ = "community_activity"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer)
    platform = Column(String(100))
    publication_id = Column(Integer, ForeignKey("publications.id"))
    activity_type = Column(String(50))
    external_id = Column(String(255))
    author_name = Column(String(255))
    author_id = Column(String(255))
    content = Column(Text)
    sentiment = Column(String(20))
    status = Column(String(50), default="pending")
    our_reply = Column(Text)
    replied_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
