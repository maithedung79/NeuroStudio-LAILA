# Ma trận nghiệm thu bản cục bộ (Local Mode Acceptance Matrix · `#49`–`#68`, `#76`–`#90`)

## Phase 4 · kiểm tra trước khi chốt SHA phát hành

Trên Debian 13 x86-64, Python 3.12, dùng kho tạm, dữ liệu tổng hợp. Bản tích hợp thử ghép các thay đổi của [#127](https://github.com/maithedung79/NeuroStudio-LAILA/pull/127), [#128](https://github.com/maithedung79/NeuroStudio-LAILA/pull/128), [#130](https://github.com/maithedung79/NeuroStudio-LAILA/pull/130) và [#131](https://github.com/maithedung79/NeuroStudio-LAILA/pull/131) trên nền `209a354`. Build ID xác định nội dung đã thử. Khi chốt ứng viên, ghi lại SHA của main và đối chiếu Build ID trước khi dùng kết quả này.

| Ca | Quan sát | Kết luận |
|---|---|---|
| #56 · tải và chuyển ZIP | Dựng wheel tại `5f28f5e`. Chromium 156 tải ZIP bảng 168,5 MiB ở 320 px, SHA-256 `64926ebf8ab32fb63a320115b2b6d0c5546021e540f74b040fd90d4c99e4c8c5` khớp kết quả job. Cùng ZIP chạy với Python 3.12.16 trong Bubblewrap chỉ có lo. API mở sau 3,4 giây, build `0.0.1b1+aa77ff2e98b7`. Sau khi mở lại, hai dự án và đánh giá Iris, CSV có nhãn tiếng Việt ở cột giữa khớp | Đạt trong namespace Linux |
| #56 · nâng cấp và quay lui | [local_upgrade.py](../tests/browser/local_upgrade.py) từ `0.0.1b1+9c7437ec05b1` sang bản tích hợp `0.0.1b1+b467e7a845ed`, sau đó khôi phục vào thư mục mới với bản trước. Hai phiên bản dự án, hai lượt CSV, tiến độ học, mã băm nguồn, dự đoán và huấn luyện lại khớp | Đạt trên Chromium 156 |
| #66 · bàn phím, giao diện và chẩn đoán | [local_a11y_and_help.py](../tests/browser/local_a11y_and_help.py) đạt trên Chromium 156, Firefox 153 và WebKit 26.5 với bản tích hợp. Kiểm tra mẫu VI/EN, ba chủ đề, Tab, Enter, Escape, khôi phục tiêu điểm, tải chẩn đoán và tràn ngang ở 320/1440 px | Đạt các ca mẫu trên viewport giả lập |
| #67 · người mới | [Kịch bản T1–T7 và phiếu quan sát](NOVICE_USABILITY_SCRIPT.md) đã có. Chưa có người thử trong đợt này | Chưa chạy |
| #68 và #49 · phát hành cá nhân | Cần máy sạch Windows x64 và Ubuntu x86-64 ngắt mạng cho từng profile, đủ trạng thái từng màn hình, Safari, điện thoại thật và kết quả #67 | Chưa đủ bằng chứng |

Để tái hiện #125, dùng một đường dẫn mới cho cả ZIP và tệp SHA-256, đồng thời bảo đảm ổ chứa kho thử còn trống ít nhất 3 GiB. Từ gốc kho với Playwright và biến `WHEEL_PYTHON` trỏ tới Python đã cài wheel tương ứng, chạy các lệnh sau trên Linux.

```bash
python tests/browser/local_journey.py --python "$WHEEL_PYTHON" --offline-zip dist/laila-local.zip
digest=$(cat dist/laila-local.zip.sha256)
bash tests/ops/offline_linux.sh dist/laila-local.zip "$digest"
```

Tệp SHA-256 dùng cho thử nghiệm toàn vẹn nội bộ. Khi chuyển bản cài ra máy khác, lấy mã băm từ kênh tin cậy của bên phát hành.

## Đợt thử #56, #66, #68 · 17/12/2026

Mã ứng dụng `ebad099`, kiểm thử launcher `7600081`, build `0.0.1b1+3b8d1a0528fb`. Linux x86-64, UID 1000, đường dẫn `LAILA thử` và `Kho dữ liệu`. Docker Ubuntu 24.04.5 dùng image `ubuntu:24.04` digest `sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18`. Mỗi lần tạo container mới. Wheel và ZIP chạy với `--network=none`, kiểm tra duy nhất giao diện lo. Trên Debian 13, ZIP chạy trong namespace mạng riêng bằng [offline_linux.sh](../tests/ops/offline_linux.sh).

| Nguồn | MiB | Ubuntu (giây) | Debian (giây) | SHA-256 |
|---|---:|---:|---:|---|
| Mã nguồn, có mạng lần đầu | — | 5,2 | 6,8 | Theo commit |
| Wheel, Python 3.12.14 | 1,02 | 1,74 cài + 1,6 mở | Chạy qua Chromium | `e11012c06b85c37a1300ad3060bc7251ebae4049345b709bab7b10a50d7af0ad` |
| ZIP bảng | 168,5 | 3,8 | 5,2 | `fed9bb65e665dd0f8b068a5a5cb30d04304a5495f84619cc8eefe786a7bfccdb` |
| ZIP phân tích | 212,3 | 3,5 | 4,2 | `76b5c9d0cdb0e6c7cb5fd8f7e02ad463ca9d880ac27c910294970d28b5e1b92e` |
| ZIP CPU | 351,7 | 6,4 | 5,0 | `64f28ba0c9082087e621d6847a414bed31b9f826a7a024b3ae413013629cae7b` |

Thời gian từ lúc chạy launcher đến khi API sẵn sàng, sau giải nén. ZIP dùng Python 3.12.16. Wheel Ubuntu cài từ thư mục wheel có sẵn bằng uv với khóa hàm băm, sau đó gọi `neurostudio --local` qua script tạm. Các ca [local_launch.py](../tests/ops/local_launch.py) đều huấn luyện Iris và CSV tiếng Việt bằng scikit-learn 1.6.1, đóng và mở lại, khớp dự án và kết quả validation của cả hai lượt. Gói phân tích nạp UMAP 0.5.7, gói CPU nạp PyTorch 2.8.0+cpu.

| Luồng trên Chromium 156.0.8078.79, Debian 13 | Kết quả quan sát | Bằng chứng tái chạy |
|---|---|---|
| CSV rỗng, CSV lỗi, thử lại | Tab tới nút đóng lỗi, Enter trả tiêu điểm về Nhập CSV. Không tạo Iris, dữ liệu sau sửa đúng SHA-256 | [local_import.py](../tests/browser/local_import.py) |
| VI/EN, ba giao diện, 320 và 1440 px | Tab trong menu, Escape trả tiêu điểm, Enter tải JSON chẩn đoán ẩn danh | [local_a11y_and_help.py](../tests/browser/local_a11y_and_help.py) |
| Bản nháp, so sánh, xuất và phục hồi | Tải JSON bằng bàn phím, so sánh cùng tập validation, chạy Python xuất ra, kiểm tra hai kết quả phục hồi và huấn luyện lại | [local_journey.py](../tests/browser/local_journey.py) |

Chạy thêm trên Firefox 153.0 và WebKit 26.5 ở Debian 13 với cùng wheel. Cả hai đạt `local_a11y_and_help.py` và ca CSV rỗng, tệp hỏng, sửa, nhập lại và huấn luyện trong `local_import.py`. Firefox cho phép Tab tới vùng cuộn của menu trước khi tới nút đầu tiên. Chromium và WebKit chuyển thẳng tới nút.

Đợt này chưa có máy Windows ngắt mạng, Ubuntu cài trực tiếp, người mới làm T1–T7 hoặc kiểm tra đủ bốn trạng thái trên mỗi màn hình. Cần đo riêng các ca đó trước khi ký #68.


## Kiểm thử lại tại `172f229` · 17/12/2026

Cả ba gói tạo từ wheel `0.0.1b1+5eca2451d539` đã qua `tests/ops/offline_linux.sh` trên Debian 13 x86-64, chỉ có loopback. Mỗi lần thử dùng thư mục trống, huấn luyện Iris và CSV, đóng ứng dụng rồi đối chiếu dự án và lịch sử sau khi mở lại. Đã nạp UMAP 0.5.7 và PyTorch 2.8.0+cpu ở gói tương ứng. Các số đo này chỉ áp dụng cho môi trường cách ly trên máy thử.

| Gói | MiB | Giây khởi động | SHA-256 |
|---|---:|---:|---|
| tabular | 168.5 | 2.3 | `d81167c424e1e55a067001db144a9ccad60c7909c09d0e4ed5a9159afeea22f0` |
| analysis | 212.3 | 2.3 | `9185059c429e39a895d03227c30bc4d691597f6d8c93c339d6e0d412d5883695` |
| cpu | 351.7 | 3.7 | `0b3e74c832084409ef379c2ef328342dc0e82407c4a2e953de9d19f44b749695` |

## Kiểm tra ZIP trong Linux cách ly mạng · 17/12/2026

Trên Debian 13 x86-64, dựng ba ZIP từ wheel tại `a5286c7`, build `0.0.1b1+b7791b9b25c0`. Mỗi lượt dùng một thư mục tạm mới và chỉ có giao diện mạng `lo`. Cả ba đều cài từ ZIP, trả đúng mã bản dựng, huấn luyện Iris và CSV tiếng Việt, giữ cả hai dự án cùng lịch sử sau khi khởi động lại. Đây là thời gian khởi động lần đầu của từng lượt, chưa phải số liệu hiệu năng đại diện.

| Gói | MiB | Giây | Kiểm tra bổ sung | SHA-256 của ZIP đã thử |
|---|---:|---:|---|---|
| tabular | 168,5 | 3,8 | Từ chối mã băm sai trước khi giải nén | `fa231499a4c85f9876500dab5bd9da54d86d65cb91e009787396f8c83a167799` |
| analysis | 212,3 | 6,0 | Nạp UMAP 0.5.7 | `646a1e2bfe6b036f40a266ca2062ba12cf18e77a8b848a93bc674657de5a48b3` |
| cpu | 351,7 | 10,4 | Cộng tensor bằng PyTorch 2.8.0+cpu | `2c8886686db0f060345ee66d08b7e77db7678ea89e078c16b2612aab0441ff7e` |

Để chạy lại trên Linux, cài Bubblewrap với quyền tạo user namespace, chuẩn bị ZIP và lấy SHA-256 tương ứng từ bên phát hành. Mã băm trong bảng chỉ áp dụng cho ba tệp đã thử. Chạy từ gốc kho với đủ RAM cho cả bản giải nén và môi trường cài đặt.

```bash
uv sync --locked --extra engine --extra dev
bash tests/ops/offline_linux.sh "$BUNDLE" "$EXPECTED_SHA256"
```

Vẫn cần thử máy Windows và Ubuntu sạch ngắt mạng (#56), Safari và điện thoại thật (#66), [quan sát người mới](NOVICE_USABILITY_SCRIPT.md) (#67) và xác nhận nghiệm thu (#49, #68). Các bảng sau ghi lại kết quả ở các bản trước.

**Bổ sung ngày 16/12/2026** · Xem [kiểm thử ở `40ed883`](WEB_TEST_REPORT.md#kiểm-thử-40ed883) và [bàn giao PR #91](HANDOFF.md). Các bảng phía dưới giữ kết quả theo commit đã ghi. [Issue #105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105) theo dõi trường hợp danh sách trống khi có 200 tác vụ mới hơn.

- **Nhánh tích hợp hiện tại:** `fix/local-issues` (kế thừa trực tiếp từ `feat/49-thedung-local-complete@88e8501` / PR `#75`, tách từ `main@13c8305`; đã mở PR mới từ `fix/local-issues` → `main` để review — **tuyệt đối không tự merge, không tự đóng PR `#75` hay các issue `#49`–`#90`**)
- **Môi trường kiểm chứng tự động (Windows x64):** Windows 11 x64 (CPU-only, không có GPU NVIDIA), `Python 3.12.10`, `uv 0.7.8`, `Node.js v24.13.1` (`npm test` 42/42), Playwright `1.62.0` (`Chromium 151.0.7922.34`, `Firefox 153.0`, `WebKit 26.5`), và virtualenv tạm cô lập (`torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`).
- **CI đa nền tảng (Ubuntu + Windows):** [Run `49589865671`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49589865671) **PASS** trên `ubuntu-latest` và `windows-latest` tại `50ba1ff` (và kích hoạt kiểm tra PR trên SHA cuối sau khi cập nhật tài liệu này).

---

## 1. Bảng đối chiếu Local 1–5 (`#49`–`#68`)

| Issue | Phạm vi | Commit chính | Bằng chứng kiểm thử tự động đã chạy | Trạng thái |
| --- | --- | --- | --- | --- |
| **#49** | Epic tổng hợp Local 1–5 (`--local`, loopback-only, không đăng nhập) | `e863696` → `88e8501`, `be5bfea` → `af59907` | Toàn bộ 20 issue Local 1–5 được triển khai & kiểm chứng tự động; zero `/api/v1/auth/*` request ở `--local`. | Đã xong phần kỹ thuật (chờ review + sign-off) |
| **#50** | Tách import CSV/ảnh khỏi tạo nhầm Iris; retry `PermissionError` Windows | `e863696`, `28d278a` | `npm test` (42/42), Ruff clean, Chromium `tests/browser/local_import.py` (5/5, cả local & account). | Đã xong & kiểm thử |
| **#51** | Onboarding bảng, tìm kiếm/nhân bản, khôi phục version/thùng rác, lưu bước làm việc | `1ba154f`, `5677a9d`, `67dbd30`, `be5bfea` | `tests/test_local2_tabular.py`, Chromium `tests/browser/local_tabular_e2e.py` (`PASS #51` + khởi động lại giữ nguyên state). | Đã xong & kiểm thử |
| **#52** | CSV UTF-8 BOM, tiếng Việt có dấu, target nằm giữa, kiểm tra split regression/classification & chỉ-train, tôn trọng cột target mẫu | `1ba154f`, `178e167` | `tests/test_local2_tabular.py` (9/9, gồm `test_85_diabetes_uses_the_previewed_target_in_training_and_export`), Chromium `local_tabular_e2e.py`. | Đã xong & kiểm thử |
| **#53** | Báo lỗi validation graph trực tiếp tới từng `node_id` & chặn run lỗi | `1ba154f` | `test_53_graph_validation_pinpoints_node_ids_and_blocks_runs`, `test_validation_and_compiler.py` (4/4), Chromium `local_tabular_e2e.py`. | Đã xong & kiểm thử |
| **#54** | Provenance lượt chạy, Retry run, idempotency, cảnh báo so sánh lệch dataset/split/metric, chống phản hồi về muộn | `1ba154f`, `39502c6`, `5590c6c` | `tests/test_local2_tabular.py`, Chromium `local_tabular_e2e.py` & `local_extensions.py` (`PASS #54 #86`). | Đã xong & kiểm thử |
| **#55** | Dự đoán trên UI (`TabularPredict`) và xuất ZIP Python khớp CLI `inference.py` | `1ba154f`, `7695597`, `6123c4e`, `5d496ea` | `tests/test_local2_tabular.py` (gồm parity & legacy export), Chromium `local_tabular_e2e.py`, `local_journey.py`. | Đã xong & kiểm thử |
| **#56** | Đóng gói offline (`tabular`/`analysis`/`cpu`), `--no-deps` cho `engine-analysis.lock`, bootstrap kiểm tra SHA-256/OS/quyền ghi/đĩa | `5f27e7f`, `d51c12d`, `85b1ece` | `tests/test_local3_install_and_backup.py`, `tests/ops/local_launch.py` (source + `--bundle` `115.2 MB` + offline restart), CI Ubuntu + Windows. | Đã xong & kiểm thử (trên 1 máy) |
| **#57** | Backup ZIP SHA-256, khôi phục staged nguyên tử, bảo toàn ZIP khi xung đột ghi, diễn tập nâng cấp & quay lui wheel thật | `5f27e7f`, `d51c12d`, `10167c6`, `1c4ba7b` | `tests/test_local3_install_and_backup.py`, Chromium `tests/browser/local_upgrade.py` (Nâng cấp `13c8305` → `fix/local-issues` & Quay lui về `13c8305`), `local_journey.py` (Chromium, Firefox & WebKit). | Đã xong & kiểm thử |
| **#58** | Exploration Studio (KMeans/DBSCAN/Agglomerative + PCA/t-SNE/UMAP), cảnh báo `UMAP_REQUIRED` hiển thị 1 lần, mẫu synthetic chống `NaN`, xuất Python | `ecfc44c`, `025b546`, `be5bfea`, `178e167` | `tests/test_local4a_exploration_learning.py` (6/6 với `umap-learn 0.5.7` thật), Chromium `tests/browser/local_4a_e2e.py`. | Đã xong & kiểm thử |
| **#59** | Học cùng LAILA song ngữ VI/EN, gắn nhãn offline/cần mạng, nối sang kiểm tra ngoại tuyến, quiz không lộ đáp án, lưu tiến độ bền vững | `ecfc44c`, `c17d6f9` | `test_curriculum_bilingual_integrity_and_offline_flags`, Chromium `local_4a_e2e.py`. | Đã xong & kiểm thử |
| **#60** | ModelGraph PyTorch: `Reduce*` `dim` âm, khớp số tham số từng lớp, từ chối `cuda:0` khi thiếu GPU, fallback CPU, chặn thiếu RAM, chặn resume không tương thích | `d51c12d`, `f56e892`, `c410cf6` | `tests/test_local4b_tasks_and_torch.py` trên `.venv` (fallback) và venv cô lập `torch 2.8.0+cpu` (`9/9` pass, 0 skip). | Đã xong & kiểm thử (CPU) |
| **#61** | Phân loại ảnh (MobileNetV3 offline, `.webp`/`.bmp`, `PRETRAINED_UNAVAILABLE`) & Tái tạo ảnh (ConvAE/VAE, MAE/PSNR) | `d51c12d` | `test_61_image_classification_and_reconstruction_cpu` (`torchvision 0.23.0+cpu`, standalone `inference.py` khớp API). | Đã xong & kiểm thử (CPU) |
| **#62** | Phân vùng U-Net (binary kể cả kênh mask `LA` + 3-lớp indexed mask) & Detection Faster R-CNN (gồm ảnh 0 vật thể) | `d51c12d` | `test_62_segmentation_and_detection_cpu` (`torch 2.8.0+cpu` + standalone `inference.py` trả `original_boxes` & `label_names`). | Đã xong & kiểm thử (CPU) |
| **#63** | Văn bản tiếng Việt (UTF-8 BOM + NFC/NFD, BiGRU/Transformer offline, Causal/Seq2seq GRU không rỗng, ẩn `peft` khỏi export non-LoRA) | `d51c12d` | `test_63_vietnamese_text_classification_and_generation_cpu` (chuẩn UTF-8 stdout trên Windows + standalone export). | Đã xong & kiểm thử (CPU) |
| **#64** | Phân loại âm thanh (WAV PCM 16-bit mono/stereo 4–96 kHz, ≤30s, `audio_audit`, `SpectrogramCNN` & export) | `d51c12d` | `test_64_audio_classification_cpu` (`AUDIO_FORMAT`, `AUDIO_LENGTH`, mono 8 kHz + stereo 16 kHz + standalone `inference.py`). | Đã xong & kiểm thử (CPU) |
| **#65** | Chuỗi thời gian (chia tuần tự thời gian 70/15/15 không trộn, scaler fit chỉ trên train, `SERIES_INPUT`, Linear/GRU forecaster & export) | `d51c12d` | `test_65_time_series_train_only_scaler_and_export_cpu` (chứng minh đầu độc val/test `1e6` không đổi `series_scaler`, CLI khớp API `< 1e-5`). | Đã xong & kiểm thử (CPU) |
| **#66** | Tiếp cận (skip link `#main-content`, focus dialog, 3 theme Light/Dark/High-Contrast, VI/EN, 1440px/320px gồm các bảng Local 6–8, ngắt request/SSE khi `pagehide`) | `16ec153`, `5677a9d`, `be5bfea`, `04800e2`, `af59907` | `tests/browser/local_a11y_and_help.py` **PASS** trên **Chromium 151.0**, **Firefox 153.0**, **WebKit 26.5**; `local_journey.py` **PASS 15/15 với 0 `pageerror`** trên Chromium, Firefox & WebKit (2/2 lượt liên tiếp). | Đã xong & kiểm thử (giả lập viewport) |
| **#67** | Thử cài đặt, huấn luyện và khôi phục với người mới | `463fd55` | Đã chuẩn bị `docs/NOVICE_USABILITY_SCRIPT.md` (T1–T7 + phiếu quan sát tách riêng), fixture `docs/fixtures/diem_thi_mau.csv` và `test_67_novice_fixture_supports_two_comparable_runs`. | Chưa có kết quả người thật |
| **#68** | Tổng hợp nghiệm thu Windows và Ubuntu | Tài liệu này | Tổng hợp đầy đủ kết quả tự động bên dưới; giữ mở chờ thử người mới, máy thứ hai tách mạng và phê duyệt của con người. | Chưa nghiệm thu |

---

## 2. Bảng đối chiếu Local 6–8 (`#76`–`#90`)

| Issue | Mức độ & phạm vi | Commit chính | Bằng chứng kiểm thử tự động đã chạy | Trạng thái |
| --- | --- | --- | --- | --- |
| **#76** | Kế hoạch tổng hợp Local 6–8 | `67dbd30` → `af59907` | Toàn bộ 14 hạng mục con `#77`–`#90` đã triển khai và kiểm thử tự động trên `fix/local-issues`. | Đã xong phần kỹ thuật (chờ review + sign-off) |
| **#77** | **P1** · Giữ bản nháp khi đổi dự án sau xung đột 409 hoặc split sai; sửa tỷ lệ chia trực tiếp khi phục hồi | `67dbd30`, `be5bfea`, `567378e` | `tests/browser/local_journey.py` (2 tab, đổi dự án khi xung đột/split sai, sửa split trên hộp thoại phục hồi — Chromium, Firefox & WebKit). | Đã xong & kiểm thử |
| **#78** | **P1** · Gắn nút Chạy lại với đúng dự án & phiên bản đã xác nhận, chặn chạy nhầm dự án trong thùng rác | `39502c6`, `be5bfea`, `567378e` | Chromium `tests/browser/local_tabular_e2e.py` (`PASS #78 missing, transient, changed revision, duplicate and lost response`). | Đã xong & kiểm thử |
| **#79** | **P1** · Giữ nguyên ZIP của lần sao lưu thắng cuộc khi có xung đột ghi ở nhánh sao chép | `10167c6` | `tests/test_local3_install_and_backup.py` (kiểm tra xung đột tên bảo toàn SHA-256 cũ và dọn đúng tệp dở khi lỗi ghi). | Đã xong & kiểm thử |
| **#80** | **P1** · Cô lập yêu cầu dự đoán theo từng lượt chạy, bỏ qua phản hồi về muộn, giữ polling tác vụ `QUEUED` | `7695597`, `5590c6c` | `local_journey.py` (`PASS #80 delayed success and failure...`) & `local_extensions.py` (`PASS #80 disjoint CSV labels...`). | Đã xong & kiểm thử |
| **#81** | **P2** · Phục hồi tác vụ nhập CSV đã hoàn tất sau lỗi đọc tạm thời, không khóa nút hay tạo trùng dự án | `28d278a` | `tests/browser/local_import.py` & `local_journey.py` (`PASS #81 bounded read retries, manual retrieval and lost project acknowledgement`). | Đã xong & kiểm thử |
| **#82** | **P2** · Tạo `sample.json` tổng hợp theo schema (không chép dòng gốc, không `NaN`), kể cả run sklearn cũ thiếu `feature_dtypes` | `025b546`, `5d496ea` | `tests/test_local2_tabular.py` (`test_82_legacy_sklearn_export_recovers_categorical_dtypes_from_pipeline`, `test_82_strict_demo_uses_fitted_categories_only_in_memory`), `tests/test_local4a_exploration_learning.py` (`test_synthetic_cluster_sample_with_missing_cells`). | Đã xong & kiểm thử |
| **#83** | **P2** · Tách hướng dẫn mở bản mã nguồn vs ZIP offline, tên `neurostudio-diagnostics.json`, trạng thái `#67`/`#68` | `85b1ece` | `docs/LOCAL.md`, `README.md`, `tests/test_local3_install_and_backup.py`, `local_a11y_and_help.py`. | Đã xong & kiểm thử |
| **#84** | **P2** · Chặn `{"sample": null}` / JSON rỗng trước khi xếp hàng và hiển thị đủ mọi kết quả theo thứ tự đầu vào | `6123c4e` | `local_journey.py` (`PASS #84 invalid requests never queued and all predictions match in order`) & `local_tabular_e2e.py`. | Đã xong & kiểm thử |
| **#85** | **P2** · Thư viện **Dữ liệu trên máy** từ trang chủ, tìm không dấu, kiểm tra SHA-256, xem trước, tạo dự án/khám phá | `d90123b`, `178e167` | Chromium `local_extensions.py` (`PASS #85`), `test_85_diabetes_uses_the_previewed_target_in_training_and_export`, `local_a11y_and_help.py` (1440px/320px). | Đã xong & kiểm thử |
| **#86** | **P2** · Sổ thí nghiệm (ghi chú có revision theo từng lượt, đánh dấu lượt tốt nhất, diff snapshot, nhân bản cấu hình) | `6ed287d`, `5590c6c`, `61007ed` | `tests/test_experiments.py`, Chromium `local_extensions.py` (`PASS #86 notes, comparison and saved choice after restart, historical copy`). | Đã xong & kiểm thử |
| **#87** | **P2** · Dự đoán nhiều dòng CSV trong trình duyệt (UTF-8/BOM, ghép cột, lô 128 dòng, hủy, chống công thức CSV, tải kết quả) | `5228ef4` | Chromium `local_extensions.py` (`batch_csv` đối chiếu CLI, `strict_batch_csv` kiểm tra 130 dòng qua hai lô, gồm 3 dòng lỗi). | Đã xong & kiểm thử |
| **#88** | **P2** · Kiểm tra **Dùng khi ngắt mạng** cô lập bằng `sys.addaudithook` chặn mạng, nối từ bài học | `c17d6f9` | `tests/test_offline_readiness.py` (2/2 cả trên `.venv` lẫn venv PyTorch), Chromium `local_4a_e2e.py` (`PASS #88`), `local_a11y_and_help.py`. | Đã xong & kiểm thử |
| **#89** | **P3** · Xem trước (`iframe sandbox=""`) & tải báo cáo thí nghiệm HTML độc lập song ngữ VI/EN in A4; bảo vệ lớp trùng tên chỉ số | `722fe8a`, `69ea0c4`, `f00f2d4` | `test_89_class_names_cannot_be_replaced_by_summary_metrics`, Chromium `local_extensions.py` (`PASS #89` cả legacy & VI/EN A4). | Đã xong & kiểm thử |
| **#90** | **P2** · **Khôi phục từ tệp** hai pha ngay trên UI `--local` (chunk 8 MiB, kiểm tra SHA-256/manifest/dung lượng, xác nhận thư mục mới) | `88421a8` | `tests/test_restore_files.py` (gồm dọn ZIP hết hạn sau khi mở lại và giữ tác vụ đang chờ hoặc đang chạy), Chromium `local_extensions.py` (`PASS #90 file restore A via empty B to C...`), `local_a11y_and_help.py`. | Đã xong & kiểm thử |

---

## 3. Bảng nghiệm thu 8 bài toán nâng cao & ModelGraph PyTorch (`#60`–`#65`)

Tất cả các bài dưới đây được chạy trên **Windows 11 x64 · chỉ CPU (`torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`)** bằng dữ liệu giả lập cô lập trong thư mục tạm. **Chưa kiểm thử GPU NVIDIA CUDA vật lý.**

Lệnh chạy: `pytest tests/test_local4b_tasks_and_torch.py tests/test_local4a_exploration_learning.py tests/test_offline_readiness.py -v` → **17 passed, 0 failed, 0 skipped (176.99s)**.

| Nhóm / Issue | Gói phụ thuộc & tải trước | Dữ liệu thử | Kết quả CPU | Xuất độc lập (`inference.py`) & giới hạn |
| --- | --- | --- | --- | --- |
| **ModelGraph PyTorch (`#60`)** | `torch-cpu.lock` (`torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `safetensors`) | Bộ ảnh 2 lớp giả lập + kiểm tra layer/tham số/RAM/GPU giả lập | **PASS** (khớp số tham số, từ chối `cuda:0`, fallback CPU, `MEMORY_BUDGET`, stop/resume epoch, `RESUME_INCOMPATIBLE`) | Hỗ trợ xuất ZIP Python + khớp `inference.py`. Chưa thử CUDA GPU thật. |
| **Phân loại ảnh (`#61`)** | `torch-cpu.lock`, `pillow`; backbone pretrained cần tải trước (~10–100 MB tùy mạng) | Bộ ảnh `.webp`/`.bmp` 2 lớp giả lập | **PASS** (MobileNetV3 `pretrained=False` offline, báo `PRETRAINED_UNAVAILABLE` khi ngắt mạng) | Hỗ trợ xuất ZIP + khớp API. Trọng số pretrained không đóng sẵn trong bộ cài. |
| **Tái tạo ảnh (`#61`)** | `torch-cpu.lock`, `pillow` | Bộ ảnh giả lập nhỏ | **PASS** (ConvAutoencoder & VAE, MAE/PSNR hữu hạn, khớp kích thước) | Hỗ trợ xuất ZIP + kiểm chứng đầu ra hữu hạn. |
| **Phân đoạn ảnh (`#62`)** | `torch-cpu.lock`, `pillow` | Ảnh hình học + mask nhị phân (`LA`) & 3-lớp indexed | **PASS** (U-Net, từ chối mask sai kích thước/lớp) | Hỗ trợ xuất ZIP + kiểm chứng kích thước mặt nạ đầu ra. |
| **Phát hiện vật thể (`#62`)** | `torch-cpu.lock`, `torchvision` | Ảnh hình học + bbox hợp lệ & ảnh 0 vật thể | **PASS** (Faster R-CNN offline, kiểm tra `original_boxes` & `label_names`, từ chối bbox ngoài ảnh) | Hỗ trợ xuất ZIP + `inference.py` trả `original_boxes` và `label_names`. |
| **Phân loại & sinh văn bản (`#63`)** | `torch-cpu.lock`; tùy chọn Hugging Face/LoRA cần `engine-nlp.lock` & tải riêng mô hình/tokenizer | Văn bản tiếng Việt có dấu (UTF-8 BOM/NFC/NFD) & tiếng Anh | **PASS** (BiGRU/Transformer classifier + Causal/Seq2seq GRU offline, xử lý OOV, từ chối rỗng) | Hỗ trợ xuất ZIP cho mô hình nội bộ (ẩn `peft` khi non-LoRA). Mô hình Hugging Face cần tải & kiểm tra riêng trước khi ngắt mạng. |
| **Phân loại âm thanh (`#64`)** | `torch-cpu.lock` (WAV chuẩn không cần ffmpeg) | WAV PCM 16-bit mono 8 kHz & stereo 16 kHz tự tạo + tệp lỗi/`>30s` | **PASS** (`SpectrogramCNN`, `AUDIO_FORMAT`, `AUDIO_LENGTH`, gộp mono & đối chiếu nhãn) | Hỗ trợ xuất ZIP + khớp `inference.py`. Chỉ nhận WAV PCM 16-bit ≤ 30 giây. |
| **Dự báo chuỗi thời gian (`#65`)** | `torch-cpu.lock` | Chuỗi số tuần tự tự tạo + cột thời gian lỗi/ngắn + đầu độc val/test `1e6` | **PASS** (chia tuần tự 70/15/15, `series_scaler` chỉ fit trên train, Linear & GRU forecaster) | Hỗ trợ xuất ZIP + CLI khớp API `< 1e-5`. Báo độ dài cửa sổ tối thiểu khi thiếu điểm. |

---

## 4. Kết quả kiểm thử đã quan sát trực tiếp trên `fix/local-issues` (`04800e2` → `af59907`)

- **Frontend (`apps/web`, `af59907`):** `npm test --prefix apps/web` đạt **42/42** (`1.16s`); `tsc --noEmit && vite build` biên dịch **2435 module** (`9.67s`), `src/neurostudio/static/` khớp chuẩn line ending `LF`.
- **Lint & Python base (`.venv`, không PyTorch):**
  - `ruff check src tests scripts`: **All checks passed** (`exit 0`, tại `af59907`).
  - `pytest -v`: **220 passed, 11 skipped, 0 failed** trong **113.77s** (tại `04800e2`, các sửa đổi tiếp ở `af59907` chỉ thuộc `apps/web` và `src/neurostudio/static`).
- **Wheel sạch + Gói offline (`#56`, `#57`):**
  - Build `neurostudio-0.0.1b1-py3-none-any.whl`, cài vào venv tạm với `core-runtime.lock` + `engine-base.lock` (`--require-hashes`), `uv pip check` **27 gói tương thích**.
  - `tests/ops/local_launch.py` (`04800e2`): **PASS** từ mã nguồn (`startup=37.4s`) và từ ZIP offline (`--bundle`, `115.2 MB`, `startup=36.3s`) kèm restart offline.
- **Trình duyệt E2E trên wheel sạch (Chromium `151.0.7922.34`):**
  - `tests/browser/local_journey.py` (bản `af59907`): **PASS 15/15** (`130.4s`); bản có `--offline-zip` (`04800e2`): **PASS 16/16 mốc** (gồm tạo ZIP offline ở 320px).
  - `tests/browser/local_extensions.py` (`af59907`): **PASS 10/10** (`120.3s`).
  - `tests/browser/web_journey.py` (`af59907`): **PASS 11/11** (`53.5s`).
  - `tests/browser/local_import.py` (`04800e2`): **PASS 5/5** (`63.9s`).
  - `tests/browser/local_tabular_e2e.py` (`04800e2`): **PASS 3/3** (`60.6s`).
  - `tests/browser/local_4a_e2e.py` (`04800e2`): **PASS 3/3** (`35.8s`).
  - `tests/browser/local_upgrade.py` (`main@13c8305` ↔ `fix/local-issues` ở `04800e2`): **PASS 3/3** (tạo backup từ wheel cũ, Nâng cấp sang wheel mới & Quay lui về wheel cũ, bảo toàn kho nguồn, `owner_id IS NULL`, lịch sử, tiến độ học và huấn luyện lại).
- **Đa trình duyệt Playwright `1.62.0` (`Chromium 151.0.7922.34`, `Firefox 153.0`, `WebKit 26.5` trên `af59907`):**
  - `tests/browser/local_a11y_and_help.py` (gồm các bảng Local 6–8 `.dataset-library`, `.offline-readiness`, `.restore-file` ở 1440px VI & 320px EN): **PASS** trên **Chromium**, **Firefox**, và **WebKit**.
  - `tests/browser/local_journey.py`: **PASS 15/15 với 0 `pageerror`** trên **Chromium 151.0** (`130.4s`), **Firefox 153.0** (`139.0s`), và **WebKit 26.5** (**2/2 lượt chạy liên tiếp đều PASS 15/15, 0 `pageerror`** sau bản sửa `pagehide` ở `af59907`).
- **Cô lập PyTorch CPU + UMAP (`torch 2.8.0+cpu`, `torchvision 0.23.0+cpu`, `umap-learn 0.5.7`, `scikit-learn 1.6.1`, `04800e2`):**
  - `pytest tests/test_local4b_tasks_and_torch.py tests/test_local4a_exploration_learning.py tests/test_offline_readiness.py -v`: **17 passed, 0 failed, 0 skipped** trong **176.99s**.

---

## 5. Hạng mục chưa thể tự kiểm chứng trên máy hiện tại (cần phần cứng hoặc con người)

Các mục dưới đây được tách riêng để người review nắm rõ trước khi phê duyệt hoặc chốt nghiệm thu `#68`:

1. **Huấn luyện PyTorch CUDA trên GPU NVIDIA thật:** Máy kiểm thử chỉ chạy CPU (`torch 2.8.0+cpu`), chưa kiểm tra thực thi CUDA, VRAM, hay `requirements-gpu.txt` trên GPU rời.
2. **Thử nghiệm chuyển máy thứ hai thật sự ngắt mạng (`#56`):** Đã kiểm chứng logic kiểm tra checksum/OS/disk/bootstrap, `UV_OFFLINE=1`, và khởi động lại offline từ ZIP `115.2 MB` trên cùng máy Windows; chưa chép sang một máy vật lý thứ hai hoàn toàn tách mạng.
3. **Điện thoại vật lý & trình duyệt Safari thật trên macOS/iOS (`#66`):** Đã kiểm thử bằng **WebKit 26.5** trên Windows và viewport **320×568** (**0 `pageerror`**); chưa thử cảm ứng trên thiết bị thật hoặc Apple Safari trên phần cứng Apple.
4. **Buổi thử nghiệm người dùng mới thật (`#67`):** Kịch bản T1–T7, phiếu quan sát tách riêng và bộ CSV tiếng Việt đã kiểm thử nằm tại [docs/NOVICE_USABILITY_SCRIPT.md](NOVICE_USABILITY_SCRIPT.md) và [docs/fixtures/diem_thi_mau.csv](fixtures/diem_thi_mau.csv); chưa có lượt thử từ người dùng thật.
5. **Nghiệm thu phát hành (#68)** · #75 và #91 đã gộp. Ghi nhận kết quả thực địa trước khi ký nghiệm thu.
