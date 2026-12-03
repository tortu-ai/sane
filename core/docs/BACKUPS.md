# Backups

Every Sane install that runs the production stack (`docker-compose.prod.yml`)
can back itself up with [restic](https://restic.net) (BSD-2-Clause). A small
sidecar, the `backup` service, runs once a day:

1. `pg_dump --format=custom` of the app's database, plus the row count of
   every table, both read from the same database snapshot;
2. the checksums of a few random uploaded files and a file count;
3. `restic backup` of the dump and the uploads directory, encrypted, into
   the repository you name;
4. `restic forget --prune` with your retention, then `restic check`.

A restore script brings a snapshot back into a scratch database and
directory and checks it against what the backup recorded. CI runs the same
backup and restore on every pull request that touches `core/`.

## What is and isn't covered

Covered:

- **The database**: every schema and table in `POSTGRES_DB` (Sane's tables
  and the app's), as one consistent `pg_dump`.
- **Uploaded files**: everything under the uploads directory
  (`MEDIA_STORE_DIR`, the `sane_media` volume mounted at `/app/data/media` in
  the backend). Decision 10 in [DATA_MODEL.md](DATA_MODEL.md): files live
  outside the database, and the tables keep only a reference, so the two are
  backed up together, in the same snapshot.

Not covered; keep these yourself, on other media:

- **`.env`, and every secret in it.** In particular `CONNECTIONS_MASTER_KEY`
  (without it, stored Connection credentials can't be decrypted),
  `MEDIA_STORE_KEY` if you use `encrypted_file` uploads, and
  `RESTIC_PASSWORD` itself: **without it no backup can be read.** Keep a copy
  in a password manager, away from the server and the repository.
- `keys/sane_sso.pem` (the SSO signing key) and the TLS certificates (certbot
  issues them again).
- Uploads kept anywhere but `MEDIA_STORE_DIR` (the `object_store` media
  backend is not wired yet).
- Development installs (`docker-compose.yml`, SQLite): there is nothing to
  back up there that matters.
- Container logs and the restic cache.

The dump and the uploads in one snapshot are close in time but not one
atomic moment: a file uploaded while the backup runs can be in the snapshot
without its row, or the other way round. Backups run at a quiet hour for this
reason.

## Set it up

1. **Make a repository somewhere off the server.** Any restic backend works;
   an S3-compatible bucket (AWS S3, DigitalOcean Spaces, Backblaze B2, MinIO)
   is the usual choice. Make a bucket and a key that can read and write only
   that bucket.
2. **Fill in `.env`** (names only are in `.env.example`; with
   `SECRETS_PROVIDER=1password` they're fetched like every other secret):

   ```dotenv
   COMPOSE_PROFILES=backup
   RESTIC_REPOSITORY=s3:https://<region>.digitaloceanspaces.com/<bucket>/sane
   RESTIC_PASSWORD=<a long random password: openssl rand -base64 32>
   AWS_ACCESS_KEY_ID=<bucket key id>
   AWS_SECRET_ACCESS_KEY=<bucket key secret>
   ```

   Another backend needs its own variables (`B2_ACCOUNT_ID`, an SFTP host,
   a rest-server URL): see restic's
   [repository docs](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html)
   and add the variable names to the `backup` service's `environment` list.
3. **Start it** with the rest of the stack:

   ```bash
   scripts/with-secrets.sh docker compose -f docker-compose.prod.yml up -d --build
   ```

   `COMPOSE_PROFILES=backup` turns the `backup` service on; without it the
   service doesn't start. The first run makes the repository (`restic init`)
   if there isn't one.
4. **Take one backup now and run the restore test** (below) to see it work.

### Settings

All optional; the defaults are in `.env.example`.

| Variable | Default | What it does |
|---|---|---|
| `BACKUP_TIME` | `03:15` | Daily backup time, HH:MM in UTC |
| `BACKUP_ON_START` | `false` | Also back up when the sidecar starts |
| `BACKUP_KEEP_DAILY` | `7` | Daily snapshots kept |
| `BACKUP_KEEP_WEEKLY` | `4` | Weekly snapshots kept |
| `BACKUP_KEEP_MONTHLY` | `6` | Monthly snapshots kept |
| `BACKUP_SAMPLE_FILES` | `5` | Uploaded files whose checksums each backup records |
| `BACKUP_CHECK` | `true` | `restic check` (metadata only) after each backup |
| `BACKUP_MAX_AGE_HOURS` | `26` | The sidecar turns unhealthy when the last good backup is older |

The sidecar's Docker health check fails when the last backup failed or is
older than `BACKUP_MAX_AGE_HOURS`, so `docker compose ps` shows
`unhealthy`. Its log (`docker compose -f docker-compose.prod.yml logs backup`)
says why.

## Run it by hand

From `core/`, with the profile on:

```bash
# One backup now
scripts/with-secrets.sh docker compose -f docker-compose.prod.yml run --rm backup backup

# List snapshots; any restic command works the same way
scripts/with-secrets.sh docker compose -f docker-compose.prod.yml run --rm backup restic snapshots
scripts/with-secrets.sh docker compose -f docker-compose.prod.yml run --rm backup restic stats latest

# Read every byte of a tenth of the repository (slow; run it now and then)
scripts/with-secrets.sh docker compose -f docker-compose.prod.yml run --rm backup restic check --read-data-subset=10%
```

## Restore test

```bash
scripts/with-secrets.sh docker compose -f docker-compose.prod.yml run --rm backup restore
```

This restores the latest snapshot into a scratch database
(`<POSTGRES_DB>_restore_check`, on the same Postgres server) and a scratch
directory inside the container, checks it, and removes both again. It fails
unless:

- the dump's checksum matches the one recorded at backup time;
- `pg_restore` loads it with no error;
- every table has exactly the row count recorded at backup time;
- the uploads hold the recorded number of files, and the sampled files'
  checksums match.

`--snapshot <id>` tests an older snapshot. Run the test after setting up and
then every month or so; the restore needs disk space for one full copy of the
database and the uploads.

## Recover

The restore script never writes into the live database, an existing
database or a directory that has files in it. To recover, restore into new
ones, then swap them in:

```bash
cd /opt/sane/core
compose="scripts/with-secrets.sh docker compose -f docker-compose.prod.yml"

# 1. Stop the app, so nothing writes while you swap.
$compose stop backend frontend backup

# 2. Restore the snapshot into a new database and a new directory and keep
#    them (--keep). Pick a snapshot with "restic snapshots"; default latest.
#    --no-deps: don't start the backend again.
$compose run --rm --no-deps -v sane_media_restored:/restore backup \
  restore --database sane_restored --files-dir /restore/media --keep

# 3. Swap the database: keep the old one under another name.
$compose exec postgres psql -U sane -d postgres \
  -c 'ALTER DATABASE sane RENAME TO sane_old' \
  -c 'ALTER DATABASE sane_restored RENAME TO sane'

# 4. Swap the uploads: empty the live volume and copy the restored files in.
docker run --rm -v sane_media:/live -v sane_media_restored:/restore \
  alpine:3.20 sh -c 'rm -rf /live/* /live/.[!.]* 2>/dev/null; cp -a /restore/media/. /live/'

# 5. Start again, check the app, then drop sane_old and sane_media_restored.
$compose up -d
```

Use your `POSTGRES_USER` and `POSTGRES_DB` in place of `sane` if you changed
them. A restored database keeps the schema version it was dumped with; the
backend runs `alembic upgrade head` when it starts. To roll back to an older
release, check out that release before step 5 (see `DEPLOY.md`, Rollback).

The dump is a plain `pg_dump` custom-format file, so you can also restore it
without these scripts: `restic restore latest --target /tmp/r` and then
`pg_restore` the `backup/database/database.dump` inside it.

## How it is built

| Path | What |
|---|---|
| `deploy/docker/Dockerfile.backup` | `postgres:16-alpine` (so `pg_dump` matches the server) plus the `restic` binary from the official `restic/restic:0.19.1` image |
| `deploy/backup/backup.sh` | one backup run |
| `deploy/backup/restore.sh` | restore and check (`--help`) |
| `deploy/backup/schedule.sh` | the daily loop; writes the status the health check reads |
| `deploy/backup/entrypoint.sh` | `schedule`, `backup`, `restore`, `health`, `restic` |
| `scripts/backup-test.sh` | the CI restore test; runs locally too |

The image runs as uid 1000, the backend's `sane` user, so it can read
uploads the backend wrote with mode 0600, and a restore writes files the
backend can read. Each snapshot holds `backup/database/` (the dump,
`row_counts.txt`, `file_samples.sha256`, `manifest.txt`) and
`backup/files/` (the uploads). Snapshots carry the host name `sane` and the
tag `sane`, which retention groups by.

The scripts are POSIX `sh` (the image's shell is busybox) and pass
ShellCheck, which CI runs.

### Run the restore test locally

```bash
# Needs a Postgres server you can create databases on, psql/createdb/dropdb,
# uv, and restic + pg_dump on PATH:
PGHOST=localhost PGUSER=postgres PGPASSWORD=postgres core/scripts/backup-test.sh

# Or, with Docker, run the backup and restore steps in the image, as CI does:
docker build -f core/deploy/docker/Dockerfile.backup -t sane-backup:dev core
BACKUP_IMAGE=sane-backup:dev core/scripts/backup-test.sh
```

It makes a throwaway Sane database (migrations, a few groups, people and
uploaded files), backs it up into a local repository in a temp directory
with a made-up password, and checks that retention prunes, the restore test
passes, a kept restore matches row for row and byte for byte, restore
refuses the live database and a non-empty directory, and the check fails on
a snapshot with a wrong row count, a changed dump or a changed file.
