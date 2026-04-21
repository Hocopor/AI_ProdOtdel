#!/bin/bash
# install_cron.sh — установка автоматических задач через cron
# Запускай: sudo bash scripts/install_cron.sh

PROMO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_SCRIPT="$PROMO_DIR/scripts/backup.sh"
LOG_DIR="/var/log/promo-dept"

chmod +x "$BACKUP_SCRIPT"
mkdir -p "$LOG_DIR"

# Добавляем cron-задачи (без дублирования)
crontab -l 2>/dev/null | grep -v "promo-dept" | {
  cat
  # Бэкап в 03:00 каждый день
  echo "0 3 * * * $BACKUP_SCRIPT >> $LOG_DIR/backup.log 2>&1"
  # Очистка старых медиафайлов в 04:00 каждое воскресенье
  echo "0 4 * * 0 find $PROMO_DIR/backend/app/media -mtime +7 -type f -delete >> $LOG_DIR/cleanup.log 2>&1"
  # Рестарт если память > 85% (каждые 6 часов проверка)
  echo "0 */6 * * * free | awk '/Mem/{if(\$3/\$2*100>85) system(\"cd $PROMO_DIR && docker-compose restart backend celery_worker\")}' >> $LOG_DIR/memory.log 2>&1"
} | crontab -

echo "✓ Cron задачи установлены:"
crontab -l | grep promo
