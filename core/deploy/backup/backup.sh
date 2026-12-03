#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# One backup run: the app's Postgres database (pg_dump, custom format) and its
# uploaded files go into a restic repository, then old snapshots are pruned.
# See core/docs/BACKUPS.md.
#
# Layout inside every snapshot (all under BACKUP_ROOT, default /backup):
#   database/database.dump   pg_dump --format=custom of PGDATABASE
#   database/row_counts.txt  "<schema>.<table> <rows>" for every table,
#                            counted in the same snapshot pg_dump read
#   database/file_samples.sha256  sha256 of a few random uploaded files
#   database/manifest.txt    dump checksum, file count, versions
#   files/                   the uploads directory (MEDIA_STORE_DIR)
#
# Environment:
#   RESTIC_REPOSITORY, RESTIC_PASSWORD (or RESTIC_PASSWORD_FILE)   required
#   plus whatever the repository backend needs (AWS_ACCESS_KEY_ID, ...)
#   PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE                 libpq
#   BACKUP_ROOT          default /backup (files expected at $BACKUP_ROOT/files)
#   BACKUP_HOST          default sane (snapshot host name; containers change theirs)
#   BACKUP_TAG           default sane
#   BACKUP_KEEP_DAILY    default 7
#   BACKUP_KEEP_WEEKLY   default 4
#   BACKUP_KEEP_MONTHLY  default 6
#   BACKUP_SAMPLE_FILES  default 5 (files whose checksums the restore test checks)
#   BACKUP_CHECK         default true (restic check after pruning, metadata only)
#
# POSIX sh: it runs on the Alpine (busybox) backup image and on GNU systems.

set -eu

BACKUP_ROOT="${BACKUP_ROOT:-/backup}"
BACKUP_HOST="${BACKUP_HOST:-sane}"
BACKUP_TAG="${BACKUP_TAG:-sane}"
BACKUP_KEEP_DAILY="${BACKUP_KEEP_DAILY:-7}"
BACKUP_KEEP_WEEKLY="${BACKUP_KEEP_WEEKLY:-4}"
BACKUP_KEEP_MONTHLY="${BACKUP_KEEP_MONTHLY:-6}"
BACKUP_SAMPLE_FILES="${BACKUP_SAMPLE_FILES:-5}"
BACKUP_CHECK="${BACKUP_CHECK:-true}"

log() { printf '%s [backup] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
die() {
    log "error: $*"
    exit 1
}

[ -n "${RESTIC_REPOSITORY:-}" ] || die "RESTIC_REPOSITORY is not set (see core/docs/BACKUPS.md)"
[ -n "${RESTIC_PASSWORD:-}${RESTIC_PASSWORD_FILE:-}" ] || die "RESTIC_PASSWORD is not set"
[ -n "${PGDATABASE:-}" ] || die "PGDATABASE is not set"

db_dir="$BACKUP_ROOT/database"
files_dir="$BACKUP_ROOT/files"
dump="$db_dir/database.dump"

if [ ! -d "$files_dir" ]; then
    log "warning: no uploads directory at $files_dir; backing up the database only"
    mkdir -p "$files_dir"
fi

# 1. The repository. "cat config" fails on a missing repository; init then
# fails loudly on anything else (wrong password, unreachable bucket).
if ! restic cat config >/dev/null 2>&1; then
    log "no restic repository found; initialising one"
    restic init
fi
# Drop locks left by a run that died (only stale ones are removed).
restic unlock

# 2. The database: dump and row counts read the same snapshot, so the restore
# test can expect exactly these counts.
rm -rf "$db_dir"
mkdir -p "$db_dir"
log "dumping database $PGDATABASE"
psql -X -q -A -t -F ' ' -v ON_ERROR_STOP=1 \
    -v dump="$dump" -v counts="$db_dir/row_counts.txt" <<'SQL'
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT pg_export_snapshot() AS snapshot \gset
\setenv SANE_BACKUP_SNAPSHOT :snapshot
\setenv SANE_BACKUP_DUMP :dump
\! pg_dump --format=custom --snapshot="$SANE_BACKUP_SNAPSHOT" --file="$SANE_BACKUP_DUMP" && touch "$SANE_BACKUP_DUMP.ok"
\o :counts
SELECT format('SELECT %L, count(*) FROM %I.%I',
              table_schema || '.' || table_name, table_schema, table_name)
  FROM information_schema.tables
 WHERE table_type = 'BASE TABLE'
   AND table_schema NOT IN ('pg_catalog', 'information_schema')
 ORDER BY table_schema, table_name
\gexec
\o
COMMIT;
SQL
[ -f "$dump.ok" ] || die "pg_dump failed"
rm -f "$dump.ok"
pg_restore --list "$dump" >/dev/null || die "the dump does not read back"

# 3. The uploads: a file count and the checksums of a few random files.
files_count=$(cd "$files_dir" && find . -type f | wc -l | tr -d ' ')
(
    cd "$files_dir"
    find . -type f | shuf -n "$BACKUP_SAMPLE_FILES" | while IFS= read -r f; do
        sha256sum "$f"
    done
) >"$db_dir/file_samples.sha256"

{
    echo "format=1"
    echo "created_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "database=$PGDATABASE"
    echo "dump_sha256=$(sha256sum "$dump" | cut -d ' ' -f 1)"
    echo "files_count=$files_count"
    echo "pg_dump=$(pg_dump --version)"
    echo "restic=$(restic version)"
} >"$db_dir/manifest.txt"

# 4. Into the repository, then retention.
log "backing up $BACKUP_ROOT ($files_count uploaded files)"
restic backup --host "$BACKUP_HOST" --tag "$BACKUP_TAG" "$BACKUP_ROOT"

log "pruning: keep $BACKUP_KEEP_DAILY daily, $BACKUP_KEEP_WEEKLY weekly, $BACKUP_KEEP_MONTHLY monthly"
restic forget --host "$BACKUP_HOST" --tag "$BACKUP_TAG" --group-by host,tags \
    --keep-daily "$BACKUP_KEEP_DAILY" \
    --keep-weekly "$BACKUP_KEEP_WEEKLY" \
    --keep-monthly "$BACKUP_KEEP_MONTHLY" \
    --prune

if [ "$BACKUP_CHECK" = "true" ]; then
    log "checking the repository"
    restic check
fi

rm -rf "$db_dir"
log "backup done"
