# Báo cáo Local Ubuntu/VPS do người dùng gửi · 20/12/2026

**Bốn nhóm tự động đều đạt; dữ liệu thử và 4.884 tệp đóng gói được báo đã xóa
không có lỗi.** Người dùng xác nhận VPS chạy **Ubuntu 22.04** trong chat.
Cộng với [Windows](LOCAL_WINDOWS_ACCEPTANCE_20261220.md), đã có báo cáo người
dùng cho phần tự động của cả hai OS. Phần người mới/UI/ngắt mạng và các tiêu
chí ngoài bộ Local vẫn cần bằng chứng riêng.

## Nguồn và đối chiếu

- [Tệp Drive người dùng gửi](https://drive.google.com/file/d/1D9ImR2FHOY45PZlgByTu6FSZKocEwZ5Y/view),
  tên `LAILA-VPS-report-2026-12-20.zip`.
- ZIP 16.312 byte, SHA-256
  `e0623bebc2b44c59df0bc499d16b66720c543cb093460b1ebaaf3fdd0eecb708`.
- `report.json` 5.554 byte, SHA-256
  `2a0d6ec89610fdc4278b49badc826962fe612467436fa0edf24a1fb17b3c1a18`.
- Mã bộ chạy `cc6c2215a80c4107f711c925495034a8c4c395cd`, nguồn sạch;
  bản cũ `007e718af87ad080f4b55ed0eebae0455b066797`.
- Cả bốn payload khớp toàn bộ hash, dung lượng, profile và Build ID của báo
  cáo CI từ [artifact Ubuntu đã giao](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17362602491).
  Build ID ứng viên `0.0.1b1+14d42f6b300d`, bản cũ `0.0.1b1+c78e07eb9194`.
- Đã kiểm ZIP CRC, trạng thái HTML/JSON, bốn case và hai giai đoạn cleanup.
  Không lưu ZIP hoặc log thô chứa đường dẫn máy vào Git.

Report gốc ghi Linux kernel `5.15.0-164-generic`, x86_64, glibc 2.35,
Python portable 3.12.10. **Tên Ubuntu 22.04 đến từ lời xác nhận của người
dùng**, vì schema hiện chưa thu `/etc/os-release`; không suy distro chỉ từ
kernel/glibc và không sửa báo cáo gốc để thêm lời xác nhận này.

## Kết quả

Chạy với `automated_only=true`, không mở phiên UI/người mới. Bắt đầu
13:35:39 UTC, kết thúc 13:41:29 UTC; tổng khoảng **5 phút 50 giây**.

| Nhóm | Kết quả | Thời gian | Startup lần đầu |
|---|---|---:|---:|
| Tabular | PASSED | 90,831 s | 18,046 s |
| Analysis | PASSED | 101,963 s | 11,010 s |
| PyTorch CPU | PASSED | 99,887 s | 18,662 s |
| Nâng cấp bản sao / quay lui | PASSED | 52,943 s | — |

Ba profile đều chạy cài mới bằng wheel đóng gói/cache riêng/no-index, Iris,
CSV 60 dòng có nhãn cột thứ hai/ô trống/UTF-8 BOM, hai revision cùng split,
prediction, Python export độc lập, restart, backup SHA-256, restore vào kho
mới và retrain. Analysis thực hiện UMAP fit; CPU thực hiện backward/optimizer,
log xác nhận `2.8.0+cpu`.

Nâng cấp tabular dùng hai app/venv riêng và hai Build ID thật: tạo lịch sử
CSV/bài học bằng bản cũ, mở bản sao restore bằng bản mới, quay lui bằng bản
cũ; giữ lịch sử/kết quả và xác nhận nguồn/backup không đổi.

Đã rà 14 log, tổng 78.690 byte: không có Traceback, ERROR, FAILED, ImportError,
PermissionError hoặc WinError. UMAP/scikit-learn có cảnh báo đổi tên tham số
và `n_jobs` khi đặt seed; không làm test thất bại. Chưa thấy lỗi chức năng cần
sửa từ báo cáo này.

## Dọn dẹp và giới hạn

- `cleanup.test_data_deleted=true`, không có lỗi xóa kho thử.
- `launcher-cleanup.json.sealed_files_deleted=true`, `deleted_files=4884`,
  `errors=[]`; ZIP tải về ban đầu và tệp lạ người dùng thêm không bị xóa.
- MSVC là `not_applicable`, đúng nền tảng Linux. Không có bằng chứng cài/gỡ
  thư viện hệ thống trong lượt này.
- `automated_status=PASSED`, trạng thái tổng `NEEDS_MANUAL_REVIEW` là đúng:
  `manual=null`, mạng vật lý `not_observed`.

| Tiêu chí | Kết luận hiện tại |
|---|---|
| Windows và Ubuntu: bốn nhóm Local tự động | Có báo cáo người dùng đạt trên cả hai OS |
| ZIP chạy khi máy đã ngắt mạng trước lúc khởi động (#56) | Chưa xác nhận; no-index/cache trống không chứng minh ngắt mạng vật lý |
| Người mới T1–T7 (#67) | Ubuntu chạy automated-only; Windows ghi 0/7 task; chưa có kết quả người mới |
| Ma trận UI (#66) | Chưa được ghi nhận từ hai lượt người dùng |
| Upgrade #140/#141 | Đạt luồng tabular backup/restore bản sao/quay lui; chưa thay signed plan/apply, fault injection hoặc nâng cấp ba profile |
| Staging #110 | Chưa nghiệm thu: đây là Local process worker; không có ma trận accounts/strict cgroup/systemd hoặc Docker/Nginx/TLS/SMTP/load/backup recovery |
| GPU Linux/container hoặc vendor khác | Không được kiểm thử bởi gói CPU Local này |

Không tự đóng các issue Local/issue cha từ hai báo cáo tự động. Bằng chứng
thêm này chỉ thay đổi mục trước đây còn thiếu báo cáo Ubuntu của người thử;
không biến các tiêu chí còn thiếu thành đạt. Xem [phạm vi bộ nghiệm thu](LOCAL_ACCEPTANCE_KITS.md).
