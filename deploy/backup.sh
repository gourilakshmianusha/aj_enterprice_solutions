#!/usr/bin/env bash
# Nightly backup of the database and uploads. Cron (as root):
#   15 2 * * * /opt/ajes-website/deploy/backup.sh >> /var/log/ajes-backup.log 2>&1
set -euo pipefail
DEST=/var/backups/ajes-website
KEEP_DAYS=14
STAMP=$(date +%F_%H%M)
mkdir -p "$DEST"
sudo -u postgres pg_dump -Fc ajes > "$DEST/db_$STAMP.dump"
tar -czf "$DEST/uploads_$STAMP.tar.gz" -C /var/lib/ajes-website uploads
find "$DEST" -type f -mtime +$KEEP_DAYS -delete
echo "$(date) backup ok: $STAMP"
# Restore:  sudo -u postgres pg_restore -c -d ajes db_<stamp>.dump
