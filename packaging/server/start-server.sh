#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -f "$root/venv/laila-server-ready" ]]; then
  printf 'Run bash install.sh first.\n' >&2
  exit 1
fi
# Each release has an independent runtime; data lives outside that runtime.
export NEUROSTUDIO_ENGINE_PYTHON="$root/venv/bin/python"
exec "$root/venv/bin/python" -I -m neurostudio.editions server "$@"
