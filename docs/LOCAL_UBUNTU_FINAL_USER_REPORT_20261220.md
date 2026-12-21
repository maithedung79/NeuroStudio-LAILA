# Báo cáo Local đầy đủ Ubuntu 22.04 do người dùng gửi · 20/12/2026

**Đã có [lượt thử lại ngày 21/12](LOCAL_UBUNTU_RETEST_20261221.md): 11/11 nhóm và
14/14 UI đạt**, đúng mã/năm payload. Lỗi loader ở báo cáo dưới đây đã được giải
quyết; giữ nguyên báo cáo FAILED này làm lịch sử, không sửa lại dữ liệu gốc.

**Kết quả: 10/11 nhóm đạt; nhóm trình duyệt bị chặn vì thiếu thư viện hệ thống.**
Đây là báo cáo đúng [bộ Local đầy đủ](LOCAL_FINAL_ACCEPTANCE_20261220.md), không
phải bản bốn nhóm cũ. Giữ nguyên `status=FAILED`; không đổi thành nghiệm thu đạt.
VPS triển khai, tên miền và SMTP vẫn hoãn theo yêu cầu người dùng.

## Nguồn và đối chiếu

- [Tệp Drive người dùng gửi](https://drive.google.com/file/d/1d0E44tuDcbbaSfMEGbjSzSuO9ZXdqtlX/view?usp=sharing),
  tên tải về `LAILA-VPS-report-17374090515-Ubuntu-22.04.5.zip`.
- ZIP 59.597 byte; SHA-256
  `76988af1d6362b1fdaec0752ed3c40419c88adf2804d415e3bc3f51422bcc0c6`.
- `report.json` 15.454 byte; SHA-256
  `9a826d9960e28efa34e23b461f8bbbac7686dfd1d1918857fe8f561c445244c7`.
- CRC đạt, 50 entry/250.826 byte giải nén, đường dẫn entry an toàn. Có 44 log,
  tổng 206.906 byte. Hai JUnit khớp số liệu JSON và không chứa hostname.
- Commit `fd5d3b72cf8a4dc602a0d55427d85b5c70ccdbae`, `source_dirty=false`.
  Toàn bộ metadata/hash/size/Build ID của **năm payload** trùng báo cáo CI
  Ubuntu 22.04 từ artifact đã giao; baseline `007e718af87ad080f4b55ed0eebae0455b066797`.
- Report tự ghi Ubuntu **22.04.5 LTS**, kernel `5.15.0-164-generic`, x86_64,
  glibc 2.35, Python 3.12.10. Không cần suy diễn bản phân phối từ kernel.
- Build ID ứng viên `0.0.1b1+7328f903e6b1`, cũ `0.0.1b1+c78e07eb9194`.
  Thời gian UTC 16:23:40–16:38:21, **14 phút 40 giây**.

## Kết quả từng nhóm

| Nhóm | Kết quả | Giây |
|---|---|---:|
| Tabular Client ZIP | PASSED | 81,965 |
| Runtime test riêng | PASSED | 7,631 |
| Source launcher/editable | PASSED | 56,342 |
| Wheel riêng | PASSED | 53,512 |
| Analysis/UMAP | PASSED | 101,962 |
| PyTorch CPU | PASSED | 94,877 |
| CPU nâng cao | PASSED · 27/27, không skip | 190,700 |
| Hai build: upgrade/rollback bản sao | PASSED | 53,983 |
| CLI ký test: generic bridge → Client | PASSED | 175,499 |
| Upgrade/backup faults | PASSED · 92/92, không skip | 29,512 |
| Browser Local | FAILED trước thao tác UI · 14/14 script cùng lỗi loader | 26,036 |

Các nhóm cài đặt thực hiện Iris/CSV, cùng split/hai revision, prediction/export
Python, restart, checksum backup, restore kho mới và retrain. CPU nâng cao có
tám tác vụ dựng sẵn; CLI thực hiện plan/apply/status/rollback, giữ nguồn cũ và
huấn luyện trên bản sao. Signature dùng khóa test tạm; faults là checkpoint/IO
injection, không phải chữ ký production hoặc mất điện vật lý. Warning AnyIO/
scikit-learn trong hai nhóm JUnit không có failure/error/skip.

## Nguyên nhân nhóm UI chưa chạy được

Cả 14 log trình duyệt đều có cùng lỗi khi mở Chromium đóng gói:

```text
error while loading shared libraries: libatk-1.0.so.0:
cannot open shared object file: No such file or directory
```

Chromium thoát mã 127 trước khi thao tác UI; chưa có browser version trong
report. Vì vậy chưa thể dùng lượt này để xác nhận a11y, CSV/AutoML UI, Task
Studio hoặc hướng dẫn/receipt UI trên máy người thử. Báo cáo ghi được lỗi chặn
đầu tiên; chưa suy ra rằng chỉ có duy nhất một shared library bị thiếu.

Gói đã có Python/uv/wheel/Chromium, còn thư viện nền của Linux là điều kiện của
Ubuntu desktop đã ghi trong README. Lượt CI Ubuntu 22.04/24.04 có đủ điều kiện
đó và đã đạt 14/14 suite; giữ bằng chứng CI và báo cáo người dùng tách biệt.

### Nếu tiếp tục kiểm thử headless trên chính Ubuntu 22.04 này

Không cần cài cả desktop hoặc cấu hình tên miền/SMTP để chạy các bài Chromium
headless. Bổ sung system dependencies **trước khi thử offline**, theo danh sách
Chromium của [Playwright 1.62.0](https://github.com/microsoft/playwright/blob/v1.62.0/packages/playwright-core/src/server/registry/nativeDeps.ts).
Lệnh dưới đây chỉ dành cho Ubuntu 22.04, tự dùng sudo khi chưa là root:

```bash
(
  set -e
  laila_admin=()
  if [ "$(id -u)" -ne 0 ]; then laila_admin=(sudo); fi
  "${laila_admin[@]}" apt-get update
  "${laila_admin[@]}" apt-get install -y --no-install-recommends \
    libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 \
    libcairo2 libcups2 libdbus-1-3 libdrm2 libgbm1 libglib2.0-0 \
    libnspr4 libnss3 libpango-1.0-0 libwayland-client0 \
    libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 \
    libxkbcommon0 libxrandr2 libfontconfig1 libfreetype6 \
    fonts-liberation fonts-noto-color-emoji
)
```

Bộ giải nén đã được dọn, nên giải nén lại ZIP gốc đầy đủ vào thư mục mới, mở
terminal ở đó rồi chạy:

```bash
bash Run-Local-Acceptance.sh --final-local --automated-only
```

Không ngắt mạng máy điều khiển từ xa. `--automated-only` không xác nhận offline
vật lý hoặc tạo quan sát người mới; T1–T7/cài lạnh/clean retest cần buổi thao tác
thực tế phù hợp. Các gói hệ thống apt dùng chung được giữ lại; bộ chạy chỉ tự
dọn work/venv/cache/Chromium tạm và bộ giải nén của nó.

## Dọn dẹp và giới hạn nghiệm thu

- `cleanup.test_data_deleted=true`, `errors=[]`.
- Receipt trong ZIP ghi `sealed_files_deleted=true`, **5.783 tệp** đã xóa,
  `errors=[]`. Đây là xác nhận của runner trong báo cáo, không phải truy cập
  filesystem máy thử từ xa.
- ZIP tải về ban đầu và tệp lạ do người dùng thêm được bảo toàn theo thiết kế.
- `automated_only=true`, `manual=null`; không có quan sát T1–T7, cài lạnh bởi
  người mới hoặc clean retest. Mạng `physical_disconnect=not_observed`, không
  có xác nhận của operator. Số interface up không tự chứng minh có/không Internet.

Lượt này bổ sung bằng chứng Ubuntu cho source/wheel/ba ZIP, CPU nâng cao, CLI
nâng cấp thật và 92 bài faults. Chưa đủ để đóng toàn bộ nhóm Local: còn UI
trên máy thử và bằng chứng người mới/offline theo tiêu chí. Không tự đóng
issue/đổi draft PR #203; không dùng report Local process worker trên VPS để
nghiệm thu staging #110 hoặc GPU Linux/container.
