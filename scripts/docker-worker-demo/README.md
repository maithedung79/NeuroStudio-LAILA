# Docker Worker Isolation Demo

Thư mục này chứa bản minh họa tác vụ vô hại (harmless demo) cho đề xuất cách ly worker trong [docs/DOCKER_WORKER_RFC.md](../../docs/DOCKER_WORKER_RFC.md).

## Thành phần

- `Dockerfile`: Image `python:3.12-slim` tối giản chạy bằng user không phải root (`appuser`, UID/GID `10001`).
- `demo_worker.py`: Script Python thuần (chỉ dùng thư viện chuẩn) mô phỏng hợp đồng I/O của `src/neurostudio/worker.py` (`task.json`, `status.json`, `events.jsonl`, `result.json`, cờ `cancel`, `timeout_seconds`), đồng thời tự kiểm tra:
  - `uid` / `gid` khác `0` (non-root)
  - `/workspace/dataset` là chỉ đọc (`dataset_readonly: true`)
  - Mạng bị cô lập (`network_isolated: true`)
- `run_demo.sh`: Script tự động build image, tạo dữ liệu mẫu tạm thời và chạy container với đầy đủ cờ bảo mật (`--network=none`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--cpus=1.0`, `--memory=256m`, `--memory-swap=256m`, `--pids-limit=64`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--user`).

## Điều kiện tiên quyết

- Linux / macOS / WSL2 có **Docker Engine** hoặc **Docker Desktop** đang chạy (`docker info` thành công).

## Cách chạy

```bash
chmod +x scripts/docker-worker-demo/run_demo.sh
./scripts/docker-worker-demo/run_demo.sh
```

### Chạy kiểm thử cú pháp / dry-run không cần Docker

Nếu máy chưa có Docker, có thể kiểm tra logic `demo_worker.py` trực tiếp bằng Python 3:

```bash
python3 -m py_compile scripts/docker-worker-demo/demo_worker.py
```

## Kết quả kỳ vọng (khi có Docker)

`result.json` trả về:
- `rows: 3`, `mean: 15.0`, `min: 10.5`, `max: 20.0`
- `isolation.uid != 0`
- `isolation.dataset_readonly: true`
- `isolation.network_isolated: true`

`status.json` có `"state": "COMPLETED"`.

## Hạn chế của bản demo

- Chỉ dùng Python stdlib (không cài `torch`/`scikit-learn`) để giữ dung lượng nhẹ và build nhanh.
- Chưa thử nghiệm GPU passthrough (`--gpus`) hay runtime gVisor (`--runtime=runsc`).
