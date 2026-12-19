# Kết quả kiểm thử web

> Mới nhất: [nghiệm thu #133/#134/#142–#144, Build ID `e00a0b7d5a77`](ACCEPTANCE_133_144_20261219.md). 583 Python đạt/5 skip hạ tầng, 102 Node đạt, hồi quy Chromium local/history/CSV/account đạt. Kết quả tích hợp/ZIP bên dưới thuộc bản dựng trước.

> Cập nhật 19/12/2026: bản tích hợp #198 đã nhận #200 và giữ các sửa engine/nâng cấp. Xem [trạng thái hiện tại và đối chiếu 34 issue](INTEGRATION_STATUS_20261219.md) trước các mốc lịch sử bên dưới.

## #199 · đường dẫn literal sau khôi phục

Mã sản phẩm `39d466e`: 96 Node với Bash/PowerShell thật, 36 backend liên quan, bốn ca restore Chromium có mất phản hồi/reload đạt. Layout 1440/320 px và wheel/static đạt. [Chi tiết, lệnh chạy và giới hạn Windows](RESTORE_SHELL_ARGUMENTS_199.md).

## Phase 4 · kiểm tra cục bộ cho #110

Trên Debian 13 x86-64, thử wheel tích hợp `0.0.1b1+b467e7a845ed` và wheel trước `0.0.1b1+9c7437ec05b1`, Python 3.12.14 với httpx 0.28.1 trong hai môi trường thử. [Kịch bản tải](../tests/ops/load_rehearsal.py) dùng loopback, dữ liệu tổng hợp và hộp thư bộ nhớ.

- Với 3 tài khoản × 2 vòng, hoàn tất trong 9,2 giây, 6 lượt lưu, 21 sự kiện SSE và 0 HTTP 5xx. Độ trễ lưu trung vị 16,49 ms, tối đa 47,38 ms. Thời gian chờ trung vị 3,187 giây, tối đa 4,252 giây.
- Mô phỏng mất broker vẫn đọc và lưu được dự án. Tính toán mới nhận 503, số lần chuyển sang chạy trên web bằng 0. Readiness trở lại 200. Quay lui qua hai wheel khôi phục đúng hai phiên bản và vô hiệu phiên đăng nhập cũ.
- [Bài đầy đĩa](../tests/ops/disk_full.py) trong hai tmpfs 16 MiB và 1 MiB nhận ENOSPC cho cả sao lưu và khôi phục, dọn sạch đầu ra, giữ nguyên đầu vào và khôi phục đúng từng byte khi thử lại.

**Chưa chốt vận hành web.** Đo lại trên staging theo [PRODUCTION.md](PRODUCTION.md), gồm hai UID tách biệt, HTTPS, SMTP, lịch chạy timer thực tế, cgroup v2, gián đoạn được phép và thời gian phục hồi. Giữ #110 và #108 mở đến khi có bằng chứng.

## Diễn tập Linux #110 · 17/12/2026

Debian 13 x86-64, Python 3.12.14, mã ứng dụng `ebad099`. Bốn unit backup và ops-check qua `systemd-analyze verify` với venv gắn ở `/opt/laila/venv` trong namespace tạm. [disk_full.py](../tests/ops/disk_full.py) trên tmpfs 16 MiB và 1 MiB gây ENOSPC thật khi sao lưu và phục hồi. Cả hai lần thư mục đích sạch, đầu vào nguyên vẹn và lần thử lại khớp từng byte.

[load_rehearsal.py](../tests/ops/load_rehearsal.py) chạy loopback 3 tài khoản × 2 vòng trong 9,92 giây, 6 lần lưu, 21 sự kiện SSE, 0 HTTP 5xx. Độ trễ lưu p50/p95 là 35,06/56,68 ms, chờ hàng đợi 2,552/3,615 giây. Mất broker được mô phỏng, quay lui trên cùng bản dựng.

**Broker từ chối khởi động đúng thiết kế.** Docker báo cgroup v2. Container yêu cầu 2 CPU, 2 GiB RAM, 0 swap, 128 PID nhưng đọc được `cpu.max=400000 100000`, `memory.max=17179869184`, `memory.swap.max=max`, `pids.max=max`. Probe trả mã 1 và broker với `--require-limits` trả mã 2 trước khi mở socket. Cần máy staging có phân quyền cgroup v2 để kiểm tra lại, chạy [quy trình staging](PRODUCTION.md#diễn-tập-staging-linux-110) với hai UID, timer đang chạy, Nginx và thư SMTP thật.


## Kiểm tra #120 · 17/12/2026

Trên Debian 13, Chromium 156 chạy `tests/browser/local_upgrade.py` với hai wheel `9adb00b` và `172f229`. Khi nâng cấp và quay lui, cả hai phiên bản dự án, lịch sử và khả năng huấn luyện lại đều được giữ. Cả năm kịch bản của `tests/browser/local_import.py` đạt.

- `tests/ops/load_rehearsal.py` với 3 tài khoản giả và 2 lượt mỗi tài khoản ghi nhận 6 lần lưu, p50 13,24 ms và p95 21,38 ms. Thời gian chờ p95 là 3,186 giây. Không có lỗi HTTP 5xx trong bước đo tải.
- Khi ngắt broker, đọc và lưu dự án trả 200, yêu cầu tính toán trả 503, không có lần chuyển sang chạy ML trên máy chủ web. Sau khi khôi phục, trạng thái sẵn sàng trả 200.
- `tests/ops/disk_full.py` trên hai tmpfs 16 MiB và 1 MiB xác nhận cả sao lưu và khôi phục đều giữ nguyên nguồn khi gặp ENOSPC. Lần thử lại khớp từng byte. Hai service và hai timer qua `systemd-analyze --user verify` với đường dẫn wheel thử nghiệm. Cần hoàn thành phần staging của #110.

## Kiểm tra #119 · 17/12/2026

Tại `2e095b5` trên Linux, bộ Python cơ bản đạt 311 bài và bỏ qua 24 bài cần thành phần tùy chọn. Ruff đạt. Chromium 156 tái hiện nút đọc cột vẫn bật khi Docker CPU mất kết nối. Tại `b63cc12`, ca `exploration_features` kiểm tra nút bị khóa khi mất kết nối và bật lại sau phục hồi đã đạt. Cả 77 bài Node, kiểm tra kiểu và Vite đều đạt.

## Kiểm tra Linux cục bộ · 17/12/2026 (#110)

- Trên Debian 13 x86-64, 28 bài thử Docker CPU và broker đạt trong 120,99 giây. Chạy lại bài [đầy đĩa](PRODUCTION.md) với wheel tại `a5286c7` và hai tmpfs 16 MiB, 1 MiB. Cả sao lưu và phục hồi đều trả `ENOSPC`, dọn sạch đích và giữ nguyên mã băm đầu vào. Lần thử lại trên ổ lớn phục hồi đúng từng byte.
- `systemd-analyze --user verify` đạt cho bản sao hai service và hai timer sau khi thay đường dẫn môi trường Python bằng môi trường thử. Máy này không có quyền kiểm tra system manager. Chưa chạy timer thật.
- `verify_limits("neurostudio-worker:cpu")` từ chối xác nhận giới hạn CPU, bộ nhớ, swap và PID. Cần kiểm tra lại `--require-limits` trên staging có cgroup v2, hai UID riêng cho web và broker, HTTPS, SMTP và cảnh báo thật theo [hướng dẫn triển khai](PRODUCTION.md). Chưa đủ bằng chứng để nghiệm thu staging.

## Diễn tập tải đa tài khoản & sự cố Web 2 (`#99`, 16/12/2026)

Chạy trên Windows (`win32`, Python `3.12.10`, SQLite + tiến trình worker loopback, dữ liệu tổng hợp giả, kho tạm, hộp thư bộ nhớ — không đại diện phần cứng Linux/Docker sản phẩm):

- **Tải đồng thời 4 tài khoản** (`uv run --no-sync python tests/ops/load_rehearsal.py --accounts 4 --iterations 3`): hoàn tất trong **`24.42s`** với `http_5xx = 0`, `12/12` lượt lưu dự án đạt (`p50 = 35.98 ms`, `p95 = 112.58 ms`, `max = 112.58 ms`), `4/4` lượt nhập CSV + huấn luyện tabular luân phiên (`queue_wait p50 = 7.73 s`, `p95 = 12.255 s`, `28` sự kiện SSE) và `4/4` ZIP tài khoản hợp lệ.
- **Mất broker giữa chừng:** `/health/live` giữ `200`, `/health/ready` chuyển `503`, đọc/lưu dự án giữ `200`, toàn bộ tác vụ tính toán mới nhận `503 WORKER_UNAVAILABLE`, `host_ml_fallback_calls = 0`, hàng đợi giữ tác vụ chờ và phục hồi về `200` khi broker trở lại.
- **Đầy đĩa & quay lui:** giả lập `ENOSPC` trong `backup_workspace`/`restore_workspace` không để lại tệp dở và giữ nguyên nguồn/SHA-256 ZIP; quay lui bản snapshot trước nâng cấp sang thư mục mới bảo toàn 2 phiên bản dự án, tiến độ học và vô hiệu hóa cookie phiên cũ.

## Kiểm thử đầy đủ Local 1–8 (`#49`–`#68`, `#76`–`#90`) trên `fix/local-issues`

## Kiểm thử 40ed883

[Ứng dụng trên PR #91](https://github.com/maithedung79/NeuroStudio-LAILA/commit/40ed8838859658817f1952b5f44b12a5548d4ac4) đạt [Application checks](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49772922018) trên Ubuntu và Windows. Các phép thử bổ sung dưới đây chạy trên Linux x86-64, Python 3.12.14, Node 24 và Chromium 156.0.8078.79 qua Playwright 1.62.0. Dữ liệu thử ở kho tạm trên loopback.

| Phạm vi | Kết quả quan sát |
|---|---|
| Giao diện | `npm test --prefix apps/web` đạt 42/42. `npm run build --prefix apps/web` qua TypeScript và Vite, `git status --porcelain -- src/neurostudio/static` trống. |
| Python | `ruff check src tests scripts` đạt. `python -m pytest -q -rs` với cấu hình cơ bản đạt 245, bỏ qua 12 bài cần UMAP, PyTorch hoặc Docker và broker. Cùng bộ thử với UMAP 0.5.7, PyTorch 2.8.0 CPU, torchvision 0.23.0 CPU, worker Docker và broker riêng đạt 257/257. |
| Cài đặt | `uv build --wheel` và `uv pip check` trên bản cài sạch xác nhận 27 gói tương thích. `tests/ops/local_launch.py` chạy từ mã nguồn và với `--bundle` trỏ tới ZIP 168,5 MB tải qua giao diện. Cả hai huấn luyện Iris và CSV, khởi động lại ngoại tuyến và giữ lịch sử. |

### 11 kịch bản Chromium đạt

Chạy các tệp trong [tests/browser](../tests/browser/) với `--python` trỏ tới Python của bản cài wheel. Môi trường cơ bản giữ nguyên ca thiếu UMAP. Riêng bài dự báo dùng môi trường có PyTorch CPU.

- `local_journey.py` với `--offline-zip` trỏ tới tệp mới, `local_tabular_e2e.py` và `local_import.py` kiểm tra bản nháp, tệp tải xuống, nhập CSV, huấn luyện, khôi phục và đối chiếu dự đoán với Python đã xuất.
- `local_upgrade.py` dùng `--previous-python` của `main` ở `13c8305`. Đã nâng cấp và quay lui bằng bản sao tương ứng, kiểm tra quyền sở hữu, lịch sử và huấn luyện lại.
- `local_extensions.py`, `local_4a_e2e.py` và `local_task_runs.py` kiểm tra dự đoán lô, sổ thí nghiệm, phân cụm, chọn đặc trưng, phản hồi đến muộn và cấu hình dự báo trong ZIP. Với báo cáo A4, Chromium chặn `file://` nên bài thử nạp nội dung HTML đã lưu vào trang ngoại tuyến để kiểm tra.
- `local_a11y_and_help.py`, `web_journey.py`, `queue_journey.py` và `auth_handoff.py` kiểm tra bàn phím, giao diện Việt và Anh, khung nhìn hẹp, tài khoản, đổi phiên và hàng đợi.

**Ca ngoài bộ thử** · Một lượt Iris KMeans và PCA vẫn có 150 điểm khi đọc theo mã. Sau 199 tác vụ dự đoán mới, lượt đó còn trong danh sách. Sau 200 tác vụ mới và khởi động lại, giao diện báo trống. Xem cách tái hiện và tiêu chí sửa tại [#105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105).

**Giới hạn** · Nguồn tải Firefox và WebKit trả HTTP 403. Kết quả đa trình duyệt bên dưới thuộc bản cũ. Vẫn cần kiểm tra trên máy thứ hai ngắt mạng, GPU, điện thoại và Safari thật, cùng buổi thử của người mới theo [kế hoạch](MASTERPLAN.md).

---

## Mốc 15/12/2026 · Kiểm thử Local 1–8 (`#49`–`#68`, `#76`–`#90`) trên `fix/local-issues`

Kiểm chứng toàn diện trên nhánh `fix/local-issues` (từ `f00f2d4` + `5d496ea` khôi phục `feature_dtypes` cho export sklearn cũ `#82` + `04800e2` mở rộng kiểm tra A11y/320px cho các bảng Local 6–8 `#66` + `af59907` ngắt request/timer/SSE khi `pagehide` cho WebKit `#66`; chi tiết theo từng issue xem [ma trận nghiệm thu cục bộ](LOCAL_ACCEPTANCE.md)).

- **CI GitHub Actions (Ubuntu + Windows):** [Run `49589865671`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49589865671) đạt trên cả `ubuntu-latest` và `windows-latest` ở `50ba1ff` (lượt CI mới cho PR trên SHA cuối của `fix/local-issues` được chạy tiếp sau khi mở PR).
- **Frontend Node tests & build (`af59907`):** `npm test --prefix apps/web` đạt **42/42** (`1.16s`); `tsc --noEmit && vite build` biên dịch **2435 module** (`9.67s`), `src/neurostudio/static/` khớp chuẩn line ending `LF`.
- **Lint & Python base (`.venv`, Python `3.12.10` không PyTorch):**
  - `ruff check src tests scripts`: **All checks passed** (`exit 0`, tại `af59907`).
  - `pytest -v` (`04800e2`): **220 passed, 11 skipped, 0 failed** trong **113.77s** (11 skip thuộc PyTorch CPU, Docker worker và Linux broker), gồm `test_local2_tabular.py` (9/9), `test_experiments.py`, `test_offline_readiness.py`, `test_restore_files.py`.
- **Wheel sạch + Offline Bundle + Launch (`#56`, `#57`):**
  - Build `neurostudio-0.0.1b1-py3-none-any.whl`, cài vào venv tạm với `core-runtime.lock` + `engine-base.lock` (`--require-hashes`), `uv pip check` **27 gói tương thích**.
  - `tests/ops/local_launch.py` (`04800e2`): **PASS** từ mã nguồn (`startup=37.4s`) và từ gói ZIP offline (`--bundle`, `115.2 MB`, `startup=36.3s`) kèm restart offline.
- **Trình duyệt E2E trên wheel sạch (Playwright `1.62.0`, Chromium `151.0.7922.34`):**
  - `tests/browser/local_journey.py` (`af59907`): **PASS 15/15** (`130.4s`); chạy kèm `--offline-zip` (`04800e2`): **PASS 16/16 mốc** (gồm tạo ZIP offline ở 320px).
  - `tests/browser/local_extensions.py` (`af59907`): **PASS 10/10** (`120.3s`, `#54`, `#80`, `#85`–`#90`).
  - `tests/browser/web_journey.py` (`af59907`): **PASS 11/11** (`53.5s`, chế độ tài khoản + tách kho `--local`, 0 lỗi browser / 0 HTTP 5xx).
  - `tests/browser/local_import.py` (`04800e2`): **PASS 5/5** (`63.9s`, cả chế độ local & account).
  - `tests/browser/local_tabular_e2e.py` (`04800e2`): **PASS 3/3** (`60.6s`, `#51`–`#55`, `#78`, `#84`).
  - `tests/browser/local_4a_e2e.py` (`04800e2`): **PASS 3/3** (`35.8s`, `#58`, `#59`, `#88`).
  - `tests/browser/local_upgrade.py` (`04800e2`): **PASS 3/3** (diễn tập Nâng cấp từ wheel `main@13c8305` lên `fix/local-issues` và Quay lui về `main@13c8305`, bảo toàn kho nguồn, `owner_id IS NULL`, lịch sử, tiến độ học và huấn luyện lại).
- **Đa trình duyệt (Chromium `151.0.7922.34`, Firefox `153.0`, WebKit `26.5` trên `af59907`):**
  - `tests/browser/local_a11y_and_help.py` (gồm `.dataset-library`, `.offline-readiness`, `.restore-file` ở 1440px VI & 320px EN): **PASS** trên **Chromium**, **Firefox**, và **WebKit**.
  - `tests/browser/local_journey.py`: **PASS 15/15 với 0 `pageerror`** trên **Chromium 151.0** (`130.4s`), **Firefox 153.0** (`139.0s`), và **WebKit 26.5** (**2/2 lượt chạy liên tiếp đều PASS 15/15, 0 `pageerror`**).
- **Cô lập PyTorch CPU + UMAP (venv tạm: `torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`):**
  - `pytest tests/test_local4b_tasks_and_torch.py tests/test_local4a_exploration_learning.py tests/test_offline_readiness.py -v`: **17 passed, 0 failed, 0 skipped** trong **176.99s** (gồm toàn bộ assert mới của `c410cf6` cho `#60`).
- **Chưa kiểm chứng trên phần cứng/con người thật:** GPU NVIDIA CUDA vật lý, máy thứ hai thật sự tách mạng, điện thoại thật / Apple Safari vật lý, buổi thử người dùng mới (`#67`), và sign-off nghiệm thu cuối (`#68`).

## Hoàn thiện Local 1–5 (`#49`–`#68`) trên `feat/49-thedung-local-complete`

Triển khai toàn bộ lộ trình Local 1–5 trên nhánh `feat/49-thedung-local-complete` (tách từ `main` ở `13c8305`; đối chiếu từng issue và giới hạn phần cứng xem [ma trận nghiệm thu cục bộ](LOCAL_ACCEPTANCE.md) và [hướng dẫn chạy cục bộ](LOCAL.md)).

- **Frontend Node tests & build (`f56e892`):** `npm test --prefix apps/web` đạt **42/42**, `tsc --noEmit && vite build` biên dịch **2427 module** (`16.68s`). `src/neurostudio/static/index.html` (`630` byte) và toàn bộ asset băm dùng line ending **LF**.
- **Python & toàn bộ bộ test (`.venv`, Python `3.12.10` trên `f56e892`):**
  - `ruff check src tests scripts`: **All checks passed** (`exit 0`).
  - `pytest -v` (toàn bộ 216 ca): **205 passed, 11 skipped, 0 failed** trong **169.57s** (11 skip thuộc PyTorch CPU, Docker worker và Linux broker), gồm `test_local5_diagnostics_and_a11y.py` (2/2) và `test_worker_routes_and_datasets_are_owned`.
- **Wheel + Offline Bundle + Account Web CI matrix (`f56e892`):**
  - `dist/neurostudio-0.0.1b1-py3-none-any.whl` cài vào `.venv-wheel` (`--require-hashes`), `uv pip check` 27 gói tương thích.
  - `tests/ops/local_launch.py` pass cả nguồn (`startup=67.5s`) lẫn `--bundle` (`bundle=115.1 MB, startup=67.5s`) với restart offline.
  - `tests/browser/local_journey.py --offline-zip` pass **12/12 bước** và `tests/browser/web_journey.py` pass toàn bộ trên Chromium `151.0.7922.34`.
- **PyTorch CPU + UMAP cô lập (`.venv-torch-cpu`: `torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`, `d51c12d`):**
  - `tests/test_local4b_tasks_and_torch.py` + `tests/test_local4a_exploration_learning.py`: **13 passed, 0 failed, 0 skipped** trong **99.36s** — bao phủ ModelGraph PyTorch + resume checkpoint, MobileNetV3 offline, ConvAutoencoder/VAE, U-Net binary (`LA` mask) & 3-lớp, Faster R-CNN (gồm ảnh 0 box), tiếng Việt UTF-8 BOM/NFC/NFD (BiGRU, Transformer, Causal GRU, Seq2seq GRU), Audio WAV mono/stereo `SpectrogramCNN`, Chuỗi thời gian (scaler fit chỉ trên train, Linear/GRU forecaster), UMAP thật và parity CLI `inference.py` độc lập ngoài repo.
- **Đa trình duyệt Playwright `1.62.0` (`Chromium 151.0.7922.34`, `Firefox 153.0`, `WebKit 26.5`):**
  - `tests/browser/local_a11y_and_help.py`: **PASS** trên **Chromium**, **Firefox**, và **WebKit** (9 màn hình `--local`, VI/EN, Light/Dark/High-Contrast, 1440px & 320px không tràn ngang, skip link `#main-content`, Escape drawer khôi phục focus, CSV import, kiểm tra JSON diagnostics không lộ home path/dữ liệu CSV).
  - `tests/browser/local_journey.py`: **PASS** đủ 12/12 bước trên **Chromium 151.0** (`f56e892` + `--offline-zip`), đủ 11/11 bước trên **Firefox 153.0** (`16ec153`) và **WebKit 26.5** (`5677a9d`).
  - `tests/browser/local_tabular_e2e.py`: **PASS** trên **Chromium 151.0** (`5677a9d`).
- **Chưa kiểm chứng trên phần cứng thực tế / con người:** GPU NVIDIA CUDA (máy chỉ có Intel UHD 620), máy thứ hai thật sự tách mạng, điện thoại thật / Apple Safari vật lý, và buổi thử nghiệm người dùng mới (kịch bản ở [NOVICE_USABILITY_SCRIPT.md](NOVICE_USABILITY_SCRIPT.md)).

## Kiểm tra lại PR #48 ở `87eeaaf`

[CI trên Ubuntu và Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49460307060) đạt trên cả hai hệ điều hành, gồm Chromium, ZIP tải từ giao diện, huấn luyện Iris và mở lại ngoại tuyến. So sánh thư mục static với bản dựng chỉ chạy trên Ubuntu.

Lần chạy lại trên Linux với Python 3.12 và Chromium 156 dùng kho tạm riêng. Ruff đạt, `pytest -q -rs` có **188 đạt, 3 bỏ qua** (hủy qua Docker, phục hồi broker và broker Linux), một cảnh báo AnyIO từ Starlette. **42/42** bài Node đạt. Tạo wheel, cài bằng hai tệp khóa CPU và chạy `uv pip check` thành công. `tests/browser/local_journey.py` trên wheel đạt các bước bản nháp, nhân bản, so sánh CSV, chạy Python xuất ra và huấn luyện lại sau phục hồi. Lần chạy tại máy này không dùng `--offline-zip`.

### Nhập CSV từ trang chủ

**Lỗi còn mở, ưu tiên [Local 1](MASTERPLAN.md#nhập-đúng-dữ-liệu).** Bài CSV của CI gọi API để nhập và tạo dự án. Thử thêm qua nút **Nhập CSV** bằng Chromium 156 trên Linux với hai wheel riêng của `7d0bfe2` (main trước PR) và `87eeaaf`. Hai phiên bản cho cùng kết quả dưới đây. Đây là phép thử bổ sung ngoài CI.

Mở `--local` với thư mục dữ liệu rỗng mới cho từng ca. Chọn tệp từ trang chủ, đợi tác vụ kết thúc hoặc báo lỗi, tải lại trang rồi kiểm tra danh sách dự án và `project.data.dataset_id` trong phản hồi `GET /api/v1/projects`.

| Tệp thử | Kết quả thực tế trên cả hai phiên bản |
|---|---|
| `x,y,target` và 120 dòng số, mỗi dòng gồm `i`, `i % 7`, `i % 2` với `i` từ 0 đến 119 | Nhập thành công, một dự án ở phiên bản 2 trỏ tới mã dữ liệu vừa nhập. |
| Tệp CSV 0 byte | Báo `EMPTY_DATASET` trước khi tạo tác vụ. Vẫn còn một dự án “Phân loại dữ liệu của tôi” ở phiên bản 1 dùng `iris`. |
| Ba dòng lần lượt là `x,y,target`, `1,2,"3` và `4,5,6` | Tác vụ `FAILED` với `ParserError`. Thông báo đang nhập vẫn hiện cùng lỗi. Sau tải lại vẫn còn dự án dùng `iris`. |

Trong lúc chờ sửa, sau khi nhập lỗi hãy kiểm tra tên bộ dữ liệu ở bước **Dữ liệu** trước khi huấn luyện. Nếu thấy Iris, nhập lại tệp hợp lệ và kiểm tra cột đích.

## PR #48 · Kiểm thử bản cá nhân trên Windows và Ubuntu

[Application checks](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49458851676) của [`b711d39`](https://github.com/maithedung79/NeuroStudio-LAILA/commit/b711d39) đạt trên cả `windows-latest` và `ubuntu-latest`. Bước Chromium trên Windows đã qua sau khi mã thử dùng UTF-8 cho dữ liệu trong môi trường cô lập.

- **Bản nháp.** Kiểm tra mất phản hồi sau khi ghi và trường hợp tab khác lưu khi hộp thoại khôi phục đang mở. Khi hết chỗ lưu, người dùng vẫn tải được JSON từ cảnh báo ở chiều rộng 320 px mà không ghi đè phiên bản mới hơn.
- **CSV.** Huấn luyện hai cấu hình trên dữ liệu giả, so sánh kết quả, chạy suy luận bằng mã Python đã xuất, kiểm tra SHA-256 của bản sao lưu và huấn luyện lại sau khi khôi phục vào kho mới.
- **Cài đặt.** Chạy Chromium với wheel đã cài, kiểm tra ZIP tải từ giao diện và cấu hình của từng gói. Thử trình khởi động trong đường dẫn có dấu và khoảng trắng, huấn luyện Iris rồi mở lại với cache riêng và uv ở chế độ ngoại tuyến.

Theo [báo cáo Linux của PR #48](https://github.com/maithedung79/NeuroStudio-LAILA/pull/48), 187 bài Python và 42 bài Node đạt, 3 bài cần Docker hoặc broker được bỏ qua. Chế độ ngoại tuyến của uv chưa chứng minh toàn bộ máy bị ngắt mạng. Lần chạy trên chỉ xác nhận `b711d39`. So sánh SHA của các lần chạy sau với đầu PR trước khi gộp.

## Nhân bản sau khi lưu thất bại

Trên `f8be60a`, sau khi đổi tên và ngắt PUT, nút **Xuất dự án → Nhân bản dự án** gửi POST tạo bản sao từ tên cũ rồi xóa bản nháp. Bài thử hồi quy thất bại ở bước kiểm tra PUT phải đi trước POST.

Trên `c5604d1`, Chromium 156 với wheel cài mới đã xác nhận khi PUT tiếp tục thất bại, bản nháp còn mở và danh sách dự án không đổi. Thử lại khi có kết nối, dự án gốc tăng đúng một phiên bản. Sau khi tải lại, bản sao có tên mới và cấu hình khớp bản gốc. Chạy từ gốc kho với Playwright và Python đã cài wheel cùng extra `engine` trong `WHEEL_PYTHON`.

```bash
python tests/browser/local_journey.py --python "$WHEEL_PYTHON" --chromium /usr/bin/chromium
```

Linux đạt 187 bài Python, bỏ qua 3 bài cần Docker hoặc broker. 42 bài Node, Ruff, TypeScript, Vite, kiểm tra phụ thuộc wheel và `tests/ops/local_launch.py` đều đạt.

## Cài đặt Windows và khôi phục bản nháp

Windows ở `e0cc8bd` lỗi Get-FileHash trong Windows PowerShell. Sau khi chuyển sang .NET, [CI của f8be60a](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49447158094) đạt trên Ubuntu và Windows, gồm cài từ mã nguồn, huấn luyện CPU và mở lại ngoại tuyến. Trên Chromium 156 với wheel, tests/browser/local_journey.py đã thử ngắt PUT, tải JSON, lưu lại, tải lại tab, sửa trong tab khác và tạo bản sao tại 320 px. Không có lỗi trang, HTTP 5xx hay yêu cầu tới API tài khoản.

## Khởi động bản cá nhân · 15/12/2026

Linux x86-64, Python 3.12, uv 0.7.8 và 0.13.9. Chạy `uv run --no-sync python tests/ops/local_launch.py` với đường dẫn có dấu và khoảng trắng. Iris hoàn tất, khởi động lại với UV_OFFLINE=1 giữ nguyên dự án và kết quả. Thử thêm với `--bundle` trên ZIP đã giải nén. Bổ sung --no-bin khi uv hỗ trợ để không cài liên kết Python vào PATH người tạo gói.

## Bàn giao trước khi gộp PR #42 · 15/12/2026

Tại `08991ed`, [CI](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49444351263) đạt trên Ubuntu và Windows. Linux có image CPU mới và broker riêng đạt **190/190** bài trong 133,89 giây. Không đặt biến Docker, đạt 187 bài và bỏ qua 3 bài trong 25,38 giây. Có một cảnh báo AnyIO từ Starlette. Kiểm thử nâng cấp từ `a4f4b05` qua Nginx với bốn tài khoản giả đạt 256/256 yêu cầu trong 0,63 giây, P95 14,9 ms. Kiểm tra sai chủ, hạn mức, mất broker, khôi phục ZIP 90.155 byte, chạy lại CSV và đọc kho cũ qua --local đều đạt. Các giới hạn máy thử bên dưới vẫn áp dụng.

## Tích hợp công việc nhóm sau `bb16102` · 15/12/2026

Trước sửa #25, cả hai trường hợp ngắt giao dịch đều còn thay đổi bảng users hoặc chỉ mục. Sau sửa, 42 bài Python trong [nhóm kiểm thử tập trung](TEAM_ISSUES.md#kiểm-thử-tập-trung) đều đạt. Ruff toàn kho và uv lock đạt. 42 bài Node đạt, TypeScript và Vite tạo lại static không có diff. Cài wheel vào môi trường mới, uv pip check đạt. Chromium 156 chạy `auth_handoff.py` thành công với đăng ký thật, đối chiếu index và 6 tệp build. Dữ liệu và ảnh thử được tạo trong thư mục tạm riêng.

## Cài lại, nâng cấp và phục hồi sau `3074371` · 15/12/2026

Đã chạy theo [lệnh #46](#lệnh-chạy-lại-46) trên Linux, Python 3.12.14, Chromium 156, Nginx 1.26.3 và Docker 29.9.2. Chỉ dùng thư mục tạm mới, tài khoản giả, loopback và hộp thư thử. Mã ứng dụng của wheel ở `905cf46`. Commit `3074371` chỉ đổi bootstrap, CI và tài liệu.

| Hạng mục | Kết quả lần này |
|---|---|
| Wheel | Bản cơ sở và bản kèm engine cài riêng, cả hai đạt `uv pip check`. SHA-256 wheel thử `3215fec01f8d6e82353813aeeee64a4ad898f8ffefcca2d5b4fd25a9e513fb8c`. Image CPU `sha256:aab7c537081eb04935abdb443be021f966112c72c5b264d48927d0a734e80098`. |
| Python | `pytest -q -ra --durations=10` với hai biến Docker và broker đạt 187/187 trong 123,80 giây. Bài mất broker, hủy và khôi phục sau khi dừng đột ngột đều đạt. Bỏ hai biến, `pytest -q -rs` đạt 184 và bỏ qua đúng 3 bài trong 22,56 giây. Cả hai lần có một cảnh báo API AnyIO cũ từ Starlette TestClient. |
| Nâng cấp | Dùng `git archive a4f4b05` để dựng wheel cũ. Quay lui được bằng bản sao trước nâng cấp. Bốn tài khoản mới không thấy dự án cũ. `--local` đọc đúng ID, lịch sử và tiến độ cũ. |
| HTTPS | 4 tài khoản, 256/256 yêu cầu thành công trong 1,11 giây, 231,1 yêu cầu/giây. P50 13,7 ms, P95 45,3 ms, P99 63,0 ms. Các bộ kiểm thử khác cùng chạy trên máy. Đây là mẫu ngắn trên loopback, không dùng để định cỡ máy chủ. |
| Cô lập | Web chạy qua bubblewrap không có Docker CLI hoặc socket runtime. Sai chủ nhận 403, vượt hạn mức nhận 413. Readiness 200 → 503 → 200 khi ngắt và nối lại broker. Huấn luyện Iris, gửi lại cùng khóa và tải ZIP qua broker thật đều đạt. |
| Khôi phục | ZIP 90.182 byte, từ chối sai SHA và đích có sẵn. Khôi phục trong 0,12 giây. Đối chiếu tài khoản, lịch sử, tiến độ và ZIP từng byte, chạy lại CSV. [Thử hết đĩa](PRODUCTION.md#diễn-tập-hết-chỗ-khi-sao-lưu-và-phục-hồi) ghi trên tmpfs 1 MiB báo ENOSPC, dọn sạch cả hai đích, thử lại trên tmpfs 16 MiB đạt. |
| Trình duyệt | Chromium, desktop 1440 px, điện thoại mô phỏng 390 và 320 px. Đã qua kiểm thử form, hàng đợi, SMTP STARTTLS và TLS trực tiếp với CA thử, xác minh, đặt lại, thay email, đăng xuất mọi phiên, đóng tài khoản, dọn dữ liệu và phục hồi nút chạy sau sự cố. |
| Giới hạn | Cgroup v2 driver `none`. Probe trong container thực đọc CPU `400000 100000`, RAM `17179869184`, swap và PID `max`. Broker với `--require-limits` từ chối mở socket. Các bài Docker dùng broker thử riêng. PID 1 không phải systemd. Chưa thử hai UID dịch vụ thực, tên miền, thư thật, thiết bị vật lý hoặc máy đích. |

## Kiểm tra bản cài và CI sau `905cf46`

`ruff check .` trước sửa báo E702, E701 và E402 tại scripts/bootstrap.py. Sau sửa đạt. Chạy `bash start.sh --help` hai lần trong bản sao sạch có dấu cách trong đường dẫn đều thành công. Node 22 và 24 đạt 42/42, TypeScript và Vite đạt, static không đổi. `pytest -q tests/test_{auth_routes,project_writes,owner_guard,owned_lists,ownership_migration,week4_auth_integration}.py` đạt 34/34. Hai unit qua systemd-analyze verify trong bubblewrap với đường dẫn wheel tạm và docker.service mô phỏng.

## Sao lưu ngoại tuyến sau `17495e1` · #46

Trên Linux, tạo CSV giả trong `datasets/trial`, đặt quyền thư mục 000. Bản cũ xuất ZIP chỉ có DB và manifest. Sau sửa, lệnh thất bại và không để lại ZIP. Trả quyền 700 và thử lại, đọc được đúng byte CSV. Bài mô phỏng lỗi trên mọi nền tảng thất bại trước sửa và đạt sau sửa. `pytest -q tests/test_maintenance.py tests/test_storage_and_backup.py` đạt 10/10. Ruff src/tests và uv lock đạt.

## Mốc mã nguồn `e11db86`

- Linux với Docker và broker thử nghiệm riêng đạt **186/186** trong 173,40 giây. Lệnh dùng `NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu NEUROSTUDIO_TEST_BROKER=/run/laila-test/worker.sock uv run --no-sync pytest -q -ra --durations=10`. Thay đường dẫn socket theo fixture. Bài mất broker, hủy và khôi phục sau khi dừng đột ngột đã qua.
- Không đặt hai biến môi trường trên, `uv run --no-sync pytest -q -rs` đạt 183 bài trong 26,09 giây và bỏ qua 3 bài cần Docker. Cả hai lần có cùng một cảnh báo API cũ của AnyIO trong Starlette TestClient.
- `uv lock --check` và `uv run --no-sync ruff check src tests` đạt. Wheel được cài vào hai môi trường riêng với và không có extra `engine`. `uv pip check` đạt cho cả hai. Lệnh `bash start.sh --help` từ bản sao nguồn sạch đã khởi tạo đủ 15 gói cơ sở.
- Giao diện tại `95666cb` đạt 42 bài Node, kiểm tra kiểu và build Vite. Chromium chạy hết `web_journey.py` ở cả ba chế độ subprocess, Docker trực tiếp và broker riêng. Firefox và WebKit đã qua các kịch bản ghi ở bảng dưới. Không có thay đổi giao diện sau các lần chạy này.

## Kiểm tra phát hành sau `cbe0ed0` · #43–#46

Lần chạy ngày 14/12/2026 dùng Linux, Python 3.12.14, Chromium 156.0.8078.79, Nginx 1.26.3 và Docker 29.9.2. Máy chủ web cài wheel từ bản dựng Vite trong một môi trường mới chỉ có phụ thuộc cơ sở. Chạy Docker từ broker riêng. Python điều khiển trình duyệt và môi trường dùng `--local` tách biệt. Tất cả dữ liệu do kịch bản tạo, SMTP chỉ nhận địa chỉ `example.org` trong bộ nhớ. Không kết nối dịch vụ đang phục vụ người dùng.

| Bài kiểm tra | Kết quả |
|---|---|
| Nâng cấp và quay lui | Cài wheel từ main `a4f4b05`, tạo dự án hai phiên bản và bài học. Phục hồi bản sao trước nâng cấp vào thư mục mới, mở lại được bằng wheel cũ. Sau nâng cấp, bốn tài khoản mới không thấy dự án đó, `--local` vẫn đọc được đúng ID, nội dung và tiến độ cũ. |
| Quyền và giới hạn | Bốn tài khoản đã xác minh. Truy cập sai chủ nhận 403. Cấm sao lưu máy qua tài khoản và từ chối sao lưu khi web đang chạy. Mức thử 4 MiB và 96 tệp. Gửi tệp vượt dung lượng nhận 413, không phát sinh lượt chạy hoặc thay đổi mức dùng. Kiểm tra số tệp và ghi đồng thời ở `tests/test_account_storage.py`. |
| Tải thử HTTPS | Bốn phiên song song, mỗi phiên 64 yêu cầu gồm dự án, lịch sử, tài nguyên, bài học, dữ liệu, dung lượng và hồ sơ. 256/256 thành công trong 0,86 giây, khoảng 298 yêu cầu/giây. P50 12,5 ms, P95 22,4 ms, P99 29,5 ms, tính theo thứ hạng gần nhất. Gồm 32 lượt ghi tiến độ. Không tính đăng nhập, SMTP hoặc thời gian huấn luyện. Mẫu ngắn trên loopback, không dùng để cam kết năng lực phục vụ. |
| Sự cố và phục hồi | Tạm bỏ liên kết tới socket của riêng máy thử. Liveness 200, readiness từ 200 sang 503 rồi về 200. Gửi tác vụ nhận 503, không thêm công việc. Xem được dự án, giao diện tự bật lại nút chạy. Sau đó nhập CSV, train Iris, gửi lại cùng khóa và tải ZIP thành công. |
| Sao lưu | Kiểm tra SHA-256 ngoài và từng tệp. Từ chối sai mã và đích đã có. ZIP mẫu 90.171 byte được khôi phục vào thư mục mới trong 0,06 giây. Đăng nhập hai người, đối chiếu lịch sử, bài học, quyền tải và từng byte của ZIP. Chạy lại phân tích CSV bằng Docker sau khôi phục. |
| Giao diện và thư | Nginx kiểm tra cú pháp rồi chạy thật trên loopback. SMTP STARTTLS và TLS trực tiếp dùng CA tạm. Chromium kiểm tra email, đổi mật khẩu, xóa có xác nhận và thông báo [dịch vụ CPU tạm dừng](../assets/screenshots/accounts/cpu-offline-mobile.png). Kiểm tra các chiều rộng 1440, 390 và 320 px bằng viewport Chromium. |
| Ranh giới dịch vụ | Bubblewrap ẩn Docker CLI và socket runtime khỏi web. Kiểm tra `systemd-analyze verify` với đường dẫn wheel cục bộ và unit Docker thay thế trong không gian tạm. Chưa chạy systemd thật hay tách hai UID trên máy triển khai. |
| Tài nguyên thật | Docker rootless VFS, cgroup v2 driver `none`. Yêu cầu 2 CPU, RAM 2 GiB, swap 0, 128 PID. Trong container đọc được CPU `400000 100000`, RAM `17179869184`, swap và PID `max`. Kiểm tra `--require-limits` đã từ chối mở socket trên máy này. Các bài Docker còn lại dùng chế độ thử nghiệm. **Chưa đủ điều kiện phục vụ người dùng thật trên máy này.** |

### Trình duyệt và sự cố broker

Kịch bản tại `d7fe88f` dùng Playwright 1.62. Chromium dùng tệp thực thi hệ thống. Firefox và WebKit dùng bản Playwright cho Linux. Với WebKit, máy thử nạp các thư viện Debian tạm từ thư mục thử, kiểm tra liên kết động và chạy được MiniBrowser. Trên máy khác cài các phụ thuộc chuẩn của Playwright. Chưa thử Safari trên thiết bị Apple, GPU hoặc điện thoại vật lý.

| Kịch bản | Chromium 156 | Firefox 153 | WebKit 26.5 |
|---|---|---|---|
| `web_journey.py` với wheel và engine CPU | Đạt | Đạt | Đạt |
| `auth_handoff.py` chặn gửi trùng, bỏ kết quả cũ, xác nhận phiên | Đạt | Đạt | Đạt |
| `queue_journey.py` hàng đợi 3 chỗ, đổi VI/EN và hủy | Đạt | Đạt | Đạt |
| `account_lifecycle.py --production` qua HTTPS, web không có Docker, broker thật | Đạt STARTTLS và TLS trực tiếp | Đạt TLS trực tiếp | Đạt STARTTLS |

`web_journey.py` còn đạt với Chromium dùng `--worker-socket` trên wheel chỉ cài phụ thuộc web. Đối chiếu index và 6 tài nguyên, chạy hai tài khoản, hai tab, desktop và mobile, huấn luyện, holdout, tải ZIP, phiên bản xung đột, dữ liệu cá nhân, khởi động lại, hết hạn và `--local`. Không ghi nhận lỗi JavaScript chưa xử lý hoặc 5xx trong các hành trình này.

`tests/test_broker_recovery.py` dùng socket riêng và worker Docker thật. Một tác vụ chờ dữ liệu đã hết thời gian theo cấu hình. Broker mới dọn container của broker thử vừa dừng đột ngột trước khi nhận việc mới. Lần dừng có kiểm soát trả trạng thái `shutdown`. Hết bài không còn container nào của fixture. Lần chạy riêng mất 41,91 giây.

```bash
python3 -m playwright install chromium firefox webkit
for browser in chromium firefox webkit; do
  for script in auth_handoff queue_journey web_journey; do
    python3 "tests/browser/$script.py" --browser "$browser" --python "$ENGINE_PYTHON"
  done
done
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu uv run --no-sync pytest -q tests/test_broker_recovery.py
```

Đặt `ENGINE_PYTHON` trỏ tới đường dẫn Python tuyệt đối của môi trường cài wheel kèm extra `engine` và bỏ hai biến `NEUROSTUDIO_TEST_*` trước vòng lặp trình duyệt. Khi dùng Chromium của hệ thống có thể thay `--browser chromium` bằng `--chromium /usr/bin/chromium`. Lệnh email bên dưới nhận cùng tùy chọn trình duyệt.

### Lệnh chạy lại #46

Chuẩn bị wheel và image theo [hướng dẫn triển khai](PRODUCTION.md), thêm Nginx, OpenSSL, bubblewrap và Chromium vào máy thử Linux có hỗ trợ user namespace. Dùng Python điều khiển với `httpx==0.28.1` và `playwright==1.62.0`. Đặt đường dẫn tuyệt đối tới hai môi trường cài đặt. Tạo wheel cũ từ một thư mục riêng bằng `git archive a4f4b05`, cài vào môi trường `OLD`. Dùng `NEW` cho wheel hiện tại. Dùng broker mới chỉ dành cho thử nghiệm, trong thư mục riêng do broker sở hữu. Chạy từng kịch bản lần lượt để dành riêng một slot CPU.

```bash
export NEUROSTUDIO_TEST_BROKER=/run/laila-test/worker.sock
OLD=/path/to/legacy/bin/python
NEW=/path/to/current/bin/python
python3 tests/browser/production_check.py --legacy-python "$OLD" --python "$NEW" --nginx /usr/sbin/nginx
for mode in starttls ssl; do
  python3 tests/browser/account_lifecycle.py --production --smtp "$mode" \
    --python "$NEW" --nginx /usr/sbin/nginx --chromium /usr/bin/chromium
done
python3 tests/browser/web_journey.py --python "$NEW" --chromium /usr/bin/chromium
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu uv run --no-sync pytest -q
unset NEUROSTUDIO_TEST_BROKER
```

Không bỏ `--legacy-python` nếu cần kiểm tra nâng cấp. Không dùng socket đang phục vụ người khác. Bài tập thử lỗi đổi tên liên kết tạm trong thư mục của bài kiểm tra, giữ nguyên socket thật và dữ liệu ngoài thư mục đó. Xem [các bước cần xác nhận trên máy đích](PRODUCTION.md#trước-khi-mở-dịch-vụ).

## Dịch vụ riêng sau mốc 7731c5c

Kiểm tra trên Linux với Docker 29.9.2, trình điều khiển VFS, Debian Python 3.12 và image dựng lại bằng `bash packaging/worker/build.sh`. Chạy broker như [hướng dẫn](DOCKER_CPU.md), sau đó chạy các lệnh dưới đây.

```bash
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu NEUROSTUDIO_TEST_BROKER=/run/laila/worker.sock uv run --no-sync pytest -q
```

Đạt 143 bài, không bỏ qua bài nào, 110,59 giây. Có một cảnh báo Starlette/AnyIO. Lượt kiểm tra chức năng riêng qua socket chạy xong nhập CSV, phân tích dữ liệu, huấn luyện Iris, đánh giá holdout, dự đoán, kiểm tra chéo và xuất ZIP. Mỗi lượt mất khoảng 4–12 giây trên máy thử này. Có kiểm tra mất kết nối, hủy, từ chối chuyển sang chạy trực tiếp và xác nhận tài khoản thứ hai không tải được ZIP.

## Dung lượng theo tài khoản (#44)

Đã chạy lại lệnh ở trên với cả hai chế độ Docker, 150 bài đạt trong 121,31 giây. Có 7 bài mới về giao dịch SQLite đồng thời, nhập ZIP, đặt chỗ, hủy, dữ liệu liên quan bản sao và phiên bản cũ, bảo toàn tài khoản khác, xóa tệp bị hoãn và giới hạn kết quả trước khi nhận từ broker. `npm test --prefix apps/web` đạt 38 bài. `npm run build --prefix apps/web` thành công.

## Xác minh, khôi phục và đóng tài khoản (#45)

API sau `476d65b` đạt 94 bài tập trung. Bản web có 42 bài Node đạt. Chạy thử API với Nginx 1.26.3 qua HTTPS, SMTP STARTTLS và TLS trực tiếp. Tất cả chứng chỉ thử nghiệm chỉ áp dụng cho 127.0.0.1. Hộp thư trong bộ nhớ chỉ nhận địa chỉ example.org và không gửi ra bên ngoài. Không ghi liên kết vào log.

Trên wheel mới, Chromium kiểm tra đăng ký, xác minh, quên mật khẩu, nhập sai xác nhận, đăng nhập bằng mật khẩu mới và cookie bảo mật. Tạo và chạy Iris qua broker, nhân bản dự án, hủy và xác nhận dọn thùng rác, xóa lịch sử nhưng giữ bản sao, đổi email sau khi mở thư, kết thúc mọi phiên và đóng tài khoản. Một lỗi giao diện giữ trạng thái đăng ký sau xác minh làm mất nút quên mật khẩu đã được sửa. Chạy lại trọn luồng đạt, không có lỗi JavaScript hay HTTP 5xx. Có kiểm tra độ rộng 320, 390 và 1440 px.

```bash
NEUROSTUDIO_TEST_BROKER=/run/laila/worker.sock python3 tests/browser/account_lifecycle.py \
    --python /path/to/wheel/bin/python --nginx /usr/sbin/nginx \
    --chromium /usr/bin/chromium --screenshots /tmp/laila-screens
```

Cần Python chạy Playwright riêng với Python đã cài wheel, OpenSSL và Nginx. Có thể dùng `--smtp ssl` để kiểm tra biến thể SMTP TLS trực tiếp. [Đăng nhập](../assets/screenshots/accounts/login-email-desktop.png) · [Xác minh](../assets/screenshots/accounts/verification-mobile.png) · [Khôi phục](../assets/screenshots/accounts/reset-desktop.png) · [Tài khoản](../assets/screenshots/accounts/account-desktop.png) · [Dung lượng](../assets/screenshots/accounts/storage-mobile.png).

## Kết quả các đợt trước

Kết quả mới hơn cho #3 và #24–#30 nằm ở [bàn giao nhóm](TEAM_ISSUES.md#kết-quả-tích-hợp). Bảng bên dưới ghi lại lần kiểm tra trước đó.

Kiểm tra trên Linux x86-64, Python 3.12.14, Node.js 24.22.3, Playwright 1.62.0 và Chromium 156.0.8078.79. Backend ở `016ae97`, giao diện ở `fed75cf`. Kịch bản Chromium toàn bộ với Docker chạy ở `016ae97`. Sau đó đã chỉnh bố cục Quản lý tác vụ và kiểm tra riêng trên wheel mới. Các bài thử dùng tài khoản và dữ liệu giả. Máy kiểm thử dùng Docker Engine 29.9.2, Nginx 1.26.3 và chứng chỉ HTTPS tự ký chỉ trên loopback. Chưa thử GPU, Windows hay máy chủ Internet.

| Kiểm tra | Kết quả |
|---|---|
| Ruff và CLI | Đạt |
| pytest với SQLite tạm, tài khoản độc lập và worker CPU | 127 đạt, bỏ qua 1 bài hủy Docker khi chưa đặt biến môi trường |
| pytest với `NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu` | 128 đạt, 0 bỏ qua, 0 lỗi |
| Node với AuthClient, biểu mẫu và khởi tạo phiên | 38 đạt, 0 lỗi |
| TypeScript, Vite và wheel | Đạt. `index.html` và cả 6 tệp JS/CSS của máy chủ đã cài trùng từng byte với bản build |
| Chromium trên wheel | Đạt. Không có lỗi JavaScript chưa xử lý hoặc phản hồi HTTP 5xx |
| Màn hình | Luồng chính chạy ở 1440×900 và 390×844. Có kiểm tra bổ sung ở chiều rộng 320 và 768 px |

## Quản lý tác vụ trên thiết bị nhỏ

Trên wheel mới, máy chủ dùng SQLite tạm với worker tạm dừng để giữ nguyên hàng đợi. Ba lượt đầu được nhận, lượt thứ tư bị từ chối. Kiểm tra giao diện VI/EN, không có thanh thông báo che hàng đợi và nút hủy nằm trong khung nhìn 320 và 390 px. Hủy lần lượt ba tác vụ, kiểm tra số chỗ tăng, danh sách trống và bộ lọc tất cả.

## Kết quả bổ sung về máy chủ

- Thử 4 tài khoản với 24 yêu cầu qua 8 luồng, hàng đợi nhận 12 và trả 429 cho 12. Bộ lập lịch lấy đúng 3 vòng, mỗi tài khoản một lượt mỗi vòng. Bài này kiểm tra xếp lịch trong SQLite, không đo tốc độ huấn luyện.
- Kiểm tra cửa sổ giới hạn đăng nhập, đăng ký, đổi mật khẩu, phản hồi Retry-After và hết thời gian chờ. Kiểm tra giới hạn thân yêu cầu trên JSON và multipart khi không có kích thước khai báo, khai báo sai hoặc quá lớn.
- Kiểm thử Docker thật đã nhập CSV, phân tích cột, huấn luyện Iris, đánh giá holdout và xuất ZIP. Tài khoản thứ hai không đọc được tệp. Một bài riêng hủy container đang chạy, kiểm tra container biến mất và chỗ trong hàng đợi được trả lại.
- Nginx đã qua `nginx -t` với hai đường dẫn chứng chỉ thay bằng đường dẫn thử nghiệm. Kiểm tra đăng ký, cookie Secure/HttpOnly/SameSite, từ chối Origin khác và thiếu CSRF, huấn luyện Iris, nhận SSE, nhập CSV và đăng xuất qua HTTPS.
- Khi chạy nhiều bản dựng trên ổ 7,9 GB dùng Docker VFS, máy thử từng hết dung lượng. Sau khi dọn image thử cũ và cache build, đã kiểm tra lại. Ứng dụng kiểm tra đĩa trước khi xếp hàng và khi thực hiện xuất ZIP. Chưa kiểm tra hạn mức đĩa ở cấp hệ thống tệp.

## Kịch bản đã chạy

- Thử mất kết nối khi khởi động và khi đăng nhập, thử lại thành công. Chuyển VI/EN, đổi sáng/tối/tương phản cao, tải lại trang và chuyển tab đăng ký bằng bàn phím. Lỗi nhập liệu và lỗi API đưa tiêu điểm về trường cần sửa. Đăng ký 201, đăng nhập 200, sai thông tin 401, trùng tài khoản 409, dữ liệu quá dài 422.
- Trên cả máy tính và khung nhìn điện thoại, tạo Iris, đổi tên, mở mô hình, huấn luyện scikit-learn bằng worker thật, đánh giá holdout và tải gói Python. Kiểm tra tính toàn vẹn tệp ZIP và sự hiện diện của `model.py`, `train.py`, `evaluate.py`. Trả lời câu hỏi và lưu tiến độ học. Tìm tên tiếng Việt không dấu, nhân bản, chuyển vào thùng rác và khôi phục.
- Tải JSON phiên bản 1. Tab khác vừa lưu phiên bản 3, yêu cầu khôi phục với phiên bản 2 bị từ chối 409. Tải lại lịch sử rồi khôi phục thành phiên bản 4. Giữ bản nháp xung đột dưới dạng bản sao.
- Đổi tên hiển thị đồng bộ giữa hai tab. Tải ZIP tài khoản chứa 3 dự án và 1 bài học, nhập lại thành 3 dự án mới. Kiểm tra mật khẩu hiện tại và kết thúc các phiên sau đổi mật khẩu. Chuyển tài khoản ở một tab, cả hai tab đều rời dữ liệu cũ.
- Tải lại trang, dừng và khởi động lại launcher với cùng thư mục, xác nhận dự án, kết quả holdout và tiến độ còn nguyên. Kiểm tra phiên ngắn 4 giây tự hết hạn. Mở lại bằng `--local` và kiểm tra danh sách cục bộ độc lập.
- Kiểm thử backend còn kiểm tra chuyển đổi SQLite lặp lại và hoàn tác khi lỗi, dữ liệu NULL, 401/403/404/409, quyền xuất tệp, cookie và CSRF, nguồn HTTPS chính xác cùng thao tác bảo trì.

## Chạy lại

Từ thư mục gốc của repository, chuẩn bị môi trường theo [SETUP.md](SETUP.md). Chạy các lệnh sau.

```bash
uv sync --extra engine --extra dev --locked
npm ci --prefix apps/web --no-audit --no-fund
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
uv run --no-sync neurostudio --help
npm test --prefix apps/web
npm run build --prefix apps/web
uv build --wheel
```

Dùng một môi trường Python riêng để cài wheel. Ví dụ Linux dưới đây giữ Playwright bên ngoài môi trường sản phẩm. Trên Windows, thay `.venv-wheel/bin/python` bằng `.venv-wheel\Scripts\python.exe`.

```bash
uv venv .venv-wheel --python 3.12
uv export --locked --extra engine --no-dev --no-emit-project --no-hashes -o .venv-wheel/requirements.txt
uv pip install --python .venv-wheel/bin/python -r .venv-wheel/requirements.txt dist/neurostudio-0.0.1b1-py3-none-any.whl
uv run --no-project --with playwright==1.62.0 python -m playwright install chromium
uv run --no-project --with playwright==1.62.0 python tests/browser/web_journey.py --python .venv-wheel/bin/python --screenshots .venv-wheel/screenshots
```

Lần chạy trên máy kiểm thử dùng Chromium có sẵn với tùy chọn `--chromium /usr/bin/chromium`. Nếu môi trường đã có Playwright, gọi trực tiếp `python3 tests/browser/web_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium`. Kịch bản tự tạo máy chủ trên loopback với cổng trống, dữ liệu tạm và hai tài khoản mẫu. Không cần dùng tài khoản thật hoặc dịch vụ đang chạy.

Có hai cảnh báo từ thư viện phụ thuộc. Starlette sử dụng alias AnyIO đang bị loại bỏ dần và Vite bỏ qua chỉ thị `use client` của XYFlow. Cả hai bước đều hoàn tất. Chưa kiểm thử trên điện thoại vật lý, Safari, GPU, dịch vụ công khai hay máy chủ proxy thực tế. Máy chủ vẫn dùng chung hàng đợi và môi trường thực thi. Xem [phạm vi dùng thử riêng](WEB_ACCOUNTS.md).

Kiểm tra riêng Quản lý tác vụ trên wheel đã cài với Chromium hệ thống.

```bash
python3 tests/browser/queue_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium --screenshots .venv-wheel/screenshots
```

## Chạy thêm chế độ Docker trên Linux

Dùng tài khoản không phải root với Docker cục bộ và Python 3.12 có pip. Làm theo [hướng dẫn worker](DOCKER_CPU.md). Để tránh chồng các bản dựng trên máy ít đĩa, chạy lần lượt.

```bash
bash packaging/worker/build.sh
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu uv run --no-sync pytest -q
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu python3 tests/browser/web_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium
```

## Ảnh từ bản wheel

| Máy tính | Điện thoại |
|---|---|
| [Hàng đợi VI](../assets/screenshots/accounts/queue-desktop.png) | [Hàng đợi EN](../assets/screenshots/accounts/queue-mobile.png) |
| [Đăng nhập](../assets/screenshots/accounts/login-desktop.png) | [Đăng ký](../assets/screenshots/accounts/register-mobile.png) |
| [Dự án gần đây](../assets/screenshots/accounts/projects-desktop.png) | [Tài khoản](../assets/screenshots/accounts/account-mobile.png) |
| [Lịch sử phiên bản](../assets/screenshots/accounts/versions-desktop.png) | [Huấn luyện](../assets/screenshots/accounts/training-mobile.png) |
| [Đánh giá](../assets/screenshots/accounts/evaluation-desktop.png) | [Bài học](../assets/screenshots/accounts/learning-mobile.png) |

![Đăng nhập trên máy tính](../assets/screenshots/accounts/login-desktop.png)
