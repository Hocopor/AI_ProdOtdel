-- Promo Dept — инициализация PostgreSQL
-- Все основные таблицы

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Проекты
CREATE TABLE IF NOT EXISTS projects (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    status VARCHAR(50) DEFAULT 'active', -- active/paused/archived
    settings JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Платформы проекта
CREATE TABLE IF NOT EXISTS project_platforms (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    platform VARCHAR(100) NOT NULL, -- vk/telegram/youtube/rutube/instagram/dzen
    is_enabled BOOLEAN DEFAULT FALSE,
    content_types JSONB DEFAULT '[]', -- ["post","video","story","carousel"]
    credentials_encrypted TEXT,       -- шифрованные ключи
    credentials_verified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Агенты (конфигурация per-проект)
CREATE TABLE IF NOT EXISTS project_agents (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    agent_type VARCHAR(100) NOT NULL, -- cmo/market_analyst/strategist/...
    is_enabled BOOLEAN DEFAULT TRUE,
    llm_provider VARCHAR(50) DEFAULT 'deepseek', -- deepseek/codex
    custom_system_prompt TEXT,
    config JSONB DEFAULT '{}',
    last_active_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Задачи агентов
CREATE TABLE IF NOT EXISTS agent_tasks (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    agent_type VARCHAR(100),
    task_type VARCHAR(100), -- research/strategy/content_plan/copywrite/publish/...
    status VARCHAR(50) DEFAULT 'pending', -- pending/running/completed/failed
    input_data JSONB,
    output_data JSONB,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Логи агентов
CREATE TABLE IF NOT EXISTS agent_logs (
    id SERIAL PRIMARY KEY,
    project_id INT,
    agent_type VARCHAR(100),
    level VARCHAR(20) DEFAULT 'info', -- debug/info/warning/error
    action VARCHAR(255),
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Стратегии
CREATE TABLE IF NOT EXISTS strategies (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    version INT DEFAULT 1,
    content JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'draft', -- draft/pending_approval/approved/archived
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Контент-планы
CREATE TABLE IF NOT EXISTS content_plans (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    period_start DATE,
    period_end DATE,
    plan_data JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'draft',
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Контент
CREATE TABLE IF NOT EXISTS content_items (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    content_plan_id INT REFERENCES content_plans(id),
    content_type VARCHAR(50), -- post/video/carousel/story/short/article
    title VARCHAR(500),
    body_text TEXT,
    media_urls JSONB DEFAULT '[]',
    media_local_paths JSONB DEFAULT '[]',
    metadata JSONB DEFAULT '{}',  -- хэштеги, описания, alt-тексты
    status VARCHAR(50) DEFAULT 'draft',
    created_by_agent VARCHAR(100),
    approved_at TIMESTAMPTZ,
    rejection_reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Публикации (контент → платформа)
CREATE TABLE IF NOT EXISTS publications (
    id SERIAL PRIMARY KEY,
    content_id INT REFERENCES content_items(id),
    project_id INT,
    platform VARCHAR(100) NOT NULL,
    status VARCHAR(50) DEFAULT 'scheduled', -- scheduled/publishing/published/failed/cancelled
    scheduled_for TIMESTAMPTZ NOT NULL,
    published_at TIMESTAMPTZ,
    platform_post_id VARCHAR(255),  -- ID поста на платформе
    platform_url TEXT,
    error_message TEXT,
    retry_count INT DEFAULT 0,
    archived_url TEXT,  -- Google Drive / Яндекс.Диск
    media_deleted BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Метрики публикаций
CREATE TABLE IF NOT EXISTS publication_metrics (
    id SERIAL PRIMARY KEY,
    publication_id INT REFERENCES publications(id),
    platform VARCHAR(100),
    views INT DEFAULT 0,
    likes INT DEFAULT 0,
    comments INT DEFAULT 0,
    shares INT DEFAULT 0,
    saves INT DEFAULT 0,
    reach INT DEFAULT 0,
    impressions INT DEFAULT 0,
    clicks INT DEFAULT 0,
    er_percent DECIMAL(5,2),  -- engagement rate
    collected_at TIMESTAMPTZ DEFAULT NOW()
);

-- Очередь утверждений
CREATE TABLE IF NOT EXISTS approvals (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    approval_type VARCHAR(100) NOT NULL, -- strategy/content/content_plan/report/correction
    entity_id INT,
    entity_type VARCHAR(100),
    title VARCHAR(500),
    message TEXT,
    data JSONB,
    status VARCHAR(50) DEFAULT 'pending', -- pending/approved/rejected/revision_requested
    feedback_text TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

-- Отчёты аналитики
CREATE TABLE IF NOT EXISTS analytics_reports (
    id SERIAL PRIMARY KEY,
    project_id INT REFERENCES projects(id) ON DELETE CASCADE,
    period_type VARCHAR(50), -- daily/biweekly/monthly/quarterly/yearly
    period_start DATE,
    period_end DATE,
    report_data JSONB,
    suggestions JSONB,  -- предложения по корректировкам
    status VARCHAR(50) DEFAULT 'draft', -- draft/pending_approval/approved
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Комментарии / активность комьюнити
CREATE TABLE IF NOT EXISTS community_activity (
    id SERIAL PRIMARY KEY,
    project_id INT,
    platform VARCHAR(100),
    publication_id INT REFERENCES publications(id),
    activity_type VARCHAR(50), -- comment/dm/mention/reply
    external_id VARCHAR(255),  -- ID комментария на платформе
    author_name VARCHAR(255),
    author_id VARCHAR(255),
    content TEXT,
    sentiment VARCHAR(20),  -- positive/negative/neutral
    status VARCHAR(50) DEFAULT 'pending', -- pending/replied/escalated/ignored
    our_reply TEXT,
    replied_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Индексы для производительности
CREATE INDEX IF NOT EXISTS idx_publications_scheduled ON publications(scheduled_for, status);
CREATE INDEX IF NOT EXISTS idx_content_items_project ON content_items(project_id, status);
CREATE INDEX IF NOT EXISTS idx_approvals_pending ON approvals(project_id, status) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_agent_logs_project ON agent_logs(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_publication ON publication_metrics(publication_id);

-- Начальные данные
INSERT INTO projects (name, description, status)
VALUES ('Тестовый проект', 'Первый проект для проверки системы', 'active')
ON CONFLICT DO NOTHING;
