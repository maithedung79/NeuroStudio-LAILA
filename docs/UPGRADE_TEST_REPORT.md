# Kiểm tra cài cạnh #140

Mốc gốc: `6ad0dc0`, đầu nhánh PR #156. Thay đổi được kiểm tra ở commit chứa báo cáo này; xem SHA chính xác trên PR. Máy Windows x64, Python 3.12.10, Node 24.13.1. Không sử dụng VPS, dữ liệu thật hoặc khóa phát hành thật.

| Kiểm tra | Quan sát |
|---|---|
| `pytest -q -rs` | 378 đạt, 29 bỏ qua, 7 cảnh báo, 360 giây. Chạy trước các sửa cuối của probe và thêm ca CLI; nhóm bị ảnh hưởng đã chạy lại bên dưới. Các ca bỏ qua cần Linux/broker/Docker/PyTorch. |
| `pytest -q tests/test_side_by_side_upgrade.py tests/test_maintenance.py tests/test_local3_install_and_backup.py tests/test_restore_files.py tests/test_backup_prune.py tests/test_update_verify.py` | 69 đạt, 3 bỏ qua; cảnh báo Starlette/AnyIO có sẵn. |
| `ruff check src tests scripts hatch_build.py`, `git diff --check`, `uv build --wheel` | Đạt. |
| Xem trước hai lần | Không tạo đích, không thay đổi kho; cộng dự trù dung lượng trên cùng ổ. SQLite đọc metadata bằng immutable, từ chối WAL chưa checkpoint. |
| Gián đoạn ở 6 checkpoint | Kho cũ và tệp canh còn nguyên; chạy lại vào đích cũ bị từ chối. |
| Gói bị tráo, thiếu chỗ, kho bận, đích trùng, checksum có sẵn | Từ chối trước cài; không ghi đè tệp canh. |
| Tiêm lỗi sao lưu/cài/restore/probe | Kho cũ còn nguyên; giữ ZIP + sidecar đã hoàn tất. Đây là lỗi tiêm trong test, không phải rút ổ đĩa hay làm đầy ổ thật. |
| Bộ cài tabular Windows thật | ZIP 125044012 byte, SHA-256 `4d5dabec1e131136908b9c28921d68304ed7d79aaa0d9663bab5a7e29adc1918`, Build ID đích `0.0.1b1+f4cf1ebf47d3`. Khóa Ed25519 thử sinh trong RAM; chữ ký, metadata và khóa công khai chỉ trong thư mục tạm. |
| `python tests/ops/side_by_side_upgrade.py --bundle <ZIP thử>` | PASS: hai revision, hai lượt CSV, hash dữ liệu và evaluation khớp; ghi tiến độ bài học; chạy inference và train mới trên kho sao chép; quay về bản cũ thấy kết quả ban đầu; mở lại bản mới đạt. Digest kho nguồn giữ nguyên trước khi mở lại bản cũ. |

Bài bộ cài dùng thư mục Unicode có khoảng trắng, không quyền quản trị, hai môi trường Python độc lập. Cài dependencies bằng uv offline/no-index/python-downloads=never từ ZIP. Máy vẫn có kết nối mạng; **chưa chứng minh máy đích thực sự ngắt mạng**. Chưa chạy Linux thật, profile analysis/cpu, trình duyệt nâng cấp, ma trận máy sạch hoặc người mới. Gói thử được tạo trong checkout đang phát triển, không phải wheel sạch của commit cuối; không dùng Build ID thử này làm mã phát hành chính thức. Wheel cuối đã dựng thành công riêng.

Hai lỗi được bài thật tìm ra và sửa: chọn nhầm python.exe mẫu của venv trong gói Windows; probe thiếu cookie phiên local. Ca CLI bổ sung phát hiện stdout cp1252 lỗi khi đường dẫn tiếng Việt; JSON CLI giờ escape Unicode, vẫn giữ nguyên giá trị khi đọc JSON.

CI của `38a26e9`: Ubuntu build, browser local, browser account và Docker CPU đạt; Windows frontend lỗi TS1149/TS1261 do cặp tên `ContextHelp.tsx` / `contextHelp.ts` kế thừa từ nhánh trước. Đã đổi tên component thành `ContextHelpPanel.tsx` và dựng lại assets. Tại Windows, 92 bài Node đạt, TypeScript/Vite đạt sau sửa. CI sẽ chạy lại ở SHA cập nhật; không coi kết quả ở SHA cũ là kết quả cho commit mới.

Phục hồi sau gián đoạn hiện dùng **lượt mới với các đích mới**, giữ nguyên thư mục dở để kiểm tra; chưa có tiếp tục cài vào cùng đích hoặc xóa tự động. Nhật ký có mốc và danh sách đường dẫn do công cụ tạo nhưng không được dùng làm lệnh xóa. Chưa đủ điều kiện đóng #56/#68 hoặc phát hành bộ cài có chữ ký thật. Hướng dẫn và mã lỗi ở [SIDE_BY_SIDE_UPGRADE.md](SIDE_BY_SIDE_UPGRADE.md).

## Sửa theo review độc lập 18/12

- Đối chiếu inventory đích với **nguồn**, trước và sau probe. Ngoài số lượng, kiểm tra dấu kiểm khóa dự án/revision/jobs/datasets/progress; thêm hồi quy xóa revision và đổi revision nhưng giữ nguyên số dòng. Đều dừng bằng UPGRADE_HISTORY_MISMATCH, không cấp receipt.
- Đưa `<backup>.sha256` vào kiểm tra trùng/lồng đích ngay trong plan. Sáu ca trùng/lồng installation, destination và operation bị chặn trước khi ghi.
- Chưa có snapshot đã xác minh thì status trả source_changed_since_snapshot=null, kể cả đã ghi source_digest trước bước backup. Các checkpoint sau snapshot mới trả boolean.
- ZIP có chế độ `offline_bootstrap.py --maintenance`, đặt app path rõ ràng và dùng -B cho tiến trình bảo trì. Lệnh ZIP trong tài liệu dùng Python của ZIP, -I -B và bootstrap, không dựa vào checkout/PYTHONPATH.
- Nhóm side-by-side/update verification/local install/maintenance: **62 đạt, 3 bỏ qua** trên Windows. Smoke dispatch bootstrap có fixture; bài ZIP Windows thật build `0.0.1b1+6aad07e4995f` đã chạy plan hai lần, apply, status và rollback từ thư mục ngoài checkout với PYTHONPATH bỏ trống; hai revision/hai CSV/inference/train mới/quay lui đều đạt. Driver đã chuyển sang CLI qua ZIP thật thay vì gọi thẳng hàm Python. Ca PowerShell/Bash có trong driver để kiểm chứng lệnh shell ở lượt đóng gói tiếp theo.
