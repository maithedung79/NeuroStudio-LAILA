# GPU WIP · đợt ổn định sau bàn giao

**Cập nhật 20/12/2026:** native NVIDIA/Windows đã đạt 8/8 trên RTX 3050 Laptop 4 GiB,
CUDA 11.8, mã `4ceb0d5`; xem [báo cáo đã đối chiếu](GPU_NATIVE_ACCEPTANCE_20261220.md).
Build targets theo vendor, readiness nền và bộ Windows/Linux portable cũng đã có;
xem [hướng dẫn hiện tại](GPU_ACCEPTANCE.md). Chưa phải bản phát hành GPU production;
Linux/container/nhiều account và ROCm/XPU/MPS còn cần phần cứng thật.

Phần dưới là **snapshot lịch sử** khi tiếp tục từ `02c96b4`, tại các mốc
`7434192` (CDI và hợp đồng broker), `66b234b` (kiểm loại tài nguyên hai chiều).
Không dùng các dòng "chưa có" ở snapshot này để phủ nhận tiến độ mới bên trên.
PR draft: [#203](https://github.com/maithedung79/NeuroStudio-LAILA/pull/203).

## Đã sửa

- CDI vẫn nhận selector ordinal sau khi gộp alias về UUID. Các alias dùng cùng khóa theo device nodes; discovery vẫn ưu tiên UUID bền vững.
- CDI YAML sai cú pháp trả `GPU_CDI_YAML` ổn định, không đưa nội dung YAML vào thông báo lỗi công khai.
- Job đã xếp hàng sẽ thất bại rõ bằng `WORKER_PROFILE_CHANGED` nếu broker đổi giữa CPU và GPU. Chặn cả GPU→CPU fallback và CPU→GPU chạy ngoài admission/quota GPU. Operator đổi profile xong cần gửi lại job để áp quota đúng. Supervisor giữ nguyên lý do thay vì đổi thành `WORKER_UNAVAILABLE` chung.
- CI cài extra `gpu-broker` để thực sự chạy kiểm thử YAML trên Linux.
- Thêm tests quyền/symlink CDI, chọn/khóa alias, startup auto/strict, cleanup probe, capability/privacy, GPU manifest, quota nhiều tài khoản/idempotency/reset/cancel và đổi profile.
- Regression dùng runtime được compiler sinh cùng allocator XPU mô phỏng: budget do compiled training đặt phải được watchdog canonical quan sát. Đây chỉ là kiểm hợp đồng, không phải GPU thật.
- Mở rộng kiểm crash/downtime accounting cho cả CPU/GPU; xác nhận ledger CPU cũ sau migration vẫn là CPU.

## Bằng chứng

Cloud Linux x86-64 mới, Python 3.12.14, Torch 2.8.0+cpu, torchvision 0.23.0+cpu, PyYAML 6.0.3. PyTorch không phát hiện accelerator. Venv, image và log của phiên trước không có trong môi trường mới này.

| Kiểm tra | Kết quả | Phạm vi |
| --- | --- | --- |
| Ruff / git diff --check | Đạt | Source và tests |
| Nhóm Python khởi đầu trong handoff | 74 passed, 2 skipped | Trước các sửa cuối của đợt này; skip cần worker image |
| Nhóm adapter/CDI/broker/quota mới | 56 passed | CPU và hợp đồng accelerator mô phỏng |
| Quota + broker cũ | 19 passed, 1 skipped | Tại `7434192`; Docker được chạy riêng bên dưới |
| Regression sau sửa profile hai chiều | 85 passed, 1 skipped | Tại `66b234b`: hợp đồng GPU mới, adapter, quota, broker cũ và production |
| Node | 103 passed, 1 skipped | Thiếu PowerShell; Bash đã chạy |
| TypeScript / Vite / guide build | Đạt | Dựng lại toàn bộ static; không phát sinh diff asset tracked |
| Wheel, cài sạch bằng locks, pip check | Đạt | Build/cài lại sau `66b234b`; đối chiếu byte broker/supervisor/adapter với source |
| Smoke wheel đã cài | Đạt | Train Iris CPU; asset nhúng khớp source |
| Trình duyệt từ wheel | Đạt | Chromium 156, wheel tại `7434192`: draft/conflict/recovery, CSV import/train/compare/export, backup/restore/retrain; không tạo offline ZIP |
| CPU Docker build | Đạt | Image cuối: `sha256:b632e1f15380ee50b754c902a8dddfc2ef26f889ff2cec2d656122c8589dd48e` |
| CPU broker recovery | 1 passed | Container CPU thật; không có GPU/CDI phần cứng |
| Full Python suite | 633 passed, 5 skipped | 473,50 giây; snapshot `7434192`, trước sửa profile hai chiều tại `66b234b`; sửa sau có nhóm hồi quy 85 passed/1 skipped riêng |

Log trung gian nằm trong `/workspace/NeuroStudio-LAILA/work/`. Lượt full đầu: 597 passed, 5 skipped, 14 failed; cả 14 lỗi là `UPGRADE_DISK_SPACE` ở tests nâng cấp cạnh nhau sau khi Docker build khiến đĩa chỉ còn khoảng 942 MiB. Dọn cache build và image CPU cũ do chính phiên này tạo giúp khôi phục khoảng 3,9 GiB; chạy lại toàn bộ 26 tests nâng cấp đều đạt. Giữ image CPU mới nhất; không xóa WIP hay artifact từ phiên trước.

## Còn lại

Các mục chưa làm trong [GPU_MULTI_VENDOR_HANDOFF.md](GPU_MULTI_VENDOR_HANDOFF.md) vẫn áp dụng:

- Chưa có recipe/build target Docker GPU và auto theo vendor/platform. `packaging/worker/build.sh` vẫn chỉ nhận CPU và Torch CPU.
- Readiness GPU giữa các job cần thiết kế tránh block dashboard bằng kernel probe dài hoặc đua với job/cleanup đang chạy.
- Chưa kiểm Torch CPU container, startup auto→CPU bằng container thật, tạo offline ZIP mới, cross-browser và CI trên head cuối.
- Chưa cài/chạy wheel GPU, build image GPU hay nghiệm thu CUDA/CUDA legacy/ROCm/XPU/MPS bằng driver/phần cứng thật. Không cài GPU wheel vào venv CPU.
- OOM/budget/cancel/timeout/restart/orphan GPU context trên hai tài khoản thật vẫn chưa chạy. Fraction/watchdog không phải phân vùng VRAM cứng.
- Task Studio ảnh/audio/NLP production vẫn ngoài wire allowlist; không mở/quảng cáo dựa trên tests này.

Giữ PR ở draft. Không merge, Approve, đóng issue nghiệm thu hoặc tính test phần cứng bị skip là đạt.

## Chạy lại trong môi trường này

Venv source là `.venv`, venv wheel sạch là `work/wheel-env`. Dùng `uv run --no-sync` sau khi cài Torch/UMAP. Lượt full chạy lại giới hạn thêm `NUMBA_NUM_THREADS=1` để tránh dùng quá nhiều CPU Cloud:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1 uv run --no-sync pytest -q
npm test --prefix apps/web
npm run build --prefix apps/web
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu uv run --no-sync pytest -q tests/test_broker_recovery.py
TMPDIR="$PWD/work" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
  uv run --no-project --python 3.12 --with playwright==1.62.0 \
  python -u tests/browser/local_journey.py --python work/wheel-env/bin/python --chromium /usr/bin/chromium
```

Browser run không có `--offline-zip`, nên không chứng minh tạo/tải được ZIP offline mới. Kiểm dung lượng trước build wheel/image và trước tests nâng cấp dùng dung lượng thật; phải còn đủ reservation do upgrade planner tính.
