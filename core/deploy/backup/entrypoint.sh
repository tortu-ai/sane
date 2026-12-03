#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# Entrypoint of the backup image (deploy/docker/Dockerfile.backup).
#
#   schedule          the default: back up once a day (schedule.sh)
#   backup            one backup now (backup.sh)
#   restore [ARGS]    restore and check a snapshot (restore.sh --help)
#   health            exit 0 while the last scheduled backup is recent and OK
#   restic [ARGS]     run restic itself, e.g. "restic snapshots"
#   anything else     run as a command

set -eu

here=$(dirname "$0")

health() {
    file="${BACKUP_STATUS_FILE:-/tmp/sane-backup.status}"
    max=$((${BACKUP_MAX_AGE_HOURS:-26} * 3600))
    [ -f "$file" ] || exit 1
    read -r state since <"$file"
    age=$(($(date -u +%s) - since))
    case "$state" in
    ok | started) [ "$age" -le "$max" ] ;;
    *) exit 1 ;;
    esac
}

cmd="${1:-schedule}"
[ $# -eq 0 ] || shift
case "$cmd" in
schedule) exec "$here/schedule.sh" ;;
backup) exec "$here/backup.sh" ;;
restore) exec "$here/restore.sh" "$@" ;;
health) health ;;
restic) exec restic "$@" ;;
*) exec "$cmd" "$@" ;;
esac
