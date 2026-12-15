#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
context=$(mktemp -d)
trap 'rm -rf "$context"' EXIT
uv export --locked --no-dev --extra engine --no-emit-project -o "$context/requirements.txt" >/dev/null
python3.12 -m pip download --only-binary=:all: --require-hashes -r "$context/requirements.txt" -d "$context"
uv build --wheel --out-dir "$context"
cp packaging/worker/Dockerfile "$context/"
docker build --network=none -t neurostudio-worker:cpu "$context"
