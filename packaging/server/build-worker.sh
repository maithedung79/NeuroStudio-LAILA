#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
context="$(mktemp -d)"
trap 'rm -rf "$context"' EXIT
cp "$root"/wheels/neurostudio-*.whl "$context/"
cp "$root/requirements.lock" "$context/requirements.txt"
cp "$root/worker.Dockerfile" "$context/Dockerfile"
"$root/venv/bin/python" -m pip --isolated download --only-binary=:all: \
  --require-hashes -r "$context/requirements.txt" -d "$context"
docker build --network=none -t neurostudio-worker:cpu "$context"
