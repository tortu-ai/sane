#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# The backup sidecar's loop: run backup.sh once a day at BACKUP_TIME (UTC,
# HH:MM, default 03:15) and record how it went in BACKUP_STATUS_FILE, which
# the container's health check reads (entrypoint.sh health).
#
#   BACKUP_TIME          default 03:15 (UTC)
#   BACKUP_ON_START      default false; true also runs one backup at start
#   BACKUP_STATUS_FILE   default /tmp/sane-backup.status

set -eu

BACKUP_TIME="${BACKUP_TIME:-03:15}"
BACKUP_ON_START="${BACKUP_ON_START:-false}"
BACKUP_STATUS_FILE="${BACKUP_STATUS_FILE:-/tmp/sane-backup.status}"
here=$(dirname "$0")

log() { printf '%s [schedule] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }

if ! echo "$BACKUP_TIME" | grep -Eq '^([01][0-9]|2[0-3]):[0-5][0-9]$'; then
    log "error: BACKUP_TIME must be HH:MM (UTC), got '$BACKUP_TIME'"
    exit 1
fi

run_backup() {
    if "$here/backup.sh"; then
        echo "ok $(date -u +%s)" >"$BACKUP_STATUS_FILE"
    else
        echo "failed $(date -u +%s)" >"$BACKUP_STATUS_FILE"
        log "BACKUP FAILED; the next try is at the next scheduled time"
    fi
}

# PID 1 in the container: leave promptly on docker stop.
trap 'exit 0' TERM INT

echo "started $(date -u +%s)" >"$BACKUP_STATUS_FILE"
if [ "$BACKUP_ON_START" = "true" ]; then
    run_backup
fi

while :; do
    now=$(date -u +%s)
    next=$(date -u -d "$(date -u +%Y-%m-%d) $BACKUP_TIME" +%s)
    if [ "$next" -le "$now" ]; then
        next=$((next + 86400))
    fi
    log "next backup at $(date -u -d "@$next" +%Y-%m-%dT%H:%M:%SZ)"
    sleep $((next - now)) &
    wait $!
    run_backup
done
