#!/usr/bin/env bash
# Prove a backup works: restore it into a THROWAWAY database and folder, then check the data.
# Usage: scripts/restore_test.sh [backup_run_dir]     (default: the newest run in the backup folder)
# Never touches the live database or storage. Checks: checksums, restore succeeds, row counts match the manifest,
# and every page file referenced in the restored database exists in the archive with the recorded SHA-256.
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${MAILROOM_BACKUP_DIR:-$HOME/mailroom-backups}"
RUN="${1:-$(ls -1d "$DEST"/2* | sort | tail -n 1)}"
SCRATCH_DB="mailroom_restore_test"
WORK="$(mktemp -d)"
cleanup() {
  docker compose exec -T db psql -U mailroom -d postgres -qc "DROP DATABASE IF EXISTS $SCRATCH_DB WITH (FORCE)" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT
fail() { echo "RESTORE TEST FAILED: $*" >&2; exit 1; }
psql_scratch() { docker compose exec -T db psql -U mailroom -d "$SCRATCH_DB" -Atc "$1"; }

PASS_FILE="${MAILROOM_BACKUP_PASSPHRASE_FILE:-$HOME/.config/mailroom/backup-passphrase}"
DUMP="$WORK/db.dump"
echo "restoring $RUN"
( cd "$RUN" && sha256sum -c --quiet SHA256SUMS ) || fail "checksum mismatch: the backup is damaged"
gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$PASS_FILE" -o "$DUMP" -d "$RUN/db.dump.gpg" \
  || fail "cannot decrypt the dump (wrong or missing passphrase file $PASS_FILE)"
docker compose exec -T db psql -U mailroom -d postgres -qc "DROP DATABASE IF EXISTS $SCRATCH_DB WITH (FORCE)" >/dev/null
docker compose exec -T db psql -U mailroom -d postgres -qc "CREATE DATABASE $SCRATCH_DB" >/dev/null
docker compose exec -T db pg_restore -U mailroom -d "$SCRATCH_DB" --no-owner --exit-on-error < "$DUMP" \
  || fail "pg_restore reported errors"
mkdir "$WORK/storage"
tar -C "$WORK/storage" -xzf "$RUN/storage.tar.gz"

# shellcheck disable=SC1091
source "$RUN/MANIFEST"
[ "$(psql_scratch 'select count(*) from documents')" = "$documents" ] || fail "document count differs from manifest"
[ "$(psql_scratch 'select count(*) from pages')" = "$pages" ] || fail "page count differs from manifest"
[ "$(psql_scratch 'select version_num from alembic_version')" = "$alembic" ] || fail "schema version differs"

# every page the restored database lists must exist in the archive, decrypt with the storage key, and match its SHA-256.
# The check runs inside a one-off api container (it has the code and the key), pointed at the scratch database.
docker compose run --rm --no-deps -T -e MAILROOM_DB_NAME="$SCRATCH_DB" -v "$WORK/storage:/restore:ro" api \
  python -m mailroom verify-storage /restore || fail "page files missing, unreadable or altered"
echo "OK: $documents documents, $pages pages restored and verified ($(basename "$RUN"))"
