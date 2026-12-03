#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# Restore test for the standard backup (deploy/backup/, docs/BACKUPS.md).
#
# Builds a throwaway Sane database (alembic upgrade head, then a few groups,
# people and uploaded files written through LocalDiskMediaStore), backs it up
# into a local restic repository in a temp directory, and restores it:
#   - three backups the same day don't leave three snapshots (retention prunes)
#   - the default restore test passes and leaves no scratch database behind
#   - a kept restore has the same rows and byte-identical files
#   - restore refuses the live database and a non-empty directory
#   - the check fails on a snapshot with a wrong row count, a changed dump
#     or a changed uploaded file
# It needs no secrets: the repository password is made up on the spot.
#
# Needs a Postgres server (PGHOST/PGPORT/PGUSER/PGPASSWORD, default
# localhost:5432 postgres/postgres; the user must be able to create
# databases), psql/createdb/dropdb, uv, and either restic + pg_dump on PATH or
# BACKUP_IMAGE naming a built backup image (deploy/docker/Dockerfile.backup),
# which then runs the backup and restore steps, as CI does.
#
#   scripts/backup-test.sh
#   BACKUP_IMAGE=sane-backup:ci scripts/backup-test.sh

set -euo pipefail

core="$(cd "$(dirname "$0")/.." && pwd)"

export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-postgres}" PGPASSWORD="${PGPASSWORD:-postgres}"
export PGDATABASE=sane_backup_test
restored_db=sane_backup_test_restored

work="$(mktemp -d)"
root="$work/backup"      # BACKUP_ROOT: database/ is written here, files/ is the uploads
out="$work/out"          # where a kept restore goes
mkdir -p "$root/files" "$out" "$work/repo"
export RESTIC_PASSWORD="test-$RANDOM-$RANDOM-$RANDOM"

cleanup() {
    dropdb --if-exists "$PGDATABASE" || true
    dropdb --if-exists "$restored_db" || true
    dropdb --if-exists "${PGDATABASE}_restore_check" || true
    rm -rf "$work"
}
trap cleanup EXIT

fail() {
    echo "FAIL: $*" >&2
    exit 1
}
step() { echo; echo "=== $*"; }

# Run the backup image's entrypoint (backup, restore, restic ...).
if [[ -n "${BACKUP_IMAGE:-}" ]]; then
    out_path=/out
    sb() {
        docker run --rm --network host --user "$(id -u):$(id -g)" \
            -v "$root:/backup" -v "$work/repo:/repo" -v "$out:/out" \
            -e RESTIC_REPOSITORY=/repo -e RESTIC_PASSWORD \
            -e RESTIC_CACHE_DIR=/tmp/restic-cache \
            -e PGHOST -e PGPORT -e PGUSER -e PGPASSWORD -e PGDATABASE \
            "$BACKUP_IMAGE" "$@"
    }
else
    out_path="$out"
    sb() {
        BACKUP_ROOT="$root" RESTIC_REPOSITORY="$work/repo" \
            RESTIC_CACHE_DIR="$work/cache" "$core/deploy/backup/entrypoint.sh" "$@"
    }
fi

snapshot_count() {
    sb restic snapshots --json | python3 -c 'import json, sys; print(len(json.load(sys.stdin)))'
}
users_in() { psql -X -q -A -t --dbname="$1" -c 'SELECT count(*) FROM sane.users'; }
file_list() { (cd "$1" && find . -type f -print0 | sort -z | xargs -0 sha256sum); }

step "Make a Sane database with data and uploads"
dropdb --if-exists "$PGDATABASE"
createdb "$PGDATABASE"
export ENV=test DEBUG=false SECRET_KEY="backup-test-$RANDOM-not-a-real-secret-000000000000"
CONNECTIONS_MASTER_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
export CONNECTIONS_MASTER_KEY
export DATABASE_URL="postgresql+asyncpg://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT/$PGDATABASE"
export FILES_DIR="$root/files"
(cd "$core/backend" && uv run alembic upgrade head >/dev/null)

seed() {
    (cd "$core/backend" && uv run python - "$@") <<'PY'
import asyncio
import os
import secrets
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sane_core.auth.models import User
from sane_core.content.models import Media
from sane_core.storage import LocalDiskMediaStore
from sane_core.tenancy.models import Tenant

prefix, people, files = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])


async def main() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    store = LocalDiskMediaStore(os.environ["FILES_DIR"])
    async with async_sessionmaker(engine)() as session:
        session.add(Tenant(slug=f"{prefix}-group"))
        users = [User(email=f"{prefix}-{i}@example.com") for i in range(people)]
        session.add_all(users)
        await session.flush()
        for i in range(files):
            data = secrets.token_bytes(1000 + 997 * i)
            name = f"{prefix} photo {i}.bin"
            storage_id = await store.put(
                data, content_type="application/octet-stream", filename=name
            )
            session.add(
                Media(
                    owner_id=users[i % people].id,
                    filename=name,
                    mime_type="application/octet-stream",
                    size_bytes=len(data),
                    url=storage_id,
                )
            )
        await session.commit()
    await engine.dispose()


asyncio.run(main())
PY
}
seed first 5 8
[[ "$(users_in "$PGDATABASE")" == 5 ]] || fail "seeding did not write 5 users"

step "Back up"
sb backup
[[ "$(snapshot_count)" == 1 ]] || fail "expected 1 snapshot after the first backup"

step "Change the data and back up twice more the same day"
seed second 1 3
sb backup
sb backup
# keep-daily keeps the newest snapshot of each day (restic also keeps the
# oldest one while fewer days than the policy allows have snapshots), so at
# least the middle one goes.
[[ "$(snapshot_count)" -lt 3 ]] || fail "retention did not prune any snapshot"

step "Restore test (scratch database, removed afterwards)"
sb restore
[[ "$(psql -X -q -A -t -c "SELECT count(*) FROM pg_database WHERE datname = '${PGDATABASE}_restore_check'")" == 0 ]] \
    || fail "the scratch database was left behind"

step "Kept restore into a new database and directory"
sb restore --database "$restored_db" --files-dir "$out_path/files" --keep
[[ "$(users_in "$restored_db")" == 6 ]] || fail "the restored database does not have the 6 users"
diff <(file_list "$root/files") <(file_list "$out/files") >/dev/null \
    || fail "restored files differ from the originals"
[[ "$(find "$out/files" -type f | wc -l)" -eq 22 ]] || fail "expected 11 blobs and 11 sidecars"

step "Restore refuses the live database and a non-empty directory"
if sb restore --database "$PGDATABASE" --keep; then
    fail "restore wrote into the live database"
fi
if sb restore --database other_db --files-dir "$out_path/files" --keep; then
    fail "restore wrote into a non-empty directory"
fi
[[ "$(users_in "$PGDATABASE")" == 6 ]] || fail "the live database changed"

step "Restore catches a snapshot that does not match its own records"
# Copy the latest snapshot out, damage one thing at a time, back the damaged
# copy up as the newest snapshot, and expect the restore check to fail on it.
sb restic restore latest --host sane --tag sane --target "$out_path/tamper" >/dev/null
manifest="$(find "$out/tamper" -type f -path '*/database/manifest.txt')"
tamper_root="$(dirname "$(dirname "$manifest")")"
tamper_db="$tamper_root/database"
cp "$tamper_db/row_counts.txt" "$work/row_counts.good"
cp "$tamper_db/database.dump" "$work/database.dump.good"

expect_restore_failure() {
    sb restic backup --host sane --tag sane "$out_path${tamper_root#"$out"}" >/dev/null
    local log
    if log="$(sb restore 2>&1)"; then
        fail "restore passed a snapshot with $1"
    fi
    grep -q "$2" <<<"$log" || { echo "$log" >&2; fail "restore failed for another reason than $1"; }
    echo "caught: $1"
}

sed -i '1s/ [0-9]*$/ 999/' "$tamper_db/row_counts.txt"
expect_restore_failure "a wrong row count" "row counts differ"
cp "$work/row_counts.good" "$tamper_db/row_counts.txt"

printf 'x' >>"$tamper_db/database.dump"
expect_restore_failure "a changed dump" "does not match its checksum"
cp "$work/database.dump.good" "$tamper_db/database.dump"

sample="$(head -n 1 "$tamper_db/file_samples.sha256" | sed 's/^[0-9a-f]*  //')"
printf 'x' >>"$tamper_root/files/$sample"
expect_restore_failure "a changed uploaded file" "do not match their checksums"

echo
echo "[backup-test] All backup and restore checks passed."
