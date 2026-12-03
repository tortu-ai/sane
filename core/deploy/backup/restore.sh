#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# Restore a snapshot made by backup.sh and check it. See core/docs/BACKUPS.md.
#
#   restore.sh [--snapshot ID] [--database NAME] [--files-dir DIR] [--keep]
#
# By default this is the restore test: the latest snapshot goes into a scratch
# database (<PGDATABASE>_restore_check, dropped and made again) and a scratch
# directory, it is checked, and both are removed again.
#
# The check: the dump's checksum matches the manifest, pg_restore loads it
# with no error, every table has the row count recorded at backup time, the
# uploads hold the recorded number of files, and the sampled files' checksums
# match.
#
# For a real recovery, name a new database and an empty directory and pass
# --keep; the script never writes into the live database (PGDATABASE), an
# existing database, or a directory that has files in it.
#
# Environment: the same RESTIC_* and PG* variables as backup.sh, plus
# BACKUP_HOST and BACKUP_TAG (default sane) to pick "latest".

set -eu

BACKUP_HOST="${BACKUP_HOST:-sane}"
BACKUP_TAG="${BACKUP_TAG:-sane}"

log() { printf '%s [restore] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
die() {
    log "error: $*"
    exit 1
}
usage() {
    echo "usage: restore.sh [--snapshot ID] [--database NAME] [--files-dir DIR] [--keep]" >&2
    exit 2
}

snapshot=latest
target_db=""
files_dir=""
keep=false
while [ $# -gt 0 ]; do
    case "$1" in
    --snapshot) [ $# -ge 2 ] || usage; snapshot=$2; shift 2 ;;
    --database) [ $# -ge 2 ] || usage; target_db=$2; shift 2 ;;
    --files-dir) [ $# -ge 2 ] || usage; files_dir=$2; shift 2 ;;
    --keep) keep=true; shift ;;
    -h | --help) usage ;;
    *) log "unknown argument: $1"; usage ;;
    esac
done

[ -n "${RESTIC_REPOSITORY:-}" ] || die "RESTIC_REPOSITORY is not set (see core/docs/BACKUPS.md)"
[ -n "${RESTIC_PASSWORD:-}${RESTIC_PASSWORD_FILE:-}" ] || die "RESTIC_PASSWORD is not set"
[ -n "${PGDATABASE:-}" ] || die "PGDATABASE is not set (the live database, never written to)"

scratch_db="${PGDATABASE}_restore_check"
[ -n "$target_db" ] || target_db=$scratch_db
[ "$target_db" != "$PGDATABASE" ] || die "refusing to restore into the live database $PGDATABASE"

work=$(mktemp -d)
made_db=false
made_files_dir=false
cleanup() {
    status=$?
    rm -rf "$work"
    # Remove what this run made, unless it succeeded with --keep.
    if [ "$keep" = "false" ] || [ "$status" -ne 0 ]; then
        if [ "$made_db" = "true" ]; then dropdb --if-exists "$target_db" || true; fi
        if [ "$made_files_dir" = "true" ]; then rm -rf "$files_dir"; fi
    fi
}
trap cleanup EXIT
trap 'exit 1' INT TERM

if [ -n "$files_dir" ] && [ -d "$files_dir" ] && [ -n "$(ls -A "$files_dir")" ]; then
    die "$files_dir is not empty; name an empty or new directory"
fi

db_exists() {
    [ "$(psql -X -q -A -t -v name="$1" <<'SQL'
SELECT count(*) FROM pg_database WHERE datname = :'name';
SQL
)" = "1" ]
}

# Row counts of every table, in backup.sh's format.
row_counts() {
    psql -X -q -A -t -F ' ' -v ON_ERROR_STOP=1 --dbname="$1" <<'SQL'
SELECT format('SELECT %L, count(*) FROM %I.%I',
              table_schema || '.' || table_name, table_schema, table_name)
  FROM information_schema.tables
 WHERE table_type = 'BASE TABLE'
   AND table_schema NOT IN ('pg_catalog', 'information_schema')
 ORDER BY table_schema, table_name
\gexec
SQL
}

manifest_value() { sed -n "s/^$1=//p" "$manifest" | head -n 1; }

# 1. Fetch the snapshot.
log "restoring snapshot $snapshot from the repository"
restic restore "$snapshot" --host "$BACKUP_HOST" --tag "$BACKUP_TAG" --target "$work/snapshot"
manifest=$(find "$work/snapshot" -type f -path '*/database/manifest.txt' | head -n 1)
[ -n "$manifest" ] || die "snapshot $snapshot has no database/manifest.txt; was it made by backup.sh?"
db_dir=$(dirname "$manifest")
root=$(dirname "$db_dir")
log "snapshot taken $(manifest_value created_at) of database $(manifest_value database)"

dump="$db_dir/database.dump"
[ "$(sha256sum "$dump" | cut -d ' ' -f 1)" = "$(manifest_value dump_sha256)" ] \
    || die "database.dump does not match its checksum"

# 2. The database.
if [ -z "$files_dir" ]; then
    files_dir=$(mktemp -d)
else
    mkdir -p "$files_dir"
fi
made_files_dir=true
if db_exists "$target_db"; then
    [ "$target_db" = "$scratch_db" ] || die "database $target_db already exists; name a new one"
    dropdb "$target_db"
fi
createdb "$target_db"
made_db=true
log "loading the dump into database $target_db"
pg_restore --no-owner --no-privileges --exit-on-error --dbname="$target_db" "$dump"

row_counts "$target_db" >"$work/row_counts.restored"
if ! diff "$db_dir/row_counts.txt" "$work/row_counts.restored" >"$work/row_counts.diff"; then
    cat "$work/row_counts.diff" >&2
    die "row counts differ from the backup's (< backup, > restored)"
fi
log "row counts match for $(wc -l <"$work/row_counts.restored" | tr -d ' ') tables"

# 3. The uploads.
if [ -d "$root/files" ]; then
    cp -a "$root/files/." "$files_dir/"
fi

files_count=$(cd "$files_dir" && find . -type f | wc -l | tr -d ' ')
[ "$files_count" = "$(manifest_value files_count)" ] \
    || die "found $files_count uploaded files, the backup recorded $(manifest_value files_count)"
if [ -s "$db_dir/file_samples.sha256" ]; then
    (cd "$files_dir" && sha256sum -c "$db_dir/file_samples.sha256") >"$work/samples.log" 2>&1 || {
        cat "$work/samples.log" >&2
        die "sampled uploaded files do not match their checksums"
    }
fi
log "uploads match: $files_count files, $(wc -l <"$db_dir/file_samples.sha256" | tr -d ' ') checksums checked"

if [ "$keep" = "true" ]; then
    log "restore OK; kept database $target_db and files in $files_dir"
else
    log "restore OK; removing the scratch database and files"
fi
