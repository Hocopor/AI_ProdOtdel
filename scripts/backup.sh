#!/bin/bash
# ==========================================================
# backup.sh — автоматический бэкап PostgreSQL с ротацией
# Запускается через cron: 0 3 * * * /path/to/backup.sh
# ==========================================================
set -e

BACKUP_DIR="/opt/promo-dept-backups"
ENV_FILE="/opt/promo-dept/.env"
KEEP_DAYS=14
DATE=$(date +%Y%m%d_%H%M%S)
FILENAME="$BACKUP_DIR/db_$DATE.sql.gz"

# Загружаем переменные окружения
if [ -f "$ENV_FILE" ]; then
    export $(grep -E '^(POSTGRES_|DB_)' "$ENV_FILE" | xargs)
fi

POSTGRES_DB="${POSTGRES_DB:-promo_dept}"
POSTGRES_USER="${POSTGRES_USER:-promo}"

mkdir -p "$BACKUP_DIR"

echo "[$(date)] Starting backup..."

# Дамп через docker exec
docker exec promo_postgres pg_dump \
    -U "$POSTGRES_USER" \
    -d "$POSTGRES_DB" \
    --no-password \
    -F p | gzip > "$FILENAME"

SIZE=$(du -sh "$FILENAME" | cut -f1)
echo "[$(date)] Backup saved: $FILENAME ($SIZE)"

# Ротация — удаляем старше KEEP_DAYS дней
DELETED=$(find "$BACKUP_DIR" -name "db_*.sql.gz" -mtime +"$KEEP_DAYS" -delete -print | wc -l)
if [ "$DELETED" -gt 0 ]; then
    echo "[$(date)] Deleted $DELETED old backups"
fi

# Загружаем на Яндекс.Диск если настроен
if [ -n "$YANDEX_DISK_TOKEN" ]; then
    echo "[$(date)] Uploading to Yandex Disk..."
    python3 -c "
import yadisk, os, sys
disk = yadisk.YaDisk(token='$YANDEX_DISK_TOKEN')
try:
    disk.mkdir('/Promo Dept Backups')
except Exception:
    pass
disk.upload('$FILENAME', f'/Promo Dept Backups/$(basename $FILENAME)', overwrite=True)
print('Uploaded to Yandex Disk')
" 2>/dev/null && echo "[$(date)] Yandex Disk upload done" || echo "[$(date)] Yandex Disk upload skipped"
fi

echo "[$(date)] Backup complete"
