#!/usr/bin/env bash
# Run with: bash Run-NVIDIA-Test.sh [--work-dir /another/drive/laila-gpu]
set -u
ROOT="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || exit 1

launcher_error() {
    local reason="$1" code="${2:-1}" reports="$ROOT/Reports"
    printf '\nNOT_TESTED: %s\n' "$reason" >&2
    if ! mkdir -p -- "$reports" 2>/dev/null; then
        reports="${TMPDIR:-/tmp}/LAILA-Reports"
        mkdir -p -- "$reports" 2>/dev/null || exit "$code"
    fi
    printf '%s\n' "$reason" > "$reports/launcher-error.txt"
    local failure="$reports/launcher-$(date -u +%Y%m%d-%H%M%S)-$$"
    mkdir -p -- "$failure" || exit "$code"
    cp -- "$reports/launcher-error.txt" "$failure/launcher-error.txt"
    printf '%s\n' '{"schema":1,"status":"NOT_TESTED","stage":"launcher","message":"Portable launcher failed; see launcher-error.txt"}' > "$failure/report.json"
    printf '%s\n' '<!doctype html><meta charset="utf-8"><h1>LAILA NVIDIA: NOT_TESTED</h1><p>See launcher-error.txt for the error and recovery instructions.</p>' > "$failure/report.html"
    if command -v zip >/dev/null 2>&1; then
        (cd -- "$failure" && zip -q "$failure.zip" launcher-error.txt report.json report.html) || true
    fi
    printf 'REPORT: %s\n' "$failure" >&2
    exit "$code"
}

[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || launcher_error 'This bundle requires Linux x86_64; ARM/Jetson and macOS need another runtime.'
command -v sha256sum >/dev/null 2>&1 || launcher_error 'sha256sum is missing. Install your distribution coreutils package, then retry.'
printf 'LAILA NVIDIA test: verifying portable files ...\n'
(cd -- "$ROOT" && sha256sum --check --status SHA256SUMS) || launcher_error 'Damaged/missing bundle files. Extract the COMPLETE original ZIP again.'
# GitHub artifacts and some ZIP tools discard executable bits. Restore only our
# verified portable executables; never chmod the user system or other projects.
chmod u+x -- "$ROOT/python/bin/python3" "$ROOT/python/bin/python3.12" "$ROOT/tools/uv" || launcher_error 'Cannot set execute permission. Extract onto a writable local Linux filesystem.'
unset LD_PRELOAD LD_LIBRARY_PATH
"$ROOT/python/bin/python3" -I -B -X utf8 -u "$ROOT/bootstrap.py" "$@"
code=$?
if [[ "$code" == 126 || "$code" == 127 ]]; then
    launcher_error 'Portable Python could not run. Check glibc and whether the disk is mounted noexec; extract to an executable local Linux filesystem.' "$code"
fi
exit "$code"
