#!/usr/bin/env bash
# Резервная копия базы Postgres: сжатый pg_dump + ротация старых копий.
#
#   ./deploy/backup.sh                      # копии в ~/aviabot-backups, хранить 14 дней
#   BACKUP_DIR=/srv/backups KEEP_DAYS=30 ./deploy/backup.sh
#
# Запуск по расписанию (crontab -e), каждый день в 04:00:
#   0 4 * * * /root/aviabot/deploy/backup.sh >> /var/log/aviabot-backup.log 2>&1
set -euo pipefail

cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-$HOME/aviabot-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
timestamp="$(date +%Y%m%d_%H%M%S)"
final="$BACKUP_DIR/aviastan_${timestamp}.sql.gz"
partial="$final.partial"

# Пишем во временный файл: оборванный дамп не должен выглядеть как готовая копия.
trap 'rm -f "$partial"' EXIT

# pipefail гарантирует, что ошибка pg_dump не потеряется за gzip.
docker compose exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$partial"

gzip -t "$partial"                       # архив целый
if [ "$(gzip -dc "$partial" | wc -c)" -lt 200 ]; then
  echo "$(date '+%F %T') ОШИБКА: дамп подозрительно маленький, копия не сохранена" >&2
  exit 1
fi

mv "$partial" "$final"
trap - EXIT

find "$BACKUP_DIR" -name 'aviastan_*.sql.gz' -type f -mtime +"$KEEP_DAYS" -delete

echo "$(date '+%F %T') OK: $final ($(du -h "$final" | cut -f1))"
