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

echo "restoring $RUN"
( cd "$RUN" && sha256sum -c --quiet SHA256SUMS ) || fail "checksum mismatch: the backup is damaged"
docker compose exec -T db psql -U mailroom -d postgres -qc "DROP DATABASE IF EXISTS $SCRATCH_DB WITH (FORCE)" >/dev/null
docker compose exec -T db psql -U mailroom -d postgres -qc "CREATE DATABASE $SCRATCH_DB" >/dev/null
docker compose exec -T db pg_restore -U mailroom -d "$SCRATCH_DB" --no-owner --exit-on-error < "$RUN/db.dump" \
  || fail "pg_restore reported errors"
mkdir "$WORK/storage"
tar -C "$WORK/storage" -xzf "$RUN/storage.tar.gz"

# shellcheck disable=SC1091
source "$RUN/MANIFEST"
[ "$(psql_scratch 'select count(*) from documents')" = "$documents" ] || fail "document count differs from manifest"
[ "$(psql_scratch 'select count(*) from pages')" = "$pages" ] || fail "page count differs from manifest"
[ "$(psql_scratch 'select version_num from alembic_version')" = "$alembic" ] || fail "schema version differs"

bad=0; checked=0
while IFS='|' read -r path sum; do
  checked=$((checked + 1))
  file="$WORK/storage/$path"
  if [ ! -f "$file" ]; then echo "missing file: $path" >&2; bad=$((bad + 1)); continue; fi
  [ "$(sha256sum "$file" | cut -d' ' -f1)" = "$sum" ] || { echo "hash mismatch: $path" >&2; bad=$((bad + 1)); }
done < <(psql_scratch "select storage_path || '|' || sha256 from pages")
[ "$bad" -eq 0 ] || fail "$bad of $checked page files missing or altered"
echo "OK: $documents documents, $pages pages, $checked page files verified against their recorded SHA-256 ($(basename "$RUN"))"
