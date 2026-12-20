#!/usr/bin/env bash
set -u
ROOT="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || exit 1
mkdir -p -- "$ROOT/Reports" || { echo 'Extract into a writable local directory.' >&2; exit 1; }
# flock is supplied by util-linux on supported Ubuntu installations.
exec 9>"$ROOT/.acceptance.lock"
flock -n 9 || { echo 'This kit is already running.' >&2; exit 1; }
failure() {
    printf '%s\n' "$1" > "$ROOT/Reports/launcher-error.txt"
    printf '%s\n' '{"schema":1,"status":"NOT_TESTED","stage":"launcher","message":"See launcher-error.txt"}' > "$ROOT/Reports/launcher-error.json"
    echo "$1" >&2
    rm -f -- "$ROOT/.acceptance.lock"
    exit 1
}
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || failure 'Requires Ubuntu/Linux x86_64, not ARM or macOS.'
echo 'LAILA Local: verifying the complete offline kit ...'
(cd -- "$ROOT" && sha256sum --check --status SHA256SUMS) || failure 'Damaged/missing files. Extract the complete ZIP again.'
chmod u+x -- "$ROOT/python/bin/python3" "$ROOT/python/bin/python3.12" || failure 'Cannot enable portable Python. Use a writable executable filesystem.'
unset LD_PRELOAD LD_LIBRARY_PATH
rm -f -- "$ROOT/Reports/.pending-launcher-report.json" || failure 'Cannot clear the previous launcher handoff.'
"$ROOT/python/bin/python3" -I -B -X utf8 -u "$ROOT/bootstrap.py" "$@"
code=$?
if [[ "$code" == 126 || "$code" == 127 ]]; then
    failure 'Portable Python cannot run. Use Ubuntu 22.04/24.04 x86_64 and a local filesystem without noexec.'
fi
# Linux permits unlinking the running interpreter. Windows does this after Python exits in PowerShell.
"$ROOT/python/bin/python3" -I -B -X utf8 "$ROOT/cleanup.py" || code=1
rm -f -- "$ROOT/.acceptance.lock"
echo "SEND THE ZIP IN: $ROOT/Reports"
exit "$code"
