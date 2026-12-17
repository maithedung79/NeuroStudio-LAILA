#!/usr/bin/env bash
# Exercise a prepared Linux ZIP with no external interfaces and no host cache.
set -euo pipefail
if [[ $# != 2 ]]; then
  echo 'Usage: bash tests/ops/offline_linux.sh BUNDLE.zip EXPECTED_SHA256' >&2
  exit 2
fi
if ! command -v bwrap >/dev/null; then
  echo 'Install bubblewrap to verify the offline ZIP.' >&2
  exit 1
fi
if ! bwrap --unshare-net --ro-bind / / -- /bin/true; then
  echo 'This runner needs permission to create a private network namespace. No online fallback.' >&2
  exit 1
fi
bundle=$(realpath -e -- "$1")
[[ $2 =~ ^[[:xdigit:]]{64}$ ]] || { echo 'Expected a SHA-256 digest' >&2; exit 2; }
root=$(cd -- "$(dirname -- "$0")/../.." && pwd)
python="$root/.venv/bin/python"
base=$("$python" -c 'import sys; print(sys.base_prefix)')
mounts=()
for dir in /bin /lib /lib64 /sbin; do
  if [[ -L $dir ]]; then
    mounts+=(--symlink "$(readlink "$dir")" "$dir")
  elif [[ -d $dir ]]; then
    mounts+=(--ro-bind "$dir" "$dir")
  fi
done
if [[ $base != /usr && $base != /usr/* ]]; then
  mounts+=(--ro-bind "$base" "$base")
fi
# The driver needs httpx and psutil. The ZIP must use its own interpreter and wheels.
exec bwrap --unshare-net --unshare-pid --die-with-parent --new-session \
  --clearenv --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv LANG C.UTF-8 \
  --setenv OMP_NUM_THREADS 1 --setenv OPENBLAS_NUM_THREADS 1 \
  --ro-bind /usr /usr "${mounts[@]}" --proc /proc --dev /dev --tmpfs /tmp \
  --ro-bind "$root/.venv" /driver --ro-bind "$root/tests/ops/local_launch.py" /tests/ops/local_launch.py \
  --ro-bind "$bundle" /bundle.zip --chdir /tmp \
  /driver/bin/python -I /tests/ops/local_launch.py --bundle /bundle.zip --sha256 "$2" --loopback-only
