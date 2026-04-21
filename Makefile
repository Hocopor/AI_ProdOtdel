# Makefile — удобные команды для Promo Dept

.PHONY: up down restart logs shell-backend shell-db migrate status build clean backup

# ─── Запуск / остановка ────────────────────────────────────
up:
	docker-compose up -d
	@echo "✓ Запущено. Открой https://$$(grep DOMAIN .env | cut -d= -f2)"

down:
	docker-compose down

restart:
	docker-compose restart

rebuild:
	docker-compose down
	docker-compose build --no-cache
	docker-compose up -d

# ─── Логи ─────────────────────────────────────────────────
logs:
	docker-compose logs -f --tail=100

logs-backend:
	docker-compose logs -f backend --tail=100

logs-celery:
	docker-compose logs -f celery_worker --tail=100

logs-sora:
	docker-compose logs -f playwright --tail=100

# ─── Статус ───────────────────────────────────────────────
status:
	docker-compose ps
	@echo ""
	@echo "Использование ресурсов:"
	@docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"

# ─── Shell ────────────────────────────────────────────────
shell-backend:
	docker-compose exec backend bash

shell-db:
	docker-compose exec postgres psql -U $$(grep POSTGRES_USER .env | cut -d= -f2) $$(grep POSTGRES_DB .env | cut -d= -f2)

# ─── БД ───────────────────────────────────────────────────
migrate:
	docker-compose exec backend alembic upgrade head

migrate-create:
	docker-compose exec backend alembic revision --autogenerate -m "$(msg)"

# ─── Бэкап ────────────────────────────────────────────────
backup:
	@mkdir -p backups
	@FILENAME=backups/db_$$(date +%Y%m%d_%H%M%S).sql.gz && \
	docker-compose exec -T postgres pg_dump \
		-U $$(grep POSTGRES_USER .env | cut -d= -f2) \
		$$(grep POSTGRES_DB .env | cut -d= -f2) | gzip > $$FILENAME && \
	echo "✓ Бэкап: $$FILENAME"

install-cron:
	sudo bash scripts/install_cron.sh

update:
	bash scripts/update.sh

# ─── Чистка ───────────────────────────────────────────────
clean-media:
	@echo "Удаляем медиафайлы старше 7 дней..."
	find . -path "*/media/*" -mtime +7 -type f -delete
	@echo "✓ Готово"

clean:
	docker-compose down -v --remove-orphans
	docker system prune -f
	@echo "⚠ Все данные удалены!"
