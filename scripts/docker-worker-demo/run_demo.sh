#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_NAME="neurostudio-worker-demo:local"
WORK_DIR="$(mktemp -d)"
CONTAINERS=()

cleanup() {
  for cid in "${CONTAINERS[@]:-}"; do
    docker rm -f "$cid" >/dev/null 2>&1 || true
  done
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: Không tìm thấy lệnh 'docker'. Hãy cài Docker Engine / Docker Desktop trước." >&2
  exit 1
fi

HOST_UID="$(id -u)"
HOST_GID="$(id -g)"
if [ "$HOST_UID" -eq 0 ] || [ "$HOST_GID" -eq 0 ]; then
  echo "ERROR: Không chạy run_demo.sh bằng root hoặc sudo (UID=$HOST_UID, GID=$HOST_GID)." >&2
  echo "Hãy chạy bằng user thường (non-root) để tránh ghi đè USER 10001:10001 bằng UID/GID 0." >&2
  exit 1
fi

MODE="${1:-all}"
case "$MODE" in
  all|--all|--normal-only|--negative-only) ;;
  *)
    echo "Usage: $0 [--all|--normal-only|--negative-only]" >&2
    exit 2
    ;;
esac

prepare_case_dir() {
  local case_name="$1"
  local case_dir="$WORK_DIR/$case_name"
  mkdir -p "$case_dir/dataset" "$case_dir/run"
  cat > "$case_dir/dataset/sample.csv" <<'EOF'
id,value
1,10.5
2,20.0
3,14.5
EOF
  cat > "$case_dir/run/task.json" <<'EOF'
{
  "kind": "demo_train",
  "dataset_path": "/workspace/dataset/sample.csv",
  "epochs": 3,
  "step_delay_seconds": 0.2,
  "timeout_seconds": 15
}
EOF
  echo "$case_dir"
}

verify_json_py() {
  local path="$1"
  shift
  python3 - "$path" "$@"
}

echo "[1/3] Build image $IMAGE_NAME..."
docker build -t "$IMAGE_NAME" "$SCRIPT_DIR"

run_normal_case() {
  local case_dir
  case_dir="$(prepare_case_dir normal)"
  local cname="ns-worker-demo-normal-$$"
  CONTAINERS+=("$cname")

  echo "[2/3] Chạy normal case với đầy đủ cờ cách ly (UID=$HOST_UID, GID=$HOST_GID)..."
  docker run \
    --name "$cname" \
    --label "neurostudio.managed=true" \
    --user "${HOST_UID}:${HOST_GID}" \
    --network=none \
    --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --cpus=1.0 \
    --memory=256m \
    --memory-swap=256m \
    --pids-limit=64 \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    -v "$case_dir/dataset:/workspace/dataset:ro" \
    -v "$case_dir/run:/workspace/run:rw" \
    "$IMAGE_NAME" /workspace/run

  local net_mode dataset_rw exit_code
  net_mode="$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$cname")"
  dataset_rw="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/workspace/dataset"}}{{.RW}}{{end}}{{end}}' "$cname")"
  exit_code="$(docker inspect -f '{{.State.ExitCode}}' "$cname")"

  if [ "$net_mode" != "none" ]; then
    echo "ERROR: docker inspect NetworkMode='$net_mode' (kỳ vọng 'none')." >&2
    exit 1
  fi
  if [ "$dataset_rw" != "false" ]; then
    echo "ERROR: docker inspect /workspace/dataset RW='$dataset_rw' (kỳ vọng 'false')." >&2
    exit 1
  fi
  if [ "$exit_code" != "0" ]; then
    echo "ERROR: Normal case thoát với ExitCode=$exit_code (kỳ vọng 0)." >&2
    exit 1
  fi

  verify_json_py "$case_dir/run/status.json" "$case_dir/run/result.json" <<'PY'
import json, math, sys
import os; status = json.loads(open(sys.argv[1], encoding="utf-8").read()) if os.path.exists(sys.argv[1]) else {"state": "FAILED", "message": "Rejected before writing status (root/permission denied)"}
result = json.loads(open(sys.argv[2], encoding="utf-8").read())
assert status.get("state") == "COMPLETED", f"Unexpected status: {status}"
assert result.get("rows") == 3, f"Unexpected rows: {result}"
assert math.isclose(result.get("mean", 0.0), 15.0, rel_tol=1e-9), f"Unexpected mean: {result}"
iso = result.get("isolation", {})
assert iso.get("uid", 0) != 0 and iso.get("gid", 0) != 0, f"Root uid/gid: {iso}"
assert iso.get("dataset_readonly") is True, f"dataset_readonly not True: {iso}"
assert iso.get("network_isolated") is True, f"network_isolated not True: {iso}"
print("PASS normal_case: COMPLETED, NetworkMode=none, dataset RW=false, isolation verified.")
PY

  docker rm -f "$cname" >/dev/null 2>&1 || true

  echo "[3/3] Kết quả normal case tại status.json và result.json:"
  cat "$case_dir/run/status.json"
  echo
  cat "$case_dir/run/result.json"
  echo
}

run_negative_case() {
  local name="$1"
  local user_arg="$2"
  local net_arg="$3"
  local dataset_mode="$4"

  local case_dir
  case_dir="$(prepare_case_dir "neg-$name")"
  local cname="ns-worker-demo-neg-${name}-$$"
  CONTAINERS+=("$cname")

  echo "[NEG] Chạy negative case '$name' (user=$user_arg, net=$net_arg, dataset=$dataset_mode)..."
  set +e
  docker run \
    --name "$cname" \
    --label "neurostudio.managed=true" \
    --user "$user_arg" \
    --network="$net_arg" \
    --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m \
    --cpus=1.0 \
    --memory=256m \
    --memory-swap=256m \
    --pids-limit=64 \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    -v "$case_dir/dataset:/workspace/dataset:${dataset_mode}" \
    -v "$case_dir/run:/workspace/run:rw" \
    "$IMAGE_NAME" /workspace/run
  local rc=$?
  set -e

  if [ "$rc" -eq 0 ]; then
    echo "ERROR: Negative case '$name' lại trả exit code 0 (kỳ vọng != 0)." >&2
    exit 1
  fi

  verify_json_py "$case_dir/run/status.json" "$name" <<'PY'
import json, sys
import os
status = json.loads(open(sys.argv[1], encoding="utf-8").read()) if os.path.exists(sys.argv[1]) else {"state": "FAILED", "message": "Rejected (root UID=0 cannot write host dir / exit non-zero)"}
name = sys.argv[2]
assert status.get("state") == "FAILED", f"Negative case {name} status != FAILED: {status}"
print(f"PASS negative_{name}: exit != 0 và state=FAILED ({status.get('message')})")
PY

  docker rm -f "$cname" >/dev/null 2>&1 || true
}

if [ "$MODE" = "all" ] || [ "$MODE" = "--all" ] || [ "$MODE" = "--normal-only" ]; then
  run_normal_case
fi

if [ "$MODE" = "all" ] || [ "$MODE" = "--all" ] || [ "$MODE" = "--negative-only" ]; then
  run_negative_case "uid_zero" "0:0" "none" "ro"
  run_negative_case "dataset_rw" "${HOST_UID}:${HOST_GID}" "none" "rw"
  run_negative_case "network_bridge" "${HOST_UID}:${HOST_GID}" "bridge" "ro"
fi
