#!/usr/bin/env bash
set -euo pipefail

# Non-destructive Linux staging verification checklist (#110).
# Run from the repository root against an installed staging service or pass paths explicitly.
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${NEUROSTUDIO_STAGING_PYTHON:-/opt/laila/venv/bin/python}"
TOOL_BIN="${NEUROSTUDIO_STAGING_MAINTENANCE:-/opt/laila/venv/bin/neurostudio-maintenance}"
DATA_DIR="${NEUROSTUDIO_STAGING_DATA_DIR:-/var/lib/neurostudio}"
BACKUP_DIR="${NEUROSTUDIO_STAGING_BACKUP_DIR:-/var/backups/neurostudio}"
WORKER_SOCKET="${NEUROSTUDIO_STAGING_WORKER_SOCKET:-/run/laila-worker/worker.sock}"
WEB_URL="${NEUROSTUDIO_STAGING_URL:-https://127.0.0.1:8443}"

for required in "$PYTHON_BIN" "$TOOL_BIN" curl systemd-analyze; do
  command -v "$required" >/dev/null || { echo "Missing staging prerequisite: $required" >&2; exit 1; }
done

echo "==> 1. Verifying systemd unit definitions"
if command -v systemd-analyze >/dev/null 2>&1; then
  for unit in \
    docs/deploy/neurostudio-web.service \
    docs/deploy/neurostudio-broker.service \
    docs/deploy/neurostudio-ops-check.service \
    docs/deploy/neurostudio-ops-check.timer \
    docs/deploy/neurostudio-backup.service \
    docs/deploy/neurostudio-backup.timer; do
    systemd-analyze verify "$ROOT/$unit"
  done
else
  echo "SKIP: systemd-analyze not installed"
fi

echo "==> 2. Checking web health endpoints (without auth credentials)"
if command -v curl >/dev/null 2>&1; then
  curl --fail --silent --show-error --max-time 5 "$WEB_URL/health/live" >/dev/null
  curl --fail --silent --show-error --max-time 5 "$WEB_URL/health/ready" >/dev/null
  echo "PASS: /health/live and /health/ready responded 200"
fi

echo "==> 3. Running read-only operational check & dry-run backup retention check"
if [[ -x "$TOOL_BIN" ]]; then
  "$TOOL_BIN" check --data-dir "$DATA_DIR" --backup-dir "$BACKUP_DIR" --worker-socket "$WORKER_SOCKET"
  "$TOOL_BIN" prune-backups --backup-dir "$BACKUP_DIR" --keep-days 14 --min-keep 3 --dry-run
fi

echo "==> 4. Running disposable multi-account + broker fault-injection rehearsal"
if [[ -x "$PYTHON_BIN" ]]; then
  "$PYTHON_BIN" "$ROOT/tests/ops/load_rehearsal.py" --accounts 3 --iterations 2
fi
