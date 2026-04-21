#!/bin/bash
# update.sh — обновление проекта без даунтайма
# Использование: bash scripts/update.sh

set -e
PROMO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROMO_DIR"

echo "=== Promo Dept Update ==="
echo "Директория: $PROMO_DIR"

# 1. Бэкап перед обновлением
echo "[1/4] Создаю бэкап БД..."
bash scripts/backup.sh

# 2. Получаем изменения
echo "[2/4] Обновляю код..."
git pull origin main

# 3. Пересобираем изменённые образы
echo "[3/4] Пересобираю образы..."
docker-compose build --no-cache backend frontend

# 4. Плавный рестарт (один контейнер за раз)
echo "[4/4] Перезапускаю сервисы..."
docker-compose up -d --no-deps backend
sleep 5
docker-compose up -d --no-deps celery_worker celery_beat
sleep 3
docker-compose up -d --no-deps frontend playwright

# Проверяем
echo ""
echo "Статус после обновления:"
docker-compose ps

echo ""
echo "✓ Обновление завершено!"
