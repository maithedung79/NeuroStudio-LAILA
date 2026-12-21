# Bàn giao GPU nhiều hãng · WIP · 19/12/2026

> **Quyết định sau cùng:** [nghiệm thu ngoại lệ 21/12](OWNER_ACCEPTANCE_20261221.md).
> Chủ dự án đã cho phép merge PR #203 (`main: 9fc43e6`) và đóng Local/upgrade
> #49/#56/#66/#67/#68/#129/#140/#141. Miễn phần thủ công/người mới/offline vật lý
> còn thiếu; raw report giữ nguyên. #108/#110 và phần Web #126 tiếp tục hoãn.
> Preview CPU riêng đã train/dự đoán Iris. Không áp dụng lại các yêu cầu giữ
> draft/chờ đóng Local trong snapshot bên dưới. GPU production vẫn chưa nghiệm thu.

> **Báo cáo Local đầy đủ mới nhất:** [Ubuntu 22.04.5 ngày 21/12](LOCAL_UBUNTU_RETEST_20261221.md)
> đúng `fd5d3b7`, **11/11 nhóm, UI 14/14, CPU 27/27, faults 92/92 đạt**; lỗi
> libatk ở lượt trước đã hết. Receipt runner dọn 5.783 tệp; cleanup bổ sung có
> bản ghi riêng. Chưa có manual/offline, giữ NEEDS_MANUAL_REVIEW và phạm vi Local;
> không suy ra staging hoặc GPU acceptance.

> **Phạm vi hiện tại:** người dùng hoãn VPS/tên miền/SMTP. [Bộ Local đầy đủ](LOCAL_FINAL_ACCEPTANCE_20261220.md)
> đã đạt 21/21 job tại `fd5d3b7`, đủ 11 nhóm và dọn sạch trên Windows/Ubuntu
> 22.04/24.04; có phiếu cài lạnh/người mới/clean retest nhưng chưa có quan sát
> thật. Không cấu hình server hoặc tự đóng issue. Lượt này sửa verifier Client,
> không sửa adapter GPU/UI; app Build ID đã đổi, không gắn hardware pass cũ vào
> ứng viên mới. Báo cáo bốn nhóm `cc6c221` bên dưới là lịch sử riêng.


Cập nhật GPU: xem [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md) cho build targets, readiness nền, máy thuê, bộ nghiệm thu opt-in và phạm vi bằng chứng. Phần số liệu/lộ trình lịch sử bên dưới không thay thế nghiệm thu GPU thật.
> **Cập nhật 20/12/2026:** [native NVIDIA/Windows đạt 8/8 trên RTX 3050 Laptop 4 GiB](GPU_NATIVE_ACCEPTANCE_20261220.md), mã `4ceb0d5`, CUDA 11.8. Chưa nghiệm thu Linux/container/nhiều account hoặc ROCm/XPU/MPS. Phần bàn giao dưới đây là snapshot WIP lịch sử, không chứng minh toàn bộ nhánh đã đạt.

> **Bổ sung Local:** [hai bộ nghiệm thu Windows/Ubuntu](LOCAL_ACCEPTANCE_VALIDATION_20261220.md), mã `cc6c221`, CI 5/5 job đạt; BAT/SH thật, ba profile offline, CSV/export/backup/restore và upgrade/rollback hai Build ID. Kết thúc tự xóa thư viện/cache/kho thử/bộ giải nén, giữ Reports (Windows có helper CMD nhỏ). Có phiếu T1–T7 nhưng chưa có người mới hay máy ngắt mạng thật; không tự đóng issue Local hoặc mở rộng thành GPU production. Mã ứng dụng không đổi so với `4ceb0d5`.

> **Đã nhận report Local hai OS:** [Windows 11](LOCAL_WINDOWS_ACCEPTANCE_20261220.md) và [Ubuntu 22.04/VPS](LOCAL_UBUNTU_ACCEPTANCE_20261220.md) đều đạt 4/4 nhóm tự động, cleanup không lỗi, đúng `cc6c221` và payload. Ubuntu do người dùng xác nhận, report chỉ thu kernel/glibc. T1–T7/UI và ngắt mạng vẫn chưa có bằng chứng; VPS Local không thay staging #110 hoặc GPU Linux/container. Giữ các issue nghiệm thu mở.

Tiếp tục sau `02c96b4`: xem [GPU_STABILIZATION.md](GPU_STABILIZATION.md) cho sửa CDI alias/YAML, lỗi đổi profile, tests mới và bằng chứng kiểm tra lại. Snapshot môi trường và tests bên dưới thuộc phiên trước; phần đóng gói GPU và nghiệm thu phần cứng vẫn còn dở.

## Mục tiêu và phạm vi

Người dùng ban đầu muốn CUDA cho web production, sau đó yêu cầu tự thích ứng với các GPU phổ biến. Hướng đã thông báo:

| GPU | Backend | Điều kiện |
|---|---|---|
| NVIDIA | CUDA | Native Windows/Linux; container Linux có driver/toolkit/CDI và image phù hợp |
| AMD | ROCm/HIP | Linux và GPU được ROCm hỗ trợ; không hứa ROCm Windows |
| Intel | XPU | Windows/Linux và GPU/driver được PyTorch XPU hỗ trợ; container Linux qua CDI |
| Apple Silicon | MPS/Metal | Native macOS ARM64; không đưa Metal vào Linux Docker |

Không hứa mọi model card/driver/toán tử đều chạy. GPU tính toán thuộc **máy chạy worker**, không phải máy mở trình duyệt. Native `auto` được fallback CPU sau probe thất bại, thiết bị cụ thể phải báo lỗi. Broker `auto` được chọn CPU lúc startup và phải báo rõ; job đã nhận là GPU không được âm thầm chạy lại bằng CPU.

## Repo và bản nháp

- Repo: `maithedung79/NeuroStudio-LAILA`.
- Workspace: `/workspace/NeuroStudio-LAILA`.
- Nhánh: **`feat/web-cuda-worker`**.
- Base main: **`1dbe7ee3aa5ba786742f1d018d3e3bd4e9efcf0b`**, merge PR #201.
- Đọc `git status -sb`, log, diff và commit WIP trước khi sửa. Không reset/clean/checkout đè. Nhánh GPU dùng chuyển bản nháp, không phải bản phát hành.
- Chưa tạo PR GPU, chưa merge GPU vào main.

Mốc cũ: #198/#201 đã merge; #133/#134/#142/#143/#144 đã đóng. CI #201 `50504249409` đạt 8/8 là **bản trước GPU**. Còn 11 issue kế hoạch/nghiệm thu #49/#56/#66/#67/#68/#108/#110/#126/#129/#140/#141; không đóng theo tiến độ WIP GPU.

## Môi trường

- Cloud Linux x86-64; `.venv` có Python 3.12.14, Torch **2.8.0+cpu**, torchvision CPU, UMAP/dev. Node 24, Chromium 156, PowerShell 7.5.4.
- Đã cài PyYAML 6.0.3 vào `.venv`; thêm optional extra `gpu-broker` trong `pyproject.toml`/`uv.lock`.
- Chưa có GPU đã kiểm thử. Phiên kiểm tra không có `nvidia-smi` hoặc `/dev/nvidia*`. Không coi fake backend trong unit test là GPU thật.
- `.venv-wheel` vẫn chứa bản **main trước GPU**. Các Docker image hiện có cũng từ đợt trước, cần dựng lại khi kiểm mã mới.
- Docker 29.9.2 hoạt động tại `/var/run/docker.sock`. Đĩa còn khoảng **2 GiB**, GPU wheels/images có thể lớn hơn; không cài chúng vào venv CPU để giả lập hardware.
- Worktree `NeuroStudio-baseline`/`NeuroStudio-previous` thuộc việc trước. Log đợt này ở `/workspace/scratch`.

## Mã đã bắt đầu

### Adapter và native

`engine/accelerators.py` mới, không import Torch khi import module:

- CUDA/ROCm dùng namespace PyTorch `cuda`, nhưng nhận diện ROCm bằng `torch.version.hip`; thêm XPU và MPS.
- Chọn thiết bị bằng tensor matrix + backward + synchronize, thử GPU khác trước CPU; chế độ strict/worker GPU không fallback.
- Ngân sách đặt trước probe; memory/seed/RNG/synchronize/cache/stats theo backend. CUDA/ROCm/MPS có allocator fraction, XPU 2.8 không có setter này.
- Watchdog cho worker cô lập: mã thoát 79 khi vượt bộ nhớ quan sát, 78 khi mất khả năng quan sát.

Đã nối vào `engine/portable.py`, `engine/tasks.py`, schema Project/Task. Device nhận `auto`, `cpu`, `cuda:N`, `rocm:N`, `xpu:N`, `mps`. AMP hiện CUDA/XPU; MPS FP32. Sáu template PyTorch chuyển device CPU thành auto.

`compiler.py`/`task_export.py` chép adapter vào gói standalone. **Quan trọng:** `worker.py` gán `runtime.accelerators` của compiled runtime về module canonical để watchdog đọc cùng ngân sách. Chưa có regression test cho binding này.

### Broker và giao thức

- `gpu_worker.py`: đọc CDI JSON/YAML từ thư mục tin cậy, vendor nvidia/amd/intel; từ chối `all`, tên sai, symlink/file quá lớn/writable bởi nhóm hoặc người khác. Đồng nhất alias theo device nodes, lấy group cần cho render nodes.
- `broker.py`: thêm profile `torch-gpu`/`auto`, `--gpu-device`, `--gpu-memory-mib`, `--cdi-dir`; default vẫn tabular. Khóa thiết bị trong thư mục socket; broker dùng chung GPU phải dùng chung vùng khóa.
- Probe container trước khi mở socket; dùng CDI `--device=<qualified name>`. Giữ network none, non-root UID 65532, read-only/cap-drop, CPU/PID/no-swap. Torch profiles RAM 4 GiB, GPU job trần 900 giây.
- Probe cleanup theo nhãn riêng; lỗi cleanup phải chặn service. Cancel/shutdown/reconcile kế thừa luồng cũ.
- Ping trả profile/backend/Torch version/budget, không trả GPU UUID/host path/group id. Client kiểm profile/capability trước khi quảng bá.
- `transport.py`, `worker_limits.py`, `isolated.py`, `docker_worker.py`: profile mới, artifact safetensors/preprocessor, probe/watchdog và kiểm thiết bị được cấp.

**Container vẫn chỉ hỗ trợ ModelGraph bảng và chuỗi 1D.** `task_train`/ảnh/audio/NLP của Task Studio còn ngoài wire allowlist. UI giữ chúng ẩn khi worker cô lập. Native Task Studio đã dùng adapter chung nhưng chưa chạy từng backend thật. Không quảng cáo đã có production GPU cho mọi modality.

### Web, artifact và quota

- `Supervisor` lấy profile từ broker để validate/enqueue/execute, không lấy profile từ HTTP client; GPU job cũ không được chuyển sang worker CPU.
- `broker_client` chuyển Torch parent safetensors/preprocessor để evaluate/inference/export. Validate device chỉ áp khi train; export compile dùng `kind='export'` để đọc được source CPU cũ trên GPU worker.
- GPU train result bị kiểm manifest backend/effective device/backend dự kiến, không công bố CPU result như GPU.
- `job_compute.resource` thêm default CPU, giữ schema meta 2. GPU usage lọc riêng; CPU quota vẫn tính tổng compute như trước.
- `NEUROSTUDIO_GPU_SECONDS_DAILY` mặc định 1800, window mặc định 86400. Có GPU 429 và heartbeat dừng job khi hết quota.
- `system/status` có `docker-gpu`, backend, VRAM ceiling/fallback reason/GPU usage. API host không import Torch.

### Installer, locks và giao diện

- `hardware.py`: ngoài NVIDIA còn Linux DRM AMD/Intel, Windows CIM, Apple Silicon. `setup.py` auto chọn runtime, kiểm platform, probe GPU thật trước đổi engine; probe dùng Python `-I`.
- Khóa mới: `torch-rocm.lock`, `torch-xpu.lock`, `torch-xpu-windows.lock`, `torch-mps.lock`.
- `scripts/lock_accelerator_profiles.py` dùng wheel/digest chính thức download.pytorch.org hoặc download-r2.pytorch.org cho Torch/vision/triton; các dependency khác dùng PyPI, không dùng unsafe-best-match. Cả bốn lock đã resolve, **chưa cài/chạy GPU wheel**. Lock có cả core/base requirements đã ghim.
- UI: `deviceOptions.ts`/tests, lựa chọn vendor, giới hạn ordinal được cấp, environment panel, GPU quota, template Torch và nhãn backend.
- **Static chưa khớp những sửa UI cuối.** Build trung gian sinh `Workspace-DWCytWue.js`/`index-q0QAQuiy.js`, sau đó còn sửa source. Phải dựng lại toàn bộ.

## Kiểm thử trung gian

| Lượt | Kết quả | Giới hạn |
|---|---|---|
| Adapter + engine + Torch (`test_accelerators`, `test_engine_pipeline`, `test_local4b_tasks_and_torch`) | **34 passed**, 35,79 giây | Trước các sửa broker/quota/setup/UI cuối; fake GPU là test hợp đồng, CPU Torch thật. Log `gpu-adapters-fixed.log`. |
| Broker/production/Torch contract/CPU quota | **39 passed, 1 failed, 2 skipped** | Assert cũ coi `torch-gpu` là unknown. Đã đổi thành `torch-unknown` nhưng **chưa chạy lại**. Log `gpu-broker-initial.log`. |
| Node có Bash/PowerShell | **104 passed**, 0 skip | Trước sửa UI cuối. Log `gpu-node-initial.log`. |
| TypeScript/Vite | Build trung gian đạt | Trước sửa UI cuối. Log `gpu-ui-build-fixed.log`. |
| Ruff/diff check | Các lượt trung gian đạt | Chưa có lượt đầy đủ sau sửa cuối. |
| GPU image/container/hardware E2E | **Chưa chạy** | Chưa có image recipe hoàn chỉnh và GPU đích. |

Lỗi trung gian đã sửa: tên pytest `request` bị reserve; test TS phải dynamic import Node như test cũ; generator cần host download-r2 và triton XPU Windows. Không tính lượt lỗi thành pass. Chưa có full-suite/final-head CI cho nhánh GPU.

## Việc cần làm tiếp

### A. Ổn định trước

1. Đọc toàn bộ diff, chạy lại checks mục dưới.
2. Thêm tests CDI discovery/permissions/alias lock, capability negotiation, GPU manifest, startup auto/strict, no fallback, timeout/cancel/restart và orphan cleanup.
3. GPU quota: nhiều account, admission 429, idempotency, queued/cancelled, reset, heartbeat/restart không charge downtime; migration/rollback ledger CPU cũ.
4. Test canonical adapter ↔ compiled runtime, đặc biệt watchdog XPU phải theo đúng project budget.
5. Rà `yaml.safe_load`: lỗi `yaml.YAMLError` chưa được bọc thành lỗi cấu hình ổn định. Không được nuốt lỗi probe cleanup rồi mở worker mới.
6. Rà broker mất/đổi profile. `ImageHealth` hiện chỉ kiểm image; startup/mỗi job có GPU probe nhưng readiness chưa cập nhật ngay khi GPU hỏng giữa các job.
7. Lỗi GPU→CPU profile hiện chặn execute nhưng có thể bị đổi thành `WORKER_UNAVAILABLE` chung; nên giữ lý do rõ.
8. Rà mọi chỗ `docker-cpu`/`cuda`/CPU quota và type/UI mới. Không làm lộ Task Studio production ngoài wire scope.

### B. Đóng gói còn thiếu

1. **`packaging/worker/build.sh` chưa sửa, vẫn chỉ CPU/torch-cpu; chưa có Dockerfile GPU mới.** CLI GPU chưa có image chính thức dùng ngay.
2. Thêm CUDA/CUDA legacy/ROCm/XPU build targets và auto theo hardware/platform. Một image không đồng thời cài các bản Torch CUDA/ROCm/XPU; pin lựa chọn theo node.
3. Kiểm OS libraries, import/kernel, render groups và CDI từng vendor; không chữa lỗi quyền bằng privileged hoặc wildcard devices.
4. Khi rewrite requirements sang wheel local, xử lý cả hai domain PyTorch, decode tên wheel và giữ hash/markers. Không cài GPU wheel vào venv CPU đang dùng.
5. MPS chỉ native macOS ARM64. AMD Windows/DirectML chưa triển khai. Cần runbook, rollback, cập nhật RFC/DOCKER_CPU/PRODUCTION cũ.
6. Cài extra `gpu-broker` cho broker/CI cần đọc CDI YAML; CI hiện chưa được bổ sung extra này.

### C. Nghiệm thu

- Full Python/Node/build, wheel mới, UI từ wheel, CPU Docker và Torch CPU không hồi quy, auto→CPU bằng container thật.
- Driver GPU opt-in thật: hai account, manifest GPU thật, dữ liệu riêng, OOM/budget/cancel/timeout/restart, không còn container/context; không skip rồi ghi pass.
- Nếu thêm self-hosted workflow: manual, runner do operator quản lý; không chạy mã PR không tin cậy với quyền Docker/GPU. Chưa có workflow GPU mới.
- Báo ma trận hardware/OS/runtime đã chạy/chưa chạy. Không giả effective device. Không gọi allocator fraction/watchdog là hard VRAM partition: XPU không có setter, watchdog có thể overshoot; hard boundary cần MIG/partition được xác minh.
- Sau kiểm tra phần đã làm: commit/push từng phần, mở PR và attach vào chat. Không tự Approve hoặc gán nhãn production GPU đã nghiệm thu từ unit CPU.

## Lệnh khởi đầu

```bash
cd /workspace/NeuroStudio-LAILA
git status -sb
git log -3 --oneline
git diff --stat
uv run --no-sync ruff check src tests scripts hatch_build.py
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run --no-sync pytest -q \
  tests/test_accelerators.py tests/test_engine_pipeline.py \
  tests/test_local4b_tasks_and_torch.py tests/test_worker_broker.py \
  tests/test_production.py tests/test_web4_torch_worker_contract.py \
  tests/test_web2_compute_quota.py
PATH=/workspace/scratch/powershell:$PATH npm test --prefix apps/web
npm run build --prefix apps/web
git diff --check
```

Không `uv sync` tùy tiện vì sẽ gỡ Torch/UMAP cài thêm. Build static xong mới build wheel, không chạy đồng thời:

```bash
uv build --wheel --out-dir /workspace/scratch/gpu-dist
uv pip install --python .venv-wheel/bin/python --no-deps --reinstall /workspace/scratch/gpu-dist/*.whl
uv pip check --python .venv-wheel/bin/python
```

Prompt để copy: [NEXT_AGENT_PROMPT.md](NEXT_AGENT_PROMPT.md). Đọc bàn giao này trước các mốc lịch sử #198/#201.
