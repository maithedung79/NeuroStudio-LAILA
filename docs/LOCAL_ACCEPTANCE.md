# Ma trận nghiệm thu bản cục bộ (Local Mode Acceptance Matrix · `#49`–`#68`)

- **Nhánh tích hợp:** `feat/49-thedung-local-complete` (tách từ `main` tại `13c8305`, mở 1 PR chờ review — **không merge, không tự đóng issue**)
- **Môi trường kiểm chứng tự động:** Windows 11 x64 (`i7-8650U`, 15.9 GB RAM, Intel UHD 620 — chỉ CPU), `Python 3.12.10`, `uv`, `Node.js` auth tests (`42/42`), Playwright `1.62.0` (`Chromium 151.0.7922.34`, `Firefox 153.0`, `WebKit 26.5`), và virtualenv cô lập `.venv-torch-cpu` (`torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`).

---

## 1. Bảng đối chiếu chi tiết theo Issue (`#49`–`#68`)

| Issue | Phạm vi | Commit chính | Bằng chứng kiểm thử tự động đã chạy | Trạng thái |
| --- | --- | --- | --- | --- |
| **#49** | Epic tổng hợpLocal 1–5 (`--local`, loopback-only, không đăng nhập) | `e863696` → `5677a9d` | Toàn bộ 20 issue được triển khai theo lộ trình Local 1–5; zero `/api/v1/auth/*` request ở `--local`. | Đã xong phần kỹ thuật (chờ review + sign-off) |
| **#50** | Tách import CSV/ảnh khỏi tạo nhầm Iris; retry `PermissionError` Windows | `e863696` | `npm test` (42/42), Ruff clean, Chromium `tests/browser/local_import.py`. | Đã xong & kiểm thử |
| **#51** | Onboarding bảng, tìm kiếm/nhân bản, khôi phục version/thùng rác, lưu bước làm việc | `1ba154f`, `5677a9d` | `tests/test_local2_tabular.py`, Chromium `tests/browser/local_tabular_e2e.py` (`PASS #51` + khởi động lại server giữ nguyên state). | Đã xong & kiểm thử |
| **#52** | CSV UTF-8 BOM, tiếng Việt có dấu, target nằm giữa, kiểm tra split regression/classification & chỉ-train | `1ba154f` | `tests/test_local2_tabular.py` (chứng minh Imputer/Scaler/OneHot/PCA khớp tuyệt đối khi đầu độc val/test), Chromium `local_tabular_e2e.py`. | Đã xong & kiểm thử |
| **#53** | Báo lỗi validation graph trực tiếp tới từng `node_id` & chặn run lỗi | `1ba154f` | `test_53_graph_validation_pinpoints_node_ids_and_blocks_runs`, `test_validation_and_compiler.py` (4/4), Chromium `local_tabular_e2e.py`. | Đã xong & kiểm thử |
| **#54** | Provenance lượt chạy, Retry run, idempotency, cảnh báo so sánh lệch dataset/split/metric | `1ba154f` | `tests/test_local2_tabular.py`, Chromium `local_tabular_e2e.py` (Run 3 đổi seed → cảnh báo lệch khi so sánh với Run 2). | Đã xong & kiểm thử |
| **#55** | Dự đoán 1 mẫu trên UI (`TabularPredict`) và xuất ZIP Python khớp CLI `inference.py` | `1ba154f` | `test_54_and_55_inference_validation_and_standalone_export_parity`, Chromium `local_tabular_e2e.py` (`UI==CLI`). | Đã xong & kiểm thử |
| **#56** | Đóng gói offline (`tabular`/`analysis`/`cpu`), `--no-deps` cho `engine-analysis.lock`, bootstrap kiểm tra SHA-256/OS/quyền ghi/đĩa | `5f27e7f`, `d51c12d` | `tests/test_local3_install_and_backup.py` (5/5), `tests/ops/local_launch.py`, bundle smoke trong CI matrix. | Đã xong & kiểm thử (trên 1 máy) |
| **#57** | Backup ZIP có SHA-256 UI, khôi phục staged nguyên tử + `_replace_retry` Windows, giữ nguyên kho cũ | `5f27e7f`, `d51c12d` | `tests/test_local3_install_and_backup.py` (5/5 gồm ENOSPC/corrupt/interrupt/read-only & đường dẫn tiếng Việt), `local_journey.py` trên Firefox 153.0 & WebKit 26.5. | Đã xong & kiểm thử |
| **#58** | Exploration Studio (KMeans/DBSCAN/Agglomerative + PCA/t-SNE/UMAP), cảnh báo `UMAP_REQUIRED`, xuất Python | `ecfc44c` | `tests/test_local4a_exploration_learning.py`: 4/4 pass cả khi thiếu UMAP lẫn với `umap-learn 0.5.7` thật; Chromium `tests/browser/local_4a_e2e.py`. | Đã xong & kiểm thử |
| **#59** | Học cùng LAILA song ngữ VI/EN, gắn nhãn offline/cần mạng, quiz không lộ đáp án, lưu tiến độ bền vững | `ecfc44c` | `test_curriculum_bilingual_integrity_and_offline_flags`, Chromium `local_4a_e2e.py`. | Đã xong & kiểm thử |
| **#60** | ModelGraph PyTorch: `Reduce*` `dim` âm, đồng bộ Data Lab/Linear/Input, resume epoch checkpoint, fallback khi thiếu PyTorch | `d51c12d` | `tests/test_local4b_tasks_and_torch.py`: `test_60_layers...`, `test_60_to_65_api_torch_fallback...` (`.venv` không PyTorch) + `test_60_torch_graph_layers_resume_and_export` (`torch 2.8.0+cpu` thật). | Đã xong & kiểm thử (CPU) |
| **#61** | Phân loại ảnh (MobileNetV3 offline, `.webp`/`.bmp`, `PRETRAINED_UNAVAILABLE`) & Tái tạo ảnh (ConvAE/VAE, MAE/PSNR) | `d51c12d` | `test_61_image_classification_and_reconstruction_cpu` (`torchvision 0.23.0+cpu`, standalone `inference.py` khớp API). | Đã xong & kiểm thử (CPU) |
| **#62** | Phân vùng U-Net (binary kể cả kênh mask `LA` + 3-lớp indexed mask, verify trước `getextrema`) & Detection Faster R-CNN (gồm ảnh 0 vật thể) | `d51c12d` | `test_62_segmentation_and_detection_cpu` (`torch 2.8.0+cpu` + standalone `inference.py` trả `original_boxes` & `label_names`). | Đã xong & kiểm thử (CPU) |
| **#63** | Văn bản tiếng Việt (UTF-8 BOM + NFC/NFD, BiGRU/Transformer offline, Causal/Seq2seq GRU không rỗng, ẩn `peft` khỏi export non-LoRA) | `d51c12d` | `test_63_vietnamese_text_classification_and_generation_cpu` (chuẩn UTF-8 stdout trên Windows + standalone export). | Đã xong & kiểm thử (CPU) |
| **#64** | Phân loại âm thanh (WAV PCM 16-bit mono/stereo 4–96 kHz, ≤30s, `audio_audit`, `SpectrogramCNN` & export) | `d51c12d` | `test_64_audio_classification_cpu` (`AUDIO_FORMAT`, `AUDIO_LENGTH`, mono 8 kHz + stereo 16 kHz + standalone `inference.py`). | Đã xong & kiểm thử (CPU) |
| **#65** | Chuỗi thời gian (chia tuần tự thời gian 70/15/15 không trộn, scaler fit chỉ trên train, `SERIES_INPUT`, Linear/GRU forecaster & export) | `d51c12d` | `test_65_time_series_train_only_scaler_and_export_cpu` (chứng minh đầu độc val/test `1e6` không đổi mean/std của `series_scaler`, CLI khớp API `< 1e-5`). | Đã xong & kiểm thử (CPU) |
| **#66** | Tiếp cận (skip link `#main-content`, `textarea:focus-visible`, khôi phục focus dialog, độ tương phản status/legend, bọc bảng ngang `.table-scroll`, responsive 320px/1440px, 3 theme Light/Dark/High-Contrast) | `16ec153`, `5677a9d` | `tests/browser/local_a11y_and_help.py` pass trên **Chromium 151.0**, **Firefox 153.0**, **WebKit 26.5**; `tests/browser/local_journey.py` pass 11/11 trên **Firefox 153.0** & **WebKit 26.5**. | Đã xong & kiểm thử (giả lập viewport) |
| **#67** | Tài liệu vận hành cục bộ & báo lỗi an toàn (che đường dẫn workspace/home/`Users` trong `/api/v1/system/diagnostics`, sửa điều hướng Guide/Breadcrumb) | `16ec153`, commit 7B | `tests/test_local5_diagnostics_and_a11y.py` (2/2 pass), `docs/LOCAL.md`, `local_a11y_and_help.py`. | Đã xong & kiểm thử |
| **#68** | Kịch bản thử nghiệm người dùng mới & bảng tổng hợp nghiệm thu trước review | Commit 7B | `docs/NOVICE_USABILITY_SCRIPT.md`, `docs/LOCAL_ACCEPTANCE.md`, `docs/WEB_TEST_REPORT.md`, `docs/HANDOFF.md`. | Đã chuẩn bị tài liệu (chờ chạy với người dùng thật) |

---

## 2. Kết quả kiểm thử đã quan sát trực tiếp

- **Frontend unit tests & build (`f56e892`):** `npm test --prefix apps/web` đạt **42/42**; `tsc --noEmit && vite build` biên dịch thành công **2427 module** (`16.68s`), `src/neurostudio/static/index.html` (`630` byte) và toàn bộ tệp bundle trong `src/neurostudio/static/assets/` dùng line ending **LF**.
- **Pure-Python & toàn bộ `pytest` trên `.venv` (khi không có PyTorch, `f56e892`):**
  - `ruff check src tests scripts`: **All checks passed** (`exit 0`).
  - `pytest -v` (toàn bộ 216 ca): **205 passed, 11 skipped, 0 failed** trong **169.57s** (11 ca skip thuộc PyTorch CPU, Docker worker và Linux broker).
  - `pytest tests/test_local5_diagnostics_and_a11y.py`: **2 passed** (`redacted: true`, che `<workspace>` & `<home>`).
- **Wheel + Offline Bundle + Web E2E CI matrix (`f56e892`):**
  - Build `neurostudio-0.0.1b1-py3-none-any.whl`, cài sạch vào `.venv-wheel` với hai lockfile (`--require-hashes`), `uv pip check` **27 gói tương thích**.
  - `tests/ops/local_launch.py` (từ source `startup=67.5s` và từ offline bundle ZIP `115.1 MB`, `startup=67.5s` kèm restart offline): **PASS**.
  - Chromium `151.0` `tests/browser/local_journey.py --python .venv-wheel\Scripts\python.exe --offline-zip`: **PASS đủ 12/12 bước** (gồm tạo gói offline ZIP từ UI ở 320px).
  - Chromium `151.0` `tests/browser/web_journey.py --python .venv-wheel\Scripts\python.exe`: **PASS toàn bộ** (kèm chế độ `--local` tách kho và 0 lỗi browser / 0 HTTP 5xx).
- **Cô lập PyTorch CPU + UMAP (`.venv-torch-cpu`: `torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`):**
  - `pytest tests/test_local4b_tasks_and_torch.py tests/test_local4a_exploration_learning.py -v`: **13 passed, 0 failed, 0 skipped** trong **99.36s** (ghi nhận trên code `d51c12d`, phần sửa sau đó trong `16ec153`–`f56e892` không đổi logic `engine/tasks.py` hay `engine/exploration.py`).
- **Đa trình duyệt Playwright `1.62.0` (`Chromium 151.0.7922.34`, `Firefox 153.0`, `WebKit 26.5`):**
  - `tests/browser/local_a11y_and_help.py`: **PASS** trên cả **Chromium**, **Firefox**, và **WebKit** (toàn bộ 9 màn hình cục bộ, VI/EN, Light/Dark/High-Contrast, 1440px & 320px không tràn ngang, skip link, Escape dialog, import CSV, kiểm tra JSON diagnostics không lộ home path/dữ liệu CSV).
  - `tests/browser/local_journey.py`: **PASS** đủ 12/12 bước trên **Chromium 151.0** (`f56e892` + `--offline-zip`), đủ 11/11 bước trên **Firefox 153.0** (`16ec153`) và **WebKit 26.5** (`5677a9d`).
  - `tests/browser/local_tabular_e2e.py`: **PASS** trên **Chromium 151.0.7922.34** (`5677a9d`).

---

## 3. Hạng mục chưa thể tự kiểm chứng trên máy hiện tại (cần phần cứng hoặc con người)

Các mục dưới đây được tách riêng để người review biết rõ phạm vi còn lại trước khi phê duyệt hoặc chốt phát hành:

1. **Huấn luyện PyTorch CUDA trên GPU NVIDIA thật:** Máy kiểm thử chỉ có **Intel UHD 620** (CPU-only `torch 2.8.0+cpu`), không có GPU NVIDIA rời nên chưa kiểm tra thực tế thực thi CUDA, quản lý VRAM, hay `requirements-gpu.txt` với GPU vật lý.
2. **Thử nghiệm chuyển máy thật sự không có Internet (second air-gapped PC):** Đã kiểm chứng logic kiểm tra checksum/OS/disk/bootstrap và `UV_OFFLINE=1` trên cùng máy Windows; chưa sao chép vật lý sang một máy thứ hai hoàn toàn tách mạng.
3. **Điện thoại vật lý & trình duyệt Safari thật trên macOS/iOS:** Đã kiểm thử bằng **WebKit 26.5** trên Windows và viewport **320×568**, chưa thử thao tác cảm ứng trên thiết bị di động hoặc Safari trên phần cứng Apple.
4. **Buổi thử nghiệm người dùng mới (Novice Usability Pilot · `#68`):** Kịch bản 6 nhiệm vụ, tiêu chí đạt và mẫu ghi nhận đã viết sẵn tại [docs/NOVICE_USABILITY_SCRIPT.md](NOVICE_USABILITY_SCRIPT.md), chưa tổ chức thử nghiệm với học sinh/người dùng thật.
5. **Review PR, kiểm tra cuối và sign-off phát hành:** PR giữ nguyên trạng thái mở chờ con người review, không tự merge hay đóng issue `#49`–`#68`.
