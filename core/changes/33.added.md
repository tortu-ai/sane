**Backups with restic**: an opt-in `backup` service in the production stack
(`COMPOSE_PROFILES=backup`) dumps the database and backs it up with the
uploaded files once a day into a restic repository, prunes old snapshots, and
reports unhealthy when backups stop. `restore` brings a snapshot back into a
scratch database and directory and checks row counts and file checksums; CI
runs it on every change. Uploads now live on a `sane_media` volume. See
`docs/BACKUPS.md`.
