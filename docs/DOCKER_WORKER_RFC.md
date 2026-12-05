# RFC: Cách ly Worker Huấn luyện bằng Docker Container

- **Trạng thái:** Đề xuất (Tuần 2 — T2)
- **Người thực hiện:** Bùi Chiến Thắng (`docs/7-chienthang-docker-worker-rfc`)
- **Issue liên quan:** #7 (độc lập với các PR Auth T2 #3, #4, #5, #6, #8, #16)
- **Phạm vi tài liệu:** Khảo sát hiện trạng `supervisor.py`, `worker.py`, `engine/objectives.py` và đề xuất kiến trúc cách ly worker huấn luyện bằng Docker cùng các lớp bảo mật bổ sung cho mã không tin cậy. Tài liệu này **không** thay đổi mã nguồn production (`src/`, `apps/`, `tests/`).

---

## 1. Bối cảnh và Mục tiêu

Theo [ARCHITECTURE.md](ARCHITECTURE.md), Neuro Studio đang vận hành theo mô hình single-user cục bộ: FastAPI (`src/neurostudio/api.py`) nhận yêu cầu, ghi dữ liệu vào SQLite WAL (`studio.db`) và hệ thống tệp workspace, sau đó giao tác vụ ML cho `Supervisor` (`src/neurostudio/supervisor.py`) chạy `worker.py` dưới dạng tiến trình con (`subprocess.Popen`).

Khi hệ thống mở rộng sang mô hình **multi-user** (Tuần 2–5 theo [API.md](API.md)) và cho phép người dùng định nghĩa mã Python tùy chỉnh (`metric_code`, `loss_code` trong `engine/objectives.py`), mô hình subprocess hiện tại bộc lộ các rủi ro nghiêm trọng:

1. **Thực thi mã tùy ý không cô lập:** `custom_function()` dùng `exec(compile(...), namespace)` trực tiếp trong tiến trình worker với đầy đủ quyền hệ điều hành của tiến trình API/Supervisor.
2. **Không có ranh giới dữ liệu giữa các tài khoản:** Worker có thể đọc/ghi toàn bộ workspace (`studio.db`, `datasets/`, `runs/` của người dùng khác) nếu biết đường dẫn.
3. **Thiếu giới hạn tài nguyên hệ thống:** Chưa có giới hạn RAM, swap, số lượng tiến trình (PIDs), I/O đĩa hay cô lập mạng ở mức hệ điều hành (đặc biệt trên Linux/VPS).

**Mục tiêu của RFC này:**
- Khảo sát chính xác luồng thực thi, đường dẫn đọc/ghi và giới hạn hiện tại trong mã nguồn.
- Đề xuất phương án cách ly worker bằng Docker container (mount thư mục riêng, giới hạn CPU/RAM/GPU/PIDs, chính sách mạng, user non-root, cơ chế hủy/timeout/dọn container).
- Phân biệt rõ giới hạn bảo mật của Docker container tiêu chuẩn so với yêu cầu sandbox cho mã không tin cậy.
- Đề xuất kế hoạch thử nghiệm, bảng rủi ro, chi phí vận hành và tiêu chí cho giai đoạn tích hợp sau T2.

---

## 2. Khảo sát hiện trạng mã nguồn

### 2.1. `src/neurostudio/supervisor.py`

- **Khởi tạo & phục hồi (`Supervisor.__init__`, `Supervisor.start`):**
  - Xác định `self.root = store.root` (thư mục dữ liệu workspace, có thể cấu hình qua `NEUROSTUDIO_DATA` trong `util.py`).
  - Xác định `self.engine_python` từ tham số hoặc biến môi trường `NEUROSTUDIO_ENGINE_PYTHON` (mặc định `sys.executable`).
  - Khi `start()` chạy, kiểm tra các job chưa kết thúc (`TERMINAL = {'COMPLETED', 'FAILED', 'CANCELLED', 'INTERRUPTED'}`): đọc `runs/<id>/process.json` (`pid`, `created`) để diệt tiến trình mồ côi an toàn (tránh PID reuse) bằng `psutil` và chuyển trạng thái job sang `INTERRUPTED`.
- **Nộp và chuẩn bị job (`Supervisor.submit`, `Supervisor.ready`):**
  - Thư mục mỗi lần chạy là `self.directory(id) = self.root / 'runs' / id`.
  - Ghi `task.json` bằng `atomic_json`. `Supervisor.loop()` chỉ nhận job ở trạng thái `QUEUED` khi đã có file đánh dấu `ready`.
- **Thực thi subprocess (`Supervisor.loop`):**
  - Thiết lập biến môi trường:
    - `PYTHONPATH`: thêm thư mục cha của package `neurostudio`.
    - `OMP_NUM_THREADS=2`, `MKL_NUM_THREADS=2`, `OPENBLAS_NUM_THREADS=2`.
    - `PYTHONUNBUFFERED=1`, `CUBLAS_WORKSPACE_CONFIG=:4096:8`.
  - Mở `out / 'worker.log'` ở chế độ append binary (`ab`) làm `stdout` và `stderr` cho:
    ```python
    subprocess.Popen(
        [self.engine_python, '-m', 'neurostudio.worker', str(out)],
        env=env, stdout=log, stderr=log,
        start_new_session=(os.name != 'nt'),
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0,
    )
    ```
  - Lưu `process.json` (`pid`, `created`).
  - Polling mỗi `0.15s`: đọc `status.json` để đồng bộ trạng thái lên `store` (`studio.db`).
- **Hủy, timeout và fallback GPU (`Supervisor.cancel`, `kill_tree`):**
  - `cancel(id, stop=False)` tạo file cờ `cancel` hoặc `stop` trong `runs/<id>/` và đổi trạng thái DB sang `CANCEL_REQUESTED` / `STOP_REQUESTED`.
  - `timeout` lấy từ `job['spec'].get('timeout_seconds', ...)` (mặc định `3600` giây).
  - Nếu `self.halt.is_set()`, có file `cancel`, hoặc quá `timeout`: chờ tối đa `3` giây rồi gọi `kill_tree(self.process)` (dùng `psutil` gửi `terminate()`, đợi 2s, rồi `kill()` toàn bộ cây tiến trình con).
  - Nếu thấy `retry-device.json` khi `status.state == 'PREPARING'` và chưa có `force_cpu_reason`, Supervisor tự cập nhật `task.json` và đưa job về `QUEUED` để chạy lại bằng CPU.

### 2.2. `src/neurostudio/worker.py`

- **Giao tiếp qua tệp (File-based IPC):**
  - Nhận 1 tham số dòng lệnh `directory` (`out = Path(args.directory)`).
  - **Đọc:** `task.json`, `cancel`, `stop`, `compiled-project/runtime.py`, đường dẫn `dataset['path']`, `resume` checkpoint, `archive`, v.v.
  - **Ghi vào `out` (`runs/<run_id>/`):**
    - `events.jsonl` (append từng dòng JSON có `seq`, `run_id`, `type`, `time`, `data`).
    - `status.json` (ghi nguyên tử qua `atomic_json` mỗi khi `emit('status', ...)`).
    - `manifest.json`, `result.json`, `retry-device.json`, `error.log`, `last.pt` / artifacts mô hình.
- **Cô lập tiến trình hiện tại:**
  - Gọi `neurostudio.winjob.bind_worker()` để gắn tiến trình vào Windows Job Object (kill-on-close). Trên Linux/POSIX, `bind_worker()` trả về `False` và **không có tác dụng**.
- **Phân loại các `kind` tác vụ trong `worker.py`:**

| Nhóm tác vụ | Các `kind` trong `worker.py` | Truy cập mạng | Đọc/Ghi ngoài `runs/<id>` |
|---|---|---|---|
| Huấn luyện & đánh giá cục bộ | `train`, `task_train`, `task_study`, `task_evaluate`, `task_predict`, `exploration`, `study`, `profile`, `evaluate`, `inference`, `clean`, `feature_maps`, `preview`, `explain`, `doctor` | Không cần | Đọc `dataset['path']`, `resume` checkpoint, `run_directory`; ghi `output_dataset` (với `clean`) |
| Xuất gói | `export`, `task_export`, `exploration_export` | Không cần | Đọc `run_directory`, ghi `exports/<id>` |
| Nhập/tải dữ liệu & bảo trì | `download`, `benchmark_download`, `import`, `task_import`, `offline_bundle`, `backup`, `restore` | Có (`download`, `benchmark_download`) | Đọc/ghi `datasets/`, `benchmarks/`, `exports/`, `backups/`, `root` |

### 2.3. `src/neurostudio/engine/objectives.py` và mã tùy chỉnh

- **`formula(expression, values)` (dòng 11–27):**
  - Dùng `ast.parse(expression, mode='eval')`, giới hạn độ dài `<= 400` ký tự, `<= 80` nút AST, hằng số `<= 1e6`, số mũ `<= 10`, chỉ cho phép phép toán số học và `min/max/abs/sqrt/log/exp`. Đây là biểu thức thuần toán học, bề mặt tấn công nhỏ.
- **`custom_function(code, name)` (dòng 30–38):**
  - Được gọi bởi `add_custom()` (cho `metric_code` -> `custom_metrics`) và `loss_value()` (cho `loss_code` -> `custom_loss`). Độ dài tối đa khai báo trong `core/schema.py` là `12000` ký tự.
  - Thực thi trực tiếp:
    ```python
    namespace = {'np': np, 'torch': torch, 'math': math}
    exec(compile(code, '<user-' + name + '>', 'exec'), namespace)
    ```
  - **Rủi ro bảo mật:**
    1. `exec()` tự động cung cấp `__builtins__` đầy đủ: mã người dùng có thể `import os, subprocess, socket, sqlite3` để đọc `studio.db`, đánh cắp dữ liệu người dùng khác, hoặc mở reverse shell.
    2. Ngay cả khi gán `'__builtins__': {}`, ngôn ngữ Python cho phép leo thang qua introspection (`().__class__.__bases__[0].__subclasses__()`).
    3. Không có giới hạn thời gian/bộ nhớ riêng cho từng lần gọi `custom_loss` hay `custom_metrics` (vòng lặp vô hạn hoặc cấp phát tensor/mảng khổng lồ làm treo/OOM tiến trình).

### 2.4. Đường dẫn đọc/ghi và giới hạn tài nguyên hiện có

- **Đường dẫn trong `api.py` & `storage.py`:**
  - `store.root` chứa: `studio.db` (SQLite WAL), `setup.json`, `engine.json`, `datasets/<dataset_id>/`, `runs/<run_id>/`, `exports/<id>/`, `benchmarks/`.
  - `api.py` truyền **đường dẫn tuyệt đối trên host** vào `task.json` (ví dụ `dataset['path']`, `resume`, `run_directory`, `output_directory`). Nếu chạy worker trong container, các đường dẫn này cần được ánh xạ nhất quán.
- **Giới hạn hiện tại:**
  - Chỉ có: giới hạn upload HTTP (`100–110 MB`), giới hạn độ dài `metric_code`/`loss_code` (`12000` ký tự), giới hạn thời gian chạy `timeout_seconds` (`3600s` mặc định, `task_study` tối đa `86400s`), và `OMP/MKL/OPENBLAS_NUM_THREADS=2`.
  - **Chưa có:** giới hạn RAM, giới hạn swap, giới hạn PIDs, giới hạn dung lượng đĩa ghi ra, cô lập network, hay cô lập filesystem theo `owner_id`.

---

## 3. Kiến trúc đề xuất: Docker Worker Isolation

### 3.1. Sơ đồ tổng thể và luồng thực thi

Nguyên tắc thiết kế cốt lõi là **giữ nguyên hợp đồng giao tiếp dựa trên thư mục `runs/<run_id>/`** (`task.json`, `status.json`, `events.jsonl`, `cancel`, `stop`, `manifest.json`, `result.json`) để `api.py`, `storage.py` và Frontend (SSE `/api/v1/runs/{id}/events`) không phải thay đổi giao thức.

```mermaid
flowchart LR
    API["FastAPI (api.py)\nXác thực & Ownership"] -->|"enqueue + stage task.json"| DB[("studio.db\n(KHÔNG mount vào worker)")]
    API -->|"ghi task.json, compiled-project/"| RunDir["Host: <root>/tenants/<owner_id>/runs/<run_id>/"]
    Sup["Supervisor / DockerRunner"] -->|"docker run ... ns-worker-<run_id>"| Container["Docker Container (Non-root, --read-only, --network=none)"]
    RunDir <-->|"bind mount :rw (/workspace/run)"| Container
    DataDir["Host: <root>/tenants/<owner_id>/datasets/<ds_id>/"] -->|"bind mount :ro (/workspace/dataset)"| Container
    CkptDir["Host: <root>/tenants/<owner_id>/runs/<parent_id>/last.pt"] -->|"bind mount :ro (/workspace/resume/last.pt)"| Container
    Container -->|"ghi status.json, events.jsonl, artifacts"| RunDir
    Sup -->|"poll status.json / docker inspect / rm -f"| Container
```

#### Luồng vòng đời một Job trong Docker

```mermaid
sequenceDiagram
    participant API as FastAPI + Supervisor
    participant FS as Host RunDir (runs/<run_id>)
    participant Docker as Docker Engine
    participant W as Worker Container

    API->>FS: Ghi task.json (path đã chuẩn hóa) + compiled-project/ + ready
    API->>Docker: docker run -d --name ns-worker-<run_id> ...
    Docker->>W: Khởi chạy python -m neurostudio.worker /workspace/run
    loop Polling mỗi 0.2s–0.5s
        API->>FS: Đọc status.json
        API->>Docker: Kiểm tra container còn sống (inspect/wait)
    end
    alt Người dùng bấm Hủy / Dừng hoặc quá timeout_seconds
        API->>FS: Tạo file cancel / stop
        API->>Docker: Chờ grace period (3–5s)
        alt Container chưa tự thoát
            API->>Docker: docker kill --signal=SIGTERM -> docker rm -f
        end
    end
    W-->>FS: Ghi terminal status.json + events.jsonl + error.log
    API->>Docker: Kiểm tra ExitCode / OOMKilled -> docker rm -f (nếu chưa --rm)
```

### 3.2. Chính sách Mount và Cô lập Thư mục

1. **Phân tách thư mục theo chủ sở hữu (`owner_id`):**
   - Với giai đoạn multi-user (T4–T5), tách lưu trữ file theo `owner_id` (ví dụ `<root>/tenants/<owner_id>/datasets/...` và `<root>/tenants/<owner_id>/runs/...`).
   - Trước khi khởi chạy container, `Supervisor` xác nhận `dataset` và `resume_from` thuộc cùng `owner_id` với job (hoặc là dataset công khai/mẫu hệ thống chỉ đọc).
2. **Bảng quy tắc Mount cho mỗi container:**

| Đường dẫn trên Host | Đường dẫn trong Container | Quyền | Mục đích |
|---|---|---|---|
| `<run_dir>` | `/workspace/run` | `rw` | Đọc `task.json`, `compiled-project/`, ghi `status.json`, `events.jsonl`, checkpoints, `worker.log` |
| `<dataset_dir>` (nếu có) | `/workspace/dataset` | `ro` | Đọc dữ liệu huấn luyện/đánh giá; chặn sửa đổi hoặc đầu độc dữ liệu gốc |
| `<parent_run>/last.pt` (nếu resume) | `/workspace/resume/last.pt` | `ro` | Đọc checkpoint khi resume |
| `<shared_benchmarks>` (nếu dùng) | `/workspace/benchmarks` | `ro` | Dataset benchmark dùng chung chỉ đọc |
| *(Không mount)* | `/tmp` | `rw,noexec,nosuid` (`tmpfs`) | Lưu file tạm trong RAM, giới hạn dung lượng (vd `512m`) |

3. **Ánh xạ đường dẫn trong `task.json`:**
   - Vì `api.py` hiện ghi đường dẫn tuyệt đối của host vào `task.json`, tầng `DockerRunner` (hoặc bước staging) phải sinh bản sao `task.container.json` với đường dẫn đã quy đổi sang `/workspace/dataset/...` và `/workspace/resume/last.pt`, hoặc chỉ mount đúng các thư mục cần thiết và truyền biến môi trường ánh xạ.
4. **Danh sách tuyệt đối KHÔNG mount vào worker:**
   - `studio.db`, `studio.db-wal`, `studio.db-shm` (dữ liệu tài khoản và toàn bộ dự án).
   - File `.env`, khóa ký token (`AuthService` secret), cấu hình hệ thống.
   - `/var/run/docker.sock` (chống container escape chiếm quyền root toàn host).
   - Thư mục của `owner_id` khác.

### 3.3. Giới hạn Tài nguyên (CPU / RAM / GPU / PIDs / Disk)

| Tài nguyên | Cấu hình Docker đề xuất (mỗi worker) | Ghi chú kỹ thuật |
|---|---|---|
| **CPU** | `--cpus=2.0` (hoặc cấu hình theo gói `1.0`–`4.0`) + giữ `OMP/MKL/OPENBLAS_NUM_THREADS=2` | Ngăn một job chiếm hết CPU của API server và các user khác |
| **RAM & Swap** | `--memory=4g --memory-swap=4g` | Đặt `memory-swap == memory` để tắt swap, tránh thrashing toàn máy chủ khi OOM |
| **Shared Memory** | `--shm-size=512m` | Mặc định Docker chỉ cấp `64m` cho `/dev/shm`, dễ làm crash PyTorch `DataLoader(num_workers>0)` |
| **Số tiến trình** | `--pids-limit=128` | Chặn fork bomb từ `metric_code` / `loss_code` hoặc thư viện sinh nhiều worker con |
| **Root Filesystem** | `--read-only` + `--tmpfs /tmp:rw,noexec,nosuid,size=512m` | Ngăn mã độc ghi đè binary hệ thống hoặc làm đầy overlayfs của Docker |
| **Disk Quota (RunDir)** | Giới hạn ngoài Docker (XFS `prjquota` / loop volume / kiểm tra kích thước định kỳ) | Docker không giới hạn dung lượng bind mount `:rw`; cần kiểm soát để tránh đầy ổ đĩa host |
| **GPU (tùy chọn)** | `--gpus '"device=0"'` (NVIDIA Container Toolkit) | **Lưu ý:** Docker không chia cứng VRAM giữa nhiều container trên cùng 1 GPU. Cần hàng đợi riêng cho GPU (chạy tuần tự 1 GPU job/lúc hoặc dùng NVIDIA MIG trên GPU hỗ trợ) kết hợp `torch.cuda.set_per_process_memory_fraction(...)` |

### 3.4. Chính sách Mạng (Network Policy)

- **Mặc định `--network=none`:** Áp dụng cho **tất cả** tác vụ chạy mô hình, xử lý dữ liệu và có khả năng chạy `metric_code`/`loss_code` (`train`, `task_train`, `task_study`, `task_evaluate`, `task_predict`, `exploration`, `study`, `profile`, `evaluate`, `inference`, `clean`, `feature_maps`, `preview`, `explain`, `doctor`). Container không có interface mạng ngoài `lo`, chặn hoàn toàn:
  - Rò rỉ dữ liệu ra ngoài (exfiltration).
  - Tấn công SSRF vào `127.0.0.1` (API nội bộ), mạng LAN/Docker bridge, hoặc cloud metadata (`169.254.169.254`).
  - Lợi dụng worker làm proxy/botnet.
- **Tách riêng tác vụ cần Internet (`download`, `benchmark_download`):**
  - Các tác vụ này **không** nhận `metric_code`/`loss_code` do người dùng viết.
  - Không chạy chung profile với untrusted worker; nên tách thành fetcher service riêng hoặc container có firewall egress (chỉ mở HTTPS tới danh sách domain dataset được duyệt, chặn toàn bộ IP private/loopback/link-local).

### 3.5. User không phải Root và Linux Hardening

- Trong `Dockerfile` của worker image: tạo user cố định không có đặc quyền (ví dụ `uid=10001`, `gid=10001`, không có `sudo`).
- Khi chạy container:
  - `--user <host_uid>:<host_gid>` (hoặc đồng bộ UID với quyền thư mục `runs/<run_id>` trên host để worker ghi được `status.json` và `events.jsonl` mà không cần `chmod 777`).
  - `--cap-drop=ALL` (gỡ bỏ toàn bộ Linux capabilities).
  - `--security-opt=no-new-privileges:true` (chặn leo thang quyền qua setuid/setgid binaries).
  - Đặt `HOME=/tmp` để các thư viện Python/PyTorch/Matplotlib/HuggingFace không cố ghi cache vào `/` đang ở chế độ read-only.

### 3.6. Dọn Container và Xử lý Hủy / Timeout / Lỗi

1. **Định danh và gắn nhãn container:**
   - `--name ns-worker-<run_id>`
   - `--label neurostudio.managed=true --label neurostudio.run_id=<run_id> --label neurostudio.owner_id=<owner_id>`
   - Dùng `--rm` để Docker tự xóa container ngay khi thoát bình thường.
2. **Xử lý Hủy (`cancel`) và Dừng sau epoch (`stop`):**
   - `Supervisor.cancel(id, stop)` vẫn tạo file `cancel` hoặc `stop` trên `<run_dir>` (đang mount `:rw` tại `/workspace/run`).
   - Worker trong container kiểm tra `control()` như hiện tại để thoát êm và giữ checkpoint.
   - Nếu quá grace period (`3–5` giây) sau khi có `cancel` (hoặc ngay khi quá `timeout_seconds`), Supervisor gọi `docker kill --signal=SIGTERM ns-worker-<run_id>`, chờ tối đa 2 giây rồi `docker rm -f ns-worker-<run_id>`.
3. **Xử lý lỗi OOM và crash:**
   - Sau khi container kết thúc, kiểm tra `docker inspect -f '{{.State.OOMKilled}} {{.State.ExitCode}}' ns-worker-<run_id>` (hoặc qua Docker SDK trước khi `--rm`, hoặc tự xóa container bằng `docker rm -f` sau khi đọc inspect thay vì dùng `--rm` thuần túy).
   - Nếu `OOMKilled == true` hoặc `ExitCode == 137`: cập nhật trạng thái job sang `FAILED` với thông báo rõ ràng (*"Tác vụ vượt quá giới hạn bộ nhớ RAM cho phép"*).
4. **Dọn dẹp khi Supervisor khởi động lại (Crash Recovery):**
   - Trong `Supervisor.start()`, thay vì chỉ dựa vào `process.json`, liệt kê toàn bộ container có nhãn `neurostudio.managed=true`, đối chiếu với DB: bất kỳ container nào không còn thuộc job đang chạy hợp lệ đều bị `docker rm -f` để tránh rò rỉ container mồ côi.

---

## 4. Phân biệt Docker Container với Ranh giới Bảo mật cho Mã Không Tin Cậy

Docker container tiêu chuẩn (`runc`) **chỉ là cơ chế đóng gói và cô lập tiến trình mức OS** (dựa trên Linux namespaces, cgroups, capabilities và seccomp mặc định). Khi triển khai cho **mã Python không tin cậy từ bên ngoài** (`metric_code`, `loss_code` hoặc script tùy ý), Docker tiêu chuẩn **không đủ** làm ranh giới bảo mật đơn lẻ:

| Khía cạnh | Docker container tiêu chuẩn (`runc`) | Ranh giới cần bổ sung cho mã không tin cậy |
|---|---|---|
| **Kernel** | Dùng chung Linux kernel với host. Một lỗ hổng syscall trên kernel cho phép thoát container (container escape). | Dùng **gVisor (`runsc`)** (user-space kernel chặn syscall trực tiếp) hoặc **Kata Containers / Firecracker microVM** (tách kernel riêng qua ảo hóa phần cứng). |
| **GPU & Driver** | Mount GPU (`--gpus`) đưa driver NVIDIA/CUDA vào container; bề mặt tấn công driver lớn, không cô lập VRAM cứng giữa nhiều tenant. | Cô lập theo node/VM riêng cho job GPU, dùng **NVIDIA MIG** (nếu phần cứng hỗ trợ), hoặc chỉ chạy mã không tin cậy trên CPU microVM trước khi tích hợp GPU multi-tenant. |
| **Tài nguyên I/O & Disk** | `--memory` / `--cpus` không chặn được ghi đầy bind mount `:rw` hay bão IOPS đĩa. | Bổ sung `--device-read-bps` / `--device-write-bps`, quota thư mục (XFS project quota / loop image giới hạn dung lượng) và giới hạn số file (inodes). |
| **Ngôn ngữ Python (`exec`)** | `custom_function()` vẫn gọi `exec()` với `__builtins__` đầy đủ bên trong container. | Kết hợp kiểm tra AST tĩnh (cấm `import`, `open`, `__dunder__`, `eval`, `exec`, `compile`) hoặc chỉ cho phép biểu thức an toàn kiểu `formula()` trong `objectives.py` đối với người dùng công cộng. |
| **Hạ tầng xung quanh** | Nếu API + DB + Worker cùng nằm trên 1 VPS, việc chiếm được host đồng nghĩa lộ toàn bộ `studio.db` và secrets. | Tách Worker Node riêng biệt với Control Plane (API + DB + AuthService), giao tiếp qua hàng đợi/object storage có phân quyền ngắn hạn theo từng job. |

**Kết luận kiến trúc:**
- **Giai đoạn nội bộ / lớp học tin cậy vừa phải:** Docker hardened (`--network=none`, `--read-only`, non-root, `--cap-drop=ALL`, `--pids-limit`, `--memory`, `--cpus`, mount hẹp theo `owner_id`) là bước nâng cấp thực tế và hiệu quả ngay.
- **Giai đoạn mở public cho mã người dùng bên ngoài:** Bắt buộc bổ sung gVisor/microVM, tách Worker Node khỏi DB/Auth và kiểm soát AST/tắt `exec` tùy ý.

---

## 5. Bảng Rủi ro và Biện pháp Giảm thiểu

| STT | Rủi ro | Mức độ | Nguyên nhân | Biện pháp giảm thiểu |
|---|---|---|---|---|
| R1 | Thoát container qua kernel/driver hoặc `docker.sock` | Nghiêm trọng | Dùng chung kernel trên `runc` hoặc cấu hình sai mount socket | Không bao giờ mount `docker.sock`; drop toàn bộ capabilities; bật `no-new-privileges`; dùng gVisor/microVM nếu mở public |
| R2 | Mã `custom_metrics`/`custom_loss` làm treo CPU hoặc tràn RAM/PIDs | Cao | `exec()` trong `objectives.py` không có giới hạn OS | Áp dụng `--cpus`, `--memory`, `--memory-swap`, `--pids-limit`, `timeout_seconds` và kill container quá hạn |
| R3 | Lộ dữ liệu giữa các người dùng qua đường dẫn mount | Cao | `task.json` dùng đường dẫn chung trong `store.root` | Tách thư mục theo `owner_id`; mount `:ro` chỉ đúng `dataset` của job; không mount `studio.db` hay thư mục user khác |
| R4 | Ghi đầy ổ đĩa host qua `worker.log`, checkpoints hoặc `events.jsonl` | Trung bình | Bind mount `:rw` không tự giới hạn dung lượng trên Docker | Giới hạn kích thước log, áp dụng disk quota mức filesystem/project quota, dọn `runs/` cũ theo chính sách lưu trữ |
| R5 | Container mồ côi khi API/Supervisor restart hoặc crash | Trung bình | Tiến trình quản lý chết trước khi gọi `docker rm` | Gắn label `neurostudio.managed=true`; dọn mọi container mồ côi trong `Supervisor.start()` |
| R6 | `DataLoader` PyTorch crash do `/dev/shm` nhỏ | Trung bình | Mặc định Docker cấp `64MB` cho `/dev/shm` | Cấp `--shm-size=512m` (hoặc cấu hình theo RAM job) |
| R7 | Sai lệch quyền file (root-owned files) trên host | Thấp | Container chạy user `root` mặc định tạo file trong `:rw` mount | Chạy `--user <uid>:<gid>` khớp user sở hữu workspace trên host |

---

## 6. Kế hoạch Thử nghiệm và Tiêu chí Giai đoạn Sau

### 6.1. Kế hoạch thử nghiệm (Test Plan)

1. **Kiểm thử đơn vị (Unit tests — có thể mock Docker CLI):**
   - Kiểm tra hàm dựng lệnh `docker run`: đầy đủ cờ `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--pids-limit`, `--memory`, `--cpus`, `--user`.
   - Kiểm tra ánh xạ đường dẫn `task.json` từ host sang `/workspace/*` và từ chối mount đường dẫn nằm ngoài thư mục của `owner_id`.
2. **Kiểm thử tích hợp với Docker Engine thật (Integration tests):**
   - **Normal run:** Worker chạy tác vụ vô hại, ghi `status.json` (`COMPLETED`) và `events.jsonl` về host.
   - **Read-only dataset:** Thử ghi vào `/workspace/dataset` từ bên trong worker -> thất bại với `PermissionError` / `Read-only file system`.
   - **Network isolation:** Thử kết nối HTTP/DNS ra ngoài từ bên trong worker (`--network=none`) -> thất bại ngay lập tức.
   - **Resource limits:** Thử cấp phát vượt `--memory` -> container bị OOM kill (`OOMKilled=true`) và host không bị treo; thử fork nhiều tiến trình vượt `--pids-limit` -> bị chặn.
   - **Cancel & Timeout:** Tạo file `cancel` khi đang chạy -> worker dừng sạch; trường hợp worker treo bỏ qua `cancel` -> bị `docker kill` / `docker rm -f` sau grace period.
   - **Non-root check:** Kiểm tra `os.getuid() != 0` và quyền file xuất ra trên host.

### 6.2. Tiêu chí nghiệm thu để chuyển sang giai đoạn triển khai (T3–T5)

- [ ] Toàn bộ test tích hợp ở mục 6.1 đạt trên môi trường Linux có Docker Engine.
- [ ] Đã tích hợp `owner_id` từ tầng Storage/Auth (T4) để tách thư mục `tenants/<owner_id>/` trước khi bật multi-user Docker worker.
- [ ] Có chính sách dọn dẹp container mồ côi và giới hạn dung lượng đĩa cho `runs/`.
- [ ] Có quyết định rõ của nhóm hạ tầng về việc: chỉ cho phép người dùng nội bộ dùng `custom_code` trên Docker hardened, hay bật gVisor/Kata cho người dùng công cộng.

---

## 7. Chi phí Vận hành và Trạng thái Demo

### 7.1. Chi phí vận hành ước tính

- **Dung lượng Image:**
  - Image CPU nhẹ (`python:3.12-slim` + `numpy`/`scikit-learn`/`torch-cpu`): khoảng `1.2 – 2.5 GB`.
  - Image GPU (`CUDA runtime` + `torch` + `torchvision`): khoảng `6 – 10 GB` trên đĩa host.
- **Overhead khởi động:** Tạo/xóa container mất khoảng `0.3 – 1.5 giây` mỗi job (không đáng kể so với tác vụ huấn luyện, nhưng cần lưu ý với các tác vụ rất ngắn như `preview` hoặc `task_predict` — có thể giữ nguyên hoặc dùng warm-worker pool không chia sẻ giữa các user).
- **Quản trị:** Cần Docker Engine trên Linux VPS (hoặc Docker Desktop/WSL2 trên máy dev Windows), giám sát dung lượng `/var/lib/docker`, và cấu hình log rotation.

### 7.2. Trạng thái chạy Demo trên môi trường hiện tại

- **Bộ demo đã chuẩn bị tại:** [scripts/docker-worker-demo/](../scripts/docker-worker-demo/) (`Dockerfile`, `demo_worker.py`, `run_demo.sh`, `README.md`).
- **Kết quả kiểm tra:**
  - **Chạy `docker build` / `docker run`:** **Chưa thực hiện được trên môi trường hiện tại** do không có Docker CLI / Docker daemon.
  - **Hướng dẫn chạy lại trên máy có Docker:** Xem chi tiết tại [scripts/docker-worker-demo/README.md](../scripts/docker-worker-demo/README.md).
