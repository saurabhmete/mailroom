#!/usr/bin/env bash
# Back up Mailroom: a database dump plus the stored page files, one folder per run, with checksums.
# Usage: scripts/backup.sh [backup_dir]      (default: $MAILROOM_BACKUP_DIR or ~/mailroom-backups)
# Keeps the newest $MAILROOM_BACKUP_KEEP runs (default 14). Run from anywhere; needs the Compose stack up.
# The backup holds letters in plain text: the folder is created private (700) and must never be committed.
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${1:-${MAILROOM_BACKUP_DIR:-$HOME/mailroom-backups}}"
KEEP="${MAILROOM_BACKUP_KEEP:-14}"
umask 077
mkdir -p "$DEST"; chmod 700 "$DEST"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN="$DEST/.tmp-$STAMP"
mkdir "$RUN"
trap 'rm -rf "$RUN"' ERR

# 1) database: custom format (compressed, restorable table by table), consistent snapshot
docker compose exec -T db pg_dump -U mailroom -d mailroom -Fc > "$RUN/db.dump"
# the dump holds names, amounts and summaries in plain text: encrypt it (AES-256, passphrase file outside the repo).
# The page files in the archive are already encrypted by the app when MAILROOM_STORAGE_KEY is set.
PASS_FILE="${MAILROOM_BACKUP_PASSPHRASE_FILE:-$HOME/.config/mailroom/backup-passphrase}"
if [ ! -s "$PASS_FILE" ]; then
  mkdir -p "$(dirname "$PASS_FILE")"; head -c 32 /dev/urandom | base64 > "$PASS_FILE"; chmod 600 "$PASS_FILE"
  echo "created a new backup passphrase at $PASS_FILE: COPY IT somewhere safe, separately from the backups" >&2
fi
gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-file "$PASS_FILE" \
    --symmetric --cipher-algo AES256 -o "$RUN/db.dump.gpg" "$RUN/db.dump"
rm "$RUN/db.dump"
# 2) page files: streamed out of the api container's volume
docker compose exec -T api tar -C /data/storage -cf - . | gzip > "$RUN/storage.tar.gz"
# 3) checksums and a small manifest, so a damaged or partial copy is detected later
( cd "$RUN" && sha256sum db.dump.gpg storage.tar.gz > SHA256SUMS )
{
  echo "created_utc=$STAMP"
  echo "alembic=$(docker compose exec -T db psql -U mailroom -d mailroom -Atc 'select version_num from alembic_version')"
  echo "documents=$(docker compose exec -T db psql -U mailroom -d mailroom -Atc 'select count(*) from documents')"
  echo "pages=$(docker compose exec -T db psql -U mailroom -d mailroom -Atc 'select count(*) from pages')"
} > "$RUN/MANIFEST"

# a dump that pg_restore cannot even list is useless: check now, not on the day it is needed
gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$PASS_FILE" -d "$RUN/db.dump.gpg" \
  | docker compose exec -T db pg_restore -l > /dev/null
gzip -t "$RUN/storage.tar.gz"

mv "$RUN" "$DEST/$STAMP"
trap - ERR
# retention: delete the oldest finished runs beyond $KEEP
ls -1d "$DEST"/2* 2>/dev/null | sort | head -n -"$KEEP" | xargs -r rm -rf
echo "backup written: $DEST/$STAMP ($(du -sh "$DEST/$STAMP" | cut -f1))"
