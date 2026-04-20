# Отдел продвижения — AI Marketing Department

> Автономный AI-отдел маркетинга. 11 агентов, мультиплатформа, умная очередь публикаций.

## Быстрый старт на VPS

### 1. Клонируй репозиторий
```bash
git clone <repo_url> promo-dept
cd promo-dept
```

### 2. Запусти автонастройку
```bash
chmod +x scripts/setup.sh
sudo bash scripts/setup.sh
```

### 3. Заполни .env
```bash
nano .env
```

Обязательные поля:
| Поле | Где взять |
|------|-----------|
| `ADMIN_PASSWORD` | Придумай сильный пароль |
| `DEEPSEEK_API_KEY` | platform.deepseek.com → API Keys |
| `CODEX_CLIENT_ID/SECRET/REFRESH_TOKEN` | OAuth flow (см. ниже) |
| `CLOUDFLARE_TUNNEL_TOKEN` | Cloudflare Zero Trust → Tunnels |
| `DOMAIN` | Твой поддомен (promo.example.com) |
| `VK_NOTIFY_GROUP_TOKEN` | VK → Управление группой → API ключ |
| `VK_OWNER_USER_ID` | Твой числовой VK ID |
| `SORA_EMAIL / SORA_PASSWORD` | Логин от ChatGPT/Sora |

### 4. Настрой Cloudflare Tunnel
1. Зайди в [dash.cloudflare.com](https://dash.cloudflare.com) → Zero Trust → Networks → Tunnels
2. Create a Tunnel → дай имя → скопируй Token в `.env`
3. Public Hostname:
   - Subdomain: `promo` (или любой)
   - Domain: твой домен
   - Service: `http://nginx:80`

### 5. Запусти
```bash
docker-compose up -d
```

### 6. Проверь
```bash
docker-compose ps          # все контейнеры running?
docker-compose logs backend # ошибки?
```

Открой `https://promo.твойдомен.com` — должна появиться страница входа.

---

## Получение Codex OAuth токенов

Codex OAuth работает как в [CodexMonitor](https://github.com/Dimillian/CodexMonitor) — доступ к ChatGPT через OAuth.

Быстрый способ получить refresh_token:
```bash
# Запусти OAuth flow (в разработке — откроет браузер)
python3 scripts/codex_oauth_setup.py
```

---

## Структура проекта

```
promo-dept/
├── docker-compose.yml          # Оркестрация
├── .env.example                # Шаблон переменных
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI точка входа
│   │   ├── core/
│   │   │   ├── config.py       # Настройки
│   │   │   ├── llm_router.py   # DeepSeek ↔ Codex переключение
│   │   │   └── database.py     # SQLAlchemy
│   │   ├── agents/
│   │   │   ├── base.py         # Базовый класс агента
│   │   │   ├── cmo.py          # CMO-оркестратор
│   │   │   ├── market_analyst.py
│   │   │   ├── strategist.py
│   │   │   ├── content_planner.py
│   │   │   ├── copywriter.py
│   │   │   ├── visual_producer.py  # + Sora интеграция
│   │   │   ├── seo.py
│   │   │   ├── publisher.py
│   │   │   ├── community.py
│   │   │   ├── kpi_analyst.py
│   │   │   └── support.py
│   │   ├── services/
│   │   │   ├── vk_notifier.py      # Уведомления тебе через VK
│   │   │   ├── sora_worker.py      # Playwright → Sora
│   │   │   ├── platform_adapters/  # VK, Telegram, YouTube, ...
│   │   │   └── cloud_storage.py    # Google Drive, Яндекс.Диск
│   │   ├── api/                    # FastAPI роутеры
│   │   └── models/                 # SQLAlchemy модели
├── frontend/                       # Next.js дашборд
├── nginx/nginx.conf
├── cloudflared/
└── scripts/
    ├── setup.sh                # Автонастройка VPS
    └── init.sql                # Начальная схема БД
```

---

## Переключение LLM (DeepSeek ↔ Codex)

Дашборд → Агенты → выбери агента → поле «LLM провайдер».
Или глобально: Настройки проекта → LLM по умолчанию.

При недоступности одного провайдера — автоматический fallback на другой.

---

## Лимиты Sora (Business)

- Видео: максимум 2 одновременных генерации
- Система сама считает слоты и ставит в очередь
- Изображения: без ограничений
- Готовые файлы: скачиваются автоматически в `/media/sora/`
- После публикации: архивируются на Google Drive / Яндекс.Диск или удаляются

---

## VK-уведомления

Группа пишет тебе в личку (только тебе!) при:
- Необходимости утвердить контент/стратегию/план
- Успешной публикации
- Ошибках
- Когда агент не может решить задачу сам

Настройка: Дашборд → Настройки → Уведомления → VK

---

## Фазы разработки

- [x] **Фаза 0**: Спецификация и структура
- [ ] **Фаза 1**: Docker, FastAPI, Next.js, Cloudflare Tunnel ← *Мы здесь*
- [ ] **Фаза 2**: CMO + Аналитик рынка, система задач
- [ ] **Фаза 3**: Стратег, Контент-плановик, Копирайтер, Утверждения
- [ ] **Фаза 4**: VK + Telegram публикации, Публикатор, очередь
- [ ] **Фаза 5**: Аналитика, метрики, отчёты
- [ ] **Фаза 6**: YouTube, Instagram, RuTube, Дзен, SEO, Sora
- [ ] **Фаза 7**: Комьюнити, Поддержка, Облачное хранилище
