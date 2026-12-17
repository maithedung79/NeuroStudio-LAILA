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

for required in "$PYTHON_BIN" "$TOOL_BIN" curl systemd-analyze systemctl bwrap; do
  command -v "$required" >/dev/null || { echo "Missing staging prerequisite: $required" >&2; exit 1; }
done

echo "==> Verify maintenance units and active services"
systemd-analyze verify "$ROOT"/docs/deploy/neurostudio-{ops-check,backup}.{service,timer}
for unit in nginx neurostudio-web neurostudio-broker neurostudio-{ops-check,backup}.timer; do
  systemctl is-active --quiet "$unit" || { echo "Inactive: $unit" >&2; exit 1; }
done

"$PYTHON_BIN" - "$WORKER_SOCKET" <<'PYTHON'
import grp
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys

def check_service(name, account, flag, socket_flag):
    pid = int(subprocess.check_output(["systemctl", "show", "-p", "MainPID", "--value", name]))
    process = Path("/proc") / str(pid)
    uid = pwd.getpwnam(account).pw_uid
    flags = (process / "cmdline").read_bytes().split(b"\0")
    if not uid or process.stat().st_uid != uid or flag.encode() not in flags:
        sys.exit(f"Check {name} identity and {flag}")
    option = socket_flag.encode()
    if option not in flags or flags[flags.index(option) + 1] != os.fsencode(sys.argv[1]):
        sys.exit(f"Unexpected socket for {name}")
    return uid

web = check_service("neurostudio-web", "laila-web", "--production", "--worker-socket")
broker = check_service("neurostudio-broker", "laila-broker", "--require-limits", "--socket")
if web == broker or not Path("/sys/fs/cgroup/cgroup.controllers").is_file():
    sys.exit("Expected separate service UIDs and cgroup v2")
sock = os.lstat(sys.argv[1])
if (
    not stat.S_ISSOCK(sock.st_mode)
    or sock.st_uid != broker
    or sock.st_gid != grp.getgrnam("laila-workers").gr_gid
    or stat.S_IMODE(sock.st_mode) != 0o660
):
    sys.exit("Expected a broker-owned socket with mode 0660")
print("PASS service identities, broker flags, cgroup v2 and socket")
PYTHON

echo "==> Check HTTPS through the proxy"
for endpoint in live ready; do
  response=$(curl -q --proto '=https' --silent --show-error --max-time 5 \
    --write-out '\n%{http_code}' "${WEB_URL%/}/health/$endpoint")
  "$PYTHON_BIN" -c '
import json, sys
body, code = sys.stdin.read().rstrip().rsplit("\n", 1)
if code != "200" or json.loads(body) != {"status": "ok"}:
    sys.exit("Unexpected health response HTTP " + code)
' <<< "$response"
  echo "PASS /health/$endpoint"
done

echo "==> Read-only checks and backup retention preview"
"$TOOL_BIN" check --data-dir "$DATA_DIR" --backup-dir "$BACKUP_DIR" --worker-socket "$WORKER_SOCKET"
"$TOOL_BIN" prune-backups --backup-dir "$BACKUP_DIR" --keep-days 14 --min-keep 3 --dry-run

echo "==> Exercise real ENOSPC on disposable tmpfs"
bwrap --unshare-user --ro-bind / / --tmpfs /run --dev /dev --proc /proc \
  --size 16777216 --tmpfs /mnt --size 1048576 --tmpfs /mnt/small \
  "$PYTHON_BIN" -I "$ROOT/tests/ops/disk_full.py"

echo "==> Synthetic loopback load, broker outage and rollback"
"$PYTHON_BIN" "$ROOT/tests/ops/load_rehearsal.py" --accounts 3 --iterations 2
echo "Record real SMTP delivery separately as described in docs/PRODUCTION.md."
