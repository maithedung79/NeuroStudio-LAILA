#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
profile=${1:-cpu}
case "$profile" in
  cpu)
    uv export --locked --no-dev --extra engine --no-emit-project -o "$context/requirements.txt" >/dev/null
    cp packaging/worker/Dockerfile "$context/"
    ;;
  torch-cpu)
    cat src/neurostudio/{core-runtime,engine-base,torch-cpu}.lock > "$context/requirements.txt"
    cp packaging/worker/Dockerfile.torch-cpu "$context/Dockerfile"
    ;;
  *) echo "Expected cpu or torch-cpu" >&2; exit 2 ;;
esac
python3.12 -m pip download --only-binary=:all: --require-hashes -r "$context/requirements.txt" -d "$context"
if [[ "$profile" == torch-cpu ]]; then
  # Replace pinned direct URLs with local wheel references for the networkless build.
  sed -i -E 's|https://download.pytorch.org/whl/cpu/|file:///wheels/|g' "$context/requirements.txt"
fi
uv build --wheel --out-dir "$context"
docker build --network=none -t "neurostudio-worker:$profile" "$context"
