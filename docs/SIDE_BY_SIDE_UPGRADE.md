# Cài cạnh và quay lui / Side-by-side upgrade

Chạy công cụ từ **bản đã tin cậy**, sau khi lưu nháp và dừng launcher/worker của kho cũ. Không cần quyền quản trị. Không dùng kho thật để nghiệm thu. Xem [xác minh nguồn](OFFLINE_UPDATES.md) trước: khóa công khai phải đến từ kênh tin cậy, không lấy từ USB đang kiểm tra. Chưa có khóa phát hành chính thức; khóa trong bài thử chỉ dùng cho dữ liệu giả.

Sơ đồ thư mục (tên minh họa, không phải đường dẫn máy của bạn):

```text
LAILA cũ/                 giữ nguyên ứng dụng và môi trường
Kho cũ/                   chỉ bản cũ sử dụng
LAILA mới/                tạo mới, không chuyển chỗ sau khi tạo .venv
Kho sao chép/             chỉ bản mới sử dụng; công việc mới ở đây
Trước cập nhật.zip        sao lưu toàn kho, nằm ngoài cả hai kho
Trước cập nhật.zip.sha256 lưu riêng mã SHA-256
Lần nâng cấp/             journal.json, receipt.json, bản tạm gói đã xác minh
```

## Xem trước và áp dụng

Thay **tất cả** chỗ `CAN_DIEN` bằng đường dẫn của bạn. Lệnh dưới dành cho **ZIP đã khởi tạo bằng Start Local** của bản đã tin cậy: dùng Python của chính ZIP với `-I` và `offline_bootstrap.py --maintenance`. Bootstrap kiểm tra tệp và đặt đường dẫn app rõ ràng nên không phụ thuộc thư mục hiện hành/PYTHONPATH. Với wheel hoặc môi trường mã nguồn đã cài package, có thể dùng Python đã tin cậy với `-I -m neurostudio.maintenance` thay phần bootstrap. ZIP cũ chưa hỗ trợ maintenance dùng quy trình thủ công ở cuối tài liệu.

Các thư mục cha phải có sẵn và có quyền ghi. `installation`, `destination`, `backup`, `operation` và tệp checksum `<backup>.sha256` phải độc lập, không trùng/lồng nhau hoặc đi qua symlink/junction.

PowerShell, một dòng:

```powershell
& "C:\CAN_DIEN\LAILA cu\.venv\Scripts\python.exe" -I -B "C:\CAN_DIEN\LAILA cu\offline_bootstrap.py" --maintenance upgrade plan --data-dir "D:\CAN_DIEN\Kho cu" --installation "D:\CAN_DIEN\LAILA moi" --destination "D:\CAN_DIEN\Kho sao chep" --backup "D:\CAN_DIEN\Truoc cap nhat.zip" --operation "D:\CAN_DIEN\Lan nang cap" --bundle "E:\CAN_DIEN\LAILA.zip" --release "E:\CAN_DIEN\release.json" --signature "E:\CAN_DIEN\release.sig" --trust "C:\CAN_DIEN\khoa da tin cay.json" --profile tabular --current-sequence 1
```

Linux, một dòng:

```bash
"/CAN_DIEN/LAILA cu/.venv/bin/python" -I -B "/CAN_DIEN/LAILA cu/offline_bootstrap.py" --maintenance upgrade plan --data-dir "/CAN_DIEN/Kho cu" --installation "/CAN_DIEN/LAILA moi" --destination "/CAN_DIEN/Kho sao chep" --backup "/CAN_DIEN/Truoc cap nhat.zip" --operation "/CAN_DIEN/Lan nang cap" --bundle "/USB_CAN_DIEN/LAILA.zip" --release "/USB_CAN_DIEN/release.json" --signature "/USB_CAN_DIEN/release.sig" --trust "/KHOA_CAN_DIEN/trusted.json" --profile tabular --current-sequence 1
```

`current-sequence` phải lấy từ biên nhận phát hành đã tin cậy, không đoán từ version. `plan` không ghi tệp hay tạo đích; số dung lượng là dự trù thận trọng theo từng filesystem, không bảo đảm chống đầy đĩa sau khi kiểm tra. Đầu ra có đường dẫn riêng: giữ trên máy, không dán nguyên lên issue.

Đối chiếu bản cũ → Build ID mới, profile, kho nguồn và bốn đích. Để thực thi, dùng lại đúng lệnh, đổi `plan` thành `apply` và thêm `--confirm`. Công cụ kiểm tra lại đường dẫn, dung lượng, chữ ký và bản sao riêng của cả bốn đầu vào, giữ khóa kho suốt quá trình. ZIP và sidecar được đọc lại trước khi cài. Môi trường mới dùng Python và dependencies đóng gói sẵn; các cờ uv chặn tải mạng. Mã từ gói chỉ chạy sau xác minh nguồn.

Ứng dụng mới được mở tạm trên loopback để kiểm tra Build ID, đúng kho sao chép và engine sẵn sàng. Số bản ghi cùng dấu kiểm khóa dự án/revision/lượt chạy/dữ liệu/bài học của kho nguồn được đối chiếu với đích cả trước và sau probe. Thiếu bản ghi hoặc đổi revision dù số lượng không đổi đều dừng, không cấp biên nhận. Không tự train hay mở trình duyệt. Chỉ biên nhận `status=verified` cùng journal `stage=ready` mới xác nhận bước này đạt. Vẫn cần nghiệm thu dự đoán, chỉ số, bài học và một lần train trên kho mẫu trước khi dùng hằng ngày.

## Xem trạng thái, mở bản mới và quay lui

```powershell
& "C:\CAN_DIEN\LAILA cu\.venv\Scripts\python.exe" -I -B "C:\CAN_DIEN\LAILA cu\offline_bootstrap.py" --maintenance upgrade status --operation "D:\CAN_DIEN\Lan nang cap"
```

Trên Linux thay Python và đường dẫn bootstrap tương ứng. Giữ nguyên `-I .../offline_bootstrap.py --maintenance` khi dùng `upgrade rollback --operation ...`; rollback chỉ đưa hướng dẫn, không đổi tệp. `source_changed_since_snapshot=null` nghĩa là chưa có snapshot để so sánh, không phải đã thay đổi. Trước khi kiểm tra trạng thái đã có snapshot, dừng launcher đang dùng kho cũ; khóa kho đang bận sẽ bị từ chối.

Chỉ khi tự quyết định dùng bản mới, chạy `Start Local.cmd` hoặc `bash "Start Local.sh"` **của bản mới**, truyền `--data-dir` trỏ tới **Kho sao chép**. Giữ nguyên vị trí cài vì đường dẫn Python trong môi trường có thể là tuyệt đối. Ghi lại Build ID, profile và SHA-256 của ZIP sao lưu. `receipt.json` đã lọc không chứa đường dẫn, tên dự án, token hay khóa; `journal.json` và `upgrade-probe.log` có đường dẫn riêng, không chia sẻ nguyên tệp.

Khi quay lui: dừng bản mới rồi mở **ứng dụng cũ + kho cũ**. Việc làm thêm trong kho sao chép vẫn giữ nguyên, không tự đồng bộ về kho cũ. Không đưa kho đã nâng schema cho bản cũ đọc. Nếu cần phục hồi ZIP trước nâng cấp, dùng `maintenance restore` sang **một tên thư mục mới khác**, với SHA-256 đã lưu, rồi dùng bản cũ mở bản phục hồi đó.

## Khi bị ngắt hoặc thất bại

Journal nguyên tử ghi mốc cuối: `reserved`, `verified_package`, `backed_up`, `installed`, `restored`, `ready`. Không có lệnh xóa tự động. Nếu bị ngắt giữa hai mốc, thư mục có thể đã tồn tại dù chưa ghi trong journal. **Không chạy đè, không di chuyển .venv và không xóa theo danh sách trong journal.** Xem trạng thái/log riêng, giữ ZIP đã xác minh và kho cũ, rồi thực hiện lượt mới với tất cả đích mới. Đây là phục hồi bằng lượt mới; chưa hỗ trợ tiếp tục một môi trường cài dở.

| Mã / mốc | Việc an toàn tiếp theo |
|---|---|
| `WORKSPACE_BUSY`, `BACKUP_BUSY` | Đợi bảo trì khác, dừng launcher/worker của kho nguồn rồi thử lại với đích mới |
| `UPGRADE_RECOVERY_REQUIRED` | Mở kho bằng bản cũ rồi đóng sạch để checkpoint SQLite WAL; không tự xóa WAL |
| `UPGRADE_PATH_LINK`, `UPGRADE_PATH_OVERLAP`, `UPGRADE_DESTINATION_EXISTS` | Chọn tên mới độc lập, không symlink/junction; giữ các tệp đang có |
| `UPGRADE_DISK_SPACE`, lỗi hệ điều hành khi ghi | Giải phóng chỗ trên từng ổ liên quan; giữ kho cũ và ZIP hoàn chỉnh |
| `UPGRADE_PACKAGE_CHANGED`, `UPDATE_*` | Dừng, lấy đúng bộ gói/release/chữ ký và xác minh khóa qua kênh tin cậy |
| `BACKUP_CHECKSUM_EXISTS`, `UPGRADE_BACKUP_CHECKSUM` | Kiểm tra ZIP và sidecar riêng; không ghi đè sidecar có sẵn |
| `UPGRADE_RUNTIME_MISSING`, `UPGRADE_LAUNCH_*`, `UPGRADE_PROBE_MISMATCH` | Không công bố bản mới sẵn sàng; giữ log riêng, dùng cặp cũ và báo mã lỗi |
| `UPGRADE_HISTORY_MISMATCH` | Dừng dùng bản mới, giữ cả hai kho để điều tra; không đồng bộ hay xóa dữ liệu |

Với bản chưa có công cụ: sao lưu và ghi SHA-256, giải nén vào thư mục trống, khôi phục ZIP sang kho mới, mở bản mới với kho mới; quay lại bằng cặp cũ. Không tái dùng `.venv` hoặc `offline-ready`. `OFFLINE_UPGRADE` yêu cầu thư mục giải nén mới; kho thử nâng cấp cũng phải là **bản sao riêng**.

## Bằng chứng và giới hạn

Các test `test_side_by_side_upgrade.py` tiêm lỗi sau từng mốc, sai gói, kho bận, đích trùng, thiếu dung lượng và lỗi sao lưu/cài/khôi phục/launcher. Probe trong unit test được thay bằng hàm giả; không coi đây là bằng chứng đã chạy bộ cài thật. Kết quả thực tế và ca chưa chạy ghi trong báo cáo PR. Cần tiếp tục ma trận Windows/Linux, ba profile, máy thật ngắt mạng và người mới ở #56/#67/#68. Không dùng công cụ này để tự cập nhật VPS hay cấu hình dịch vụ.
