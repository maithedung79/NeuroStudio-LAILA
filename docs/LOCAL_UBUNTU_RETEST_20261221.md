# Ubuntu 22.04.5 · thử lại Local đầy đủ · 21/12/2026

**Đạt toàn bộ phần tự động: 11/11 nhóm, 14/14 suite Chromium, CPU 27/27 và
upgrade/backup faults 92/92.** Lỗi thiếu `libatk-1.0.so.0` ở [lượt trước](LOCAL_UBUNTU_FINAL_USER_REPORT_20261220.md)
đã được giải quyết trên máy thử. Report gốc giữ `automated_status=PASSED`,
`status=NEEDS_MANUAL_REVIEW`; chưa có quan sát người mới/offline vật lý.
VPS triển khai, tên miền và SMTP vẫn hoãn theo yêu cầu người dùng.

## Nguồn và tính toàn vẹn

- [Tệp người dùng gửi](https://drive.google.com/file/d/1pLgRaIgYLhH7uoBHTzuM4z5HaGOM0jo4/view),
  tên `LAILA-Ubuntu-22.04.5-retest-with-cleanup.zip`.
- ZIP 40.414 byte, SHA-256
  `beb1f1a82b59e3b9fa363f1884f879a24ae0cf2c0eec74fa759a74830c50adba`.
- CRC đạt, 50 entry, 181.227 byte giải nén; đường dẫn entry an toàn, không có
  dataset CSV/DB hoặc wheel. Có 44 log, tổng 138.519 byte, trong đó 14 log UI.
- `report.json` 14.627 byte, SHA-256
  `4818ba2accfb77dddcfeb6017bd3c798fb8907c585a9ec8813af5d7309ce6074`.
  HTML hiển thị đúng trạng thái và commit. Hai JUnit khớp JSON, không chứa
  hostname hoặc failure/error/skip.
- Mục `vps-cleanup.json` được thêm sau runner. Khi bỏ entry bổ sung và tái lập
  ZIP gốc từ các byte nén/metadata còn lại, SHA-256 thu được là
  `73472649c1c9ffa88cd230a75bf2469ed0bc1b5d0770dbbcb05be0acd4d7724d`, khớp
  `original_runner_zip_sha256` trong bản ghi bổ sung. ZIP gốc tái lập có CRC đạt,
  49 entry/39.716 byte. Việc thêm ghi chú cleanup không thay nội dung báo cáo
  runner gốc.

## Mã và môi trường

- Bộ chạy `fd5d3b72cf8a4dc602a0d55427d85b5c70ccdbae`, `source_dirty=false`.
  Năm payload có hash/size/Build ID trùng [artifact CI đã giao](LOCAL_FINAL_ACCEPTANCE_20261220.md)
  và lượt người dùng trước; không dùng một bộ cài khác để thay số liệu.
- Ubuntu **22.04.5 LTS**, kernel `5.15.0-164-generic`, x86_64, glibc 2.35,
  Python 3.12.10; Chromium **151.0.7922.34** đã khởi động và chạy UI thực.
- App ứng viên `0.0.1b1+7328f903e6b1`, baseline `0.0.1b1+c78e07eb9194`
  từ `007e718af87ad080f4b55ed0eebae0455b066797`.
- UTC 13:11:56–13:41:56 ngày 21/12/2026, **30 phút 0,346 giây**.

## Kết quả

| Nhóm | Kết quả | Giây |
|---|---|---:|
| Tabular Client ZIP | PASSED | 80,535 |
| Runtime test riêng | PASSED | 8,740 |
| Source launcher/editable | PASSED | 66,164 |
| Wheel riêng | PASSED | 64,164 |
| Analysis/UMAP | PASSED | 121,783 |
| PyTorch CPU | PASSED | 105,043 |
| CPU nâng cao | PASSED · 27/27, 0 skip | 213,588 |
| Hai build: upgrade/rollback bản sao | PASSED | 59,381 |
| CLI ký test: generic bridge → Client | PASSED | 191,185 |
| Upgrade/backup faults | PASSED · 92/92, 0 skip | 32,001 |
| Chromium UI | PASSED · 14/14 suite | 848,983 |

Đã đối chiếu trạng thái từng suite với log, gồm a11y/VI–EN/ba theme/1440–320px,
CSV/import, AutoML, lịch sử >200 jobs, khôi phục tệp, Task Studio và bài học.
Guide đọc receipt thật từ CLI: cùng build, khác kho phải báo khác; chặn request
ngoài và không tạo API mutation. Có prediction/export Python chạy thật,
backup/checksum/restore và huấn luyện lại. Warning AnyIO/scikit-learn vẫn là
warning; hai nhóm JUnit không có failure/error/skip.

CLI dùng hai Build ID thật, giữ kho cũ, nâng cấp bản sao, status/rollback và
nâng cấp tiếp bằng chính ZIP Client. Chữ ký dùng khóa test tạm; faults là
checkpoint/IO injection, không phải release production hoặc thử mất điện.
Các tác vụ CPU là tám task dựng sẵn, không phải kiểm thử GPU/pretrained weights.

## Dọn dẹp: hai bản ghi riêng

Runner ghi `test_data_deleted=true`, `errors=[]`; `launcher-cleanup.json` ghi
`sealed_files_deleted=true`, **5.783 tệp** đã xóa, không lỗi. Theo chính sách
runner, ZIP tải ban đầu và tệp lạ của người dùng không tự bị xóa.

`vps-cleanup.json` là bản ghi **bổ sung sau runner**, không phải chức năng mới
của bộ chạy. Tệp này khai báo:

- Đã gỡ 13 package thêm cho lượt thử và dọn 66 font cache.
- `added_packages_remaining=[]`; version các gói có sẵn không đổi, trạng thái
  manual/auto package marks đã khôi phục.
- `runner_exit=0`; tệp/thư mục tạm của tác vụ không còn, cache tải/apt đã dọn,
  report đã được chép ra khỏi VPS. Log vận hành hệ thống vẫn giữ.

Đã kiểm chứng tính toàn vẹn ZIP runner như trên; chưa truy cập máy thử để
kiểm tra độc lập dpkg, filesystem hoặc các khẳng định cleanup hệ thống. Không
đổi receipt gốc `original_download_zip_deleted=false` thành true dựa trên
pha dọn bổ sung. Nếu cần chạy Chromium lại trên máy này sau khi đã gỡ deps,
cần bổ sung lại thư viện hệ thống phù hợp.

## Phạm vi nghiệm thu

Lượt này hoàn tất bằng chứng **tự động Ubuntu** của bộ đầy đủ, gồm UI đã bị
chặn ở lượt trước. Không cần chạy lại chỉ vì tổng trạng thái còn yêu cầu review.

`automated_only=true`, `manual=null`, `physical_disconnect=not_observed`, không
có operator confirmation; chưa ghi người mới tự giải nén/cài lạnh/T1–T7 hoặc
clean retest. Số interface up không chứng minh Internet hay ngắt mạng vật lý.
Vì vậy chưa tự đóng toàn bộ Local/issue cha từ lượt này; cần quan sát thật và
review các tiêu chí tương ứng. Giữ riêng CI Windows/Ubuntu, báo cáo Windows
người dùng bản bốn nhóm cũ và phần GPU phần cứng ở đúng SHA của chúng.

Không suy ra staging #110 hoặc GPU Linux/container từ báo cáo Local process
worker trên VPS. Không tự Approve/merge hoặc đổi draft PR #203.
