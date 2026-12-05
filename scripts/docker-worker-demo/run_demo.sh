#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_NAME="neurostudio-worker-demo:local"
WORK_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: Không tìm thấy lệnh 'docker'. Hãy cài Docker Engine / Docker Desktop trước." >&2
  exit 1
fi

mkdir -p "$WORK_DIR/dataset" "$WORK_DIR/run"

cat > "$WORK_DIR/dataset/sample.csv" <<'EOF'
id,value
1,10.5
2,20.0
3,14.5
EOF

cat > "$WORK_DIR/run/task.json" <<'EOF'
{
  "kind": "demo_train",
  "dataset_path": "/workspace/dataset/sample.csv",
  "epochs": 3,
  "step_delay_seconds": 0.2,
  "timeout_seconds": 15
}
EOF

echo "[1/3] Build image $IMAGE_NAME..."
docker build -t "$IMAGE_NAME" "$SCRIPT_DIR"

echo "[2/3] Chạy container với đầy đủ cờ cách ly..."
docker run --rm \
  --name "ns-worker-demo-$$" \
  --label "neurostudio.managed=true" \
  --user "$(id -u):$(id -g)" \
  --network=none \
  --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  --cpus=1.0 \
  --memory=256m \
  --memory-swap=256m \
  --pids-limit=64 \
  --cap-drop=ALL \
  --security-opt=no-new-privileges:true \
  -v "$WORK_DIR/dataset:/workspace/dataset:ro" \
  -v "$WORK_DIR/run:/workspace/run:rw" \
  "$IMAGE_NAME" /workspace/run

echo "[3/3] Kết quả tại status.json và result.json:"
cat "$WORK_DIR/run/status.json"
echo
cat "$WORK_DIR/run/result.json"
echo
