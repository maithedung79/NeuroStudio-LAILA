# Hướng dẫn chạy cục bộ — Neuro Studio · LAILA (Local Mode Guide)

> **Phạm vi / Scope:** Chạy trực tiếp trên máy cá nhân (`--local`), chỉ lắng nghe `127.0.0.1` (loopback-only), **không yêu cầu đăng nhập tài khoản**, dữ liệu và mô hình lưu hoàn toàn trên ổ đĩa của bạn.

---

## 1. Yêu cầu hệ thống / System Requirements

| Hạng mục | Tối thiểu (CPU · Bảng / CSV / Iris) | Khuyến nghị (PyTorch CPU / Task Studio) | GPU (tùy chọn) |
| --- | --- | --- | --- |
| Hệ điều hành | Windows 10/11 x64 hoặc Linux x86-64 | Windows 10/11 x64 hoặc Ubuntu 22.04/24.04 x64 | Windows / Linux x64 |
| Python | 3.12 (tự động cài bởi `uv` khi dùng bootstrap/offline bundle) | 3.12 | 3.12 |
| RAM | 4 GB | 8–16 GB | 16 GB+ |
| Ổ đĩa trống | ≥ 1 GB (tối thiểu 250 MB cho mỗi lượt chạy, 512 MB cho bundle offline) | ≥ 4 GB (PyTorch CPU + dataset cache) | ≥ 8 GB (PyTorch CUDA) |
| Trình duyệt | Chromium / Chrome / Edge, Firefox, hoặc Safari/WebKit hiện đại | Màn hình 320px–1440px+ | Như trên |

- **Quy trình bảng / CSV / Iris / Diabetes / Khám phá dữ liệu (PCA, KMeans, DBSCAN, Agglomerative) / Học cùng LAILA:** chạy hoàn toàn trên **CPU** và **ngoại tuyến** (không cần PyTorch, không cần Internet sau khi cài xong).
- **Quy trình Deep Learning / ModelGraph PyTorch / 8 bài toán Task Studio (Ảnh, Phân vùng, Phát hiện vật thể, Văn bản BiGRU/Transformer/GRU, Âm thanh WAV, Chuỗi thời gian):** cần môi trường PyTorch (`Auto GPU/CPU` hoặc `CPU` trong **Máy & cài đặt**). Mô hình có `pretrained=True` hoặc Hugging Face cần mạng **lần đầu** để tải trọng số về bộ nhớ đệm cục bộ (hoặc chọn trọng số cục bộ).

---

## 2. Khởi động nhanh từ mã nguồn hoặc gói cài đặt / Quick Start

### Cách A · Mã nguồn

Giải nén toàn bộ mã nguồn. Lần đầu cần mạng để chuẩn bị Python và thư viện CPU. Mở thư mục chứa `pyproject.toml`.

- Windows x64 — nhấp đúp `Start LAILA Local.cmd`. Nếu dùng PowerShell, chạy `.\scripts\bootstrap-uv.ps1 --local`.
- Linux x86-64 — chạy `bash start-local.sh`.

Kiểm tra địa chỉ trình duyệt bắt đầu bằng `http://127.0.0.1:` (loopback của chính máy này). Trang **Dự án của tôi** mở trực tiếp. Nếu thấy đăng nhập, hãy dừng launcher và kiểm tra lại tùy chọn `--local`. Vào **Máy & cài đặt** để đối chiếu đường dẫn thư mục dữ liệu trước khi làm việc.

Khi lưu lỗi, giữ tab mở, chọn **Thử lưu lại** hoặc **Tải JSON**. Nếu hai tab xung đột, chọn **Lưu thành bản sao** để giữ cả hai. **Tải lại bản mới** sẽ bỏ bản nháp sau khi xác nhận. Nếu trình duyệt báo không giữ được bản nháp, tải JSON trước khi đóng hoặc tải lại tab. JSON chỉ giữ cấu hình dự án.

### Cách B: Chỉ định thư mục dữ liệu riêng (`--data-dir`)
Bạn có thể chạy nhiều workspace độc lập bằng cách trỏ `--data-dir` tới các thư mục khác nhau (hỗ trợ đầy đủ đường dẫn có dấu tiếng Việt và khoảng trắng):

```powershell
& ".\Start LAILA Local.cmd" --data-dir "D:\Dự án AI\Lớp 11A"
```

### Cách C: Chạy từ gói ngoại tuyến (Offline Bundle ZIP)
1. Trên máy có Internet (cùng hệ điều hành và kiến trúc x86-64), mở **Máy & cài đặt** → **Tạo gói ngoại tuyến** (`tabular`, `analysis`, hoặc `cpu`).
2. Giữ mã SHA-256 từ lúc tạo gói ở nơi riêng. Sau khi chép ZIP sang máy đích, chạy `Get-FileHash ".\LAILA.zip" -Algorithm SHA256` trong PowerShell hoặc `sha256sum "LAILA.zip"` trên Linux, thay tên tệp cho đúng. Nếu 64 ký tự khác mã đã lưu (bỏ qua hoa thường), dừng và chép lại.
3. Giải nén toàn bộ ZIP vào một thư mục có quyền ghi của người dùng (tránh `C:\Program Files` hoặc thư mục chỉ đọc).
4. Chạy `Start Local.cmd` (Windows) hoặc `bash "Start Local.sh"` (Linux). Bộ khởi chạy tự kiểm tra hệ điều hành, kiến trúc CPU, SHA-256 của từng tệp, quyền ghi và dung lượng trống trước khi khởi tạo `.venv` hoàn toàn offline (`UV_OFFLINE=1`).

> **Lưu ý về gói offline:** Gói offline chỉ gồm Python 3.12, `uv`, mã nguồn ứng dụng và các wheel đã khóa hash theo profile đã chọn (`tabular`, `analysis`, hoặc `cpu`). Gói không chứa sẵn trọng số pretrained tải từ Internet, dữ liệu người dùng, hay profile CUDA GPU.

---

## 3. Quy trình làm việc cơ bản / Core Workflows

1. **Dự án bảng (Iris / Diabetes / CSV tùy chỉnh):**
   - Nhập CSV (hỗ trợ UTF-8 BOM từ Excel, tiếng Việt có dấu, cột nhãn ở bất kỳ vị trí nào) hoặc nhập 3 tệp `train / validation / test` tách biệt.
   - Thử với [tệp điểm mẫu](fixtures/diem_thi_mau.csv). Trước khi huấn luyện, kiểm tra nguồn là tệp vừa nhập, có 60 dòng và nhãn là cột thứ hai `kết_quả`. Cột cuối `buổi` là đặc trưng. Nếu nhập lỗi, đóng thông báo, sửa tệp và nhập lại. Nếu màn hình vẫn hiện Iris, hãy mở đúng dự án CSV trước khi chạy.
   - Kiểm tra cảnh báo thiếu dữ liệu, dòng trùng lặp và rò rỉ dữ liệu giữa các tập.
   - Chỉnh đồ thị DataGraph / ModelGraph (lỗi được đánh dấu trực tiếp tới từng block).
   - Huấn luyện, so sánh nhiều lượt chạy trên validation (kèm cảnh báo khi dataset/split/metric khác nhau), đánh giá một lần trên test độc lập, dự đoán mẫu mới trực tiếp trên UI và xuất gói Python độc lập (`inference.py`, `evaluate.py`, `train.py`).
   - Trong **Dự đoán từ CSV**, mỗi dòng có kết quả hoặc lý do lỗi. Nếu `OneHotEncoder` đặt `handle_unknown="error"`, dòng có giá trị phân loại lạ sẽ báo tên cột. Các dòng hợp lệ vẫn được dự đoán và giữ nguyên thứ tự trong tệp tải xuống.
   - Gói Python dùng dữ liệu giả trong `artifacts/sample.json`. Chạy `python inference.py` để thử mô hình. Với bộ mã hóa từ chối giá trị lạ, chương trình chọn giá trị hợp lệ ngay trong bộ nhớ. Khi dùng `--input`, hãy điền giá trị mà mô hình đã học. Có thể xuất lại lượt cũ để cập nhật chương trình dự đoán.
   - Gói xuất không kèm tệp CSV gốc. Mô hình có thể lưu mẫu huấn luyện, danh mục và thống kê. Hãy kiểm tra cả nhãn, dự đoán và chỉ số dòng trong báo cáo trước khi chia sẻ ZIP.
2. **Khám phá dữ liệu (Exploration Studio):**
   - Phân cụm KMeans / DBSCAN / Agglomerative kết hợp giảm chiều PCA / t-SNE / UMAP (UMAP cần cài gói `analysis`; nếu chưa có, giao diện gợi ý chuyển nhanh sang PCA).
   - Xuất kết quả cụm và script Python độc lập (`clusters.csv`, `inference.py`).
3. **Học cùng LAILA (Learning Studio):**
   - Giáo trình song ngữ Việt / Anh gắn cờ rõ bài học ngoại tuyến (`Thực hành offline`) so với tài liệu tham khảo ngoài (`cần mạng`).
   - Tiến độ học và bài đang mở được lưu bền vững ngay trong workspace cục bộ.
4. **Bài toán chuyên sâu (Task Studio — yêu cầu PyTorch):**
   - Hỗ trợ 8 tác vụ: phân loại ảnh, tái tạo ảnh (Autoencoder/VAE), phân vùng ảnh (U-Net binary & multi-class), phát hiện đối tượng (Faster R-CNN), phân loại văn bản (BiGRU/Transformer offline + BERT/LoRA), sinh văn bản (Causal GRU/Seq2seq offline + GPT-2/HF), phân loại âm thanh (Spectrogram CNN cho WAV PCM 16-bit mono/stereo 4–96 kHz, ≤30s), dự báo chuỗi thời gian (Linear/GRU forecaster với chia theo thời gian 70/15/15 và scaler fit chỉ trên train).

---

## 4. Sao lưu, khôi phục & nâng cấp an toàn / Backup, Restore & Upgrade

- **Sao lưu:** Vào **Máy & cài đặt** → tạo bản sao lưu workspace ZIP (hoặc dùng CLI `python -m neurostudio.maintenance backup --data-dir <dir> --output <backup.zip>`). Luôn ghi lại mã **SHA-256** hiển thị trên giao diện.
- Trong **Khôi phục từ tệp**, bản ZIP tải lên chỉ là bản tạm. Khi mở lại ứng dụng hoặc bắt đầu lượt tải mới, ứng dụng dọn các bản tạm bị bỏ dở từ 30 phút trước. ZIP gốc và tệp của tác vụ đang chờ hoặc đang chạy được giữ lại.
- **Khôi phục:** Khôi phục luôn giải nén và kiểm tra tính toàn vẹn trong thư mục staging trước, rồi xuất bản sang **một thư mục đích mới hoàn toàn** (không bao giờ ghi đè workspace hiện có):
  ```powershell
  python -m neurostudio.maintenance restore --archive backup.zip --destination "D:\KhoiPhuc_Moi" --sha256 <SHA256>
  ```
- **Mở kho vừa khôi phục trên giao diện**. Trong **Máy & cài đặt → Khôi phục từ tệp**, chọn ZIP sao lưu toàn kho, nhập SHA-256 đã lưu và tên thư mục mới. Chọn **Kiểm tra ZIP**, đối chiếu đường dẫn rồi **Xác nhận khôi phục**. Khi hoàn tất, dừng ứng dụng và chạy lại lệnh ở Cách B với đường dẫn mới hiện trên màn hình. Trên Linux dùng `bash start-local.sh --data-dir "/đường/dẫn/kho mới"` hoặc `bash "Start Local.sh" --data-dir "/đường/dẫn/kho mới"` nếu dùng gói ngoại tuyến. Đối chiếu hai lượt chạy và nhãn CSV trong kho mới trước khi tiếp tục.
- **Nâng cấp phiên bản:** Lưu nháp → đợi tác vụ → dừng launcher/worker → xác minh nguồn gói → tạo ZIP + SHA-256 → cài bản mới cạnh bản cũ → khôi phục vào **kho sao chép mới**. Chỉ dùng bản mới mở kho sao chép. Quay lui bằng **ứng dụng cũ + kho cũ**, không đưa kho đã nâng schema vào bản cũ. Xem [lệnh cài cạnh](SIDE_BY_SIDE_UPGRADE.md). Ở **Máy & cài đặt → Nâng cấp ứng dụng an toàn**, lưu hướng dẫn ngoại tuyến trước khi tắt app; ZIP mới cũng kèm văn bản song ngữ trong README.txt. Biên nhận chỉ dùng đối chiếu các trường, không thay thế xác minh chữ ký bằng công cụ tin cậy.
- **Đối chiếu Build ID khi nâng cấp / quay lại bản cũ:** Cùng một số phiên bản (`0.0.1b1`), mỗi bản dựng khác nhau ở mã Python hoặc giao diện web đều có **Build ID** riêng (`<version>+<content_sha256[:12]>`). Xem và sao chép trực tiếp tại trang **Về LAILA** (*About LAILA*), trong `GET /api/v1/system/status` (`build.build_id`), tệp chẩn đoán `neurostudio-diagnostics.json`, hoặc trường `build` của `OFFLINE_MANIFEST.json`.

---

## 5. Khắc phục sự cố thường gặp / Troubleshooting

| Mã lỗi / Tình huống | Nguyên nhân & Cách xử lý |
| --- | --- |
| `PYTORCH_REQUIRED` | Dự án cần PyTorch nhưng máy mới cài môi trường tabular CPU. Mở **Máy & cài đặt** để cài PyTorch (`Auto GPU/CPU` hoặc `CPU`). Quy trình CSV/Iris vẫn chạy bình thường mà không cần PyTorch. |
| `UMAP_REQUIRED` | Chưa cài gói mở rộng `analysis` (`umap-learn`). Chọn **Chuyển sang PCA** ngay trên thông báo lỗi hoặc cài profile `analysis`. |
| `PRETRAINED_UNAVAILABLE` | Không tải được trọng số pretrained từ Internet. Kiểm tra kết nối mạng ở lần tải đầu tiên, trỏ tới tệp trọng số cục bộ, hoặc tắt `Pretrained` / dùng mô hình offline (BiGRU, Transformer, GRU). |
| `MEMORY_BUDGET` | Thiếu RAM hoặc VRAM khi huấn luyện. Giảm `batch_size`, giảm `image_size` (ví dụ 64→32) hoặc chọn mô hình nhẹ hơn (`mobilenet_v3_small`). |
| `WORKSPACE_BUSY` | Đang có một tiến trình LAILA khác mở cùng thư mục `--data-dir`. Đóng cửa sổ launcher cũ rồi thử lại. |
| `DISK_FULL` | Dung lượng đĩa trống thấp hơn ngưỡng an toàn (250 MB cho run / 512 MB cho offline bundle). Giải phóng đĩa hoặc chọn `--data-dir` trên phân vùng khác. |
| `OFFLINE_CHECKSUM` / `OFFLINE_MISSING_FILE` | Tệp ZIP gói offline bị thiếu tệp hoặc sai SHA-256. Kiểm tra lại SHA-256 của ZIP và giải nén lại toàn bộ. |
| `RESUME_COMPLETED` / `RESUME_UNSUPPORTED` | Nếu checkpoint PyTorch đã chạy đủ số epoch, hãy tăng `epochs` để tiếp tục. Với `CosineAnnealingLR`, tốc độ học ở epoch tiếp theo được tính lại theo tổng số epoch mới và số epoch đã chạy. Mô hình scikit-learn huấn luyện một bước không hỗ trợ tiếp tục từ checkpoint. |

---

## 6. Báo lỗi an toàn / Safe Bug Reporting

1. Vào **Máy & cài đặt** và chọn **Xuất chẩn đoán (không có dataset)** (`GET /api/v1/system/diagnostics`).
2. Tệp `neurostudio-diagnostics.json` **tự động loại bỏ**:
   - Toàn bộ dữ liệu gốc (CSV, ảnh, WAV, văn bản) và trọng số mô hình.
   - Đường dẫn thư mục workspace và thư mục người dùng hệ điều hành (`C:\Users\<tên>`, `/home/<tên>`, `/Users/<tên>` được thay bằng `<workspace>` / `<home>`).
   - Cookie, CSRF token và thông tin xác thực.
3. Mở JSON bằng trình soạn thảo và kiểm tra thông tin riêng tư trước khi chia sẻ. Khi gửi báo lỗi, mô tả bước thao tác, hệ điều hành, trình duyệt và đính kèm `neurostudio-diagnostics.json` — **tuyệt đối không gửi kèm tệp dữ liệu riêng tư của bạn**.

### Tạo lại và nâng cấp ZIP ngoại tuyến

Chọn tên ZIP mới, trong thư mục có quyền ghi. Bộ tạo gói giữ nguyên thư mục trống có sẵn, từ chối thư mục chứa dữ liệu, liên kết và ZIP trùng tên. Trên Linux, tạo gói ở ổ hỗ trợ hard link (ví dụ ext4) rồi sao chép ZIP hoàn chỉnh sang USB nếu cần.

Mỗi lần nâng cấp, sao lưu kho và SHA-256, giải nén toàn bộ ZIP vào thư mục **mới**, khôi phục backup sang **kho sao chép mới** rồi trỏ `--data-dir` của bản mới đến kho sao chép. Nếu báo `OFFLINE_UPGRADE`, giữ nguyên bản cũ và kho cũ để quay lui. Không giải nén chồng lên thư mục chứa `.venv` hoặc dùng lại dấu `offline-ready` của bản khác. Công việc mới ở bản sao không tự đồng bộ về kho cũ.
