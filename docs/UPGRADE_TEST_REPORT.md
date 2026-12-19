# Kiểm tra cài cạnh #140

## Cập nhật Linux hai bản · 19/12/2026

Driver nay nhận `--previous-bundle` để bắt buộc hai Build ID khác nhau khi thử nâng cấp. Trong namespace không có mạng ngoài, với root chỉ đọc, cache trống và tmpfs 6 GiB cho các đích thử, ZIP từ #158 `edce186` (`0.0.1b1+24ced4a9715d`) đã nâng cấp thành bản tích hợp #198 (`0.0.1b1+7a836e291ceb`) và quay lui thành công. Bash CLI chạy ngoài checkout; hai lần plan không thay kho/bản cài; giữ hai revision/hai lượt CSV, hash, evaluation, bài học và inference; train mới trên bản sao; mở lại đúng bản cũ/kho cũ và bản mới/kho mới. Khóa ký thử sinh trong RAM.

Lượt đầu trên ổ Cloud dừng đúng với `UPGRADE_DISK_SPACE`; không giảm ngưỡng trong mã. Lượt này kiểm tabular Linux, không thay cho Windows, analysis/cpu, máy sạch vật lý hoặc gián đoạn phần cứng. Xem [báo cáo tích hợp](INTEGRATION_STATUS_20261219.md) cho SHA, phạm vi bằng chứng và điều kiện nghiệm thu còn mở. Các kết quả bên dưới là lịch sử.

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

### Hướng dẫn, trạng thái tác vụ và profile bộ cài (#158)

- Cả sáu lệnh PowerShell/Linux trong hướng dẫn dùng bootstrap của ZIP tin cậy đã khởi tạo, có `-I -B`; không phụ thuộc thư mục hiện hành. Wheel/source có chỉ dẫn riêng. Test kiểm tra đủ plan/status/rollback của hai shell.
- Backend trả `local_active_jobs` từ toàn bộ tác vụ chưa kết thúc, không dùng queue dành cho tài khoản hoặc lịch sử phân trang. Hồi quy có một tác vụ chờ nằm ngoài 201 tác vụ hoàn tất, chuyển sang RUNNING rồi COMPLETED; số đếm 1/1/0.
- `installation_profile` lấy từ manifest cạnh đúng package đang chạy, đối chiếu build/platform/architecture và đọc có giới hạn. Metadata thiếu, cũ hoặc sai kiểu trả null. Engine đang chọn vẫn hiển thị riêng; không dùng engine.json để so receipt. Đây là nhận diện bộ cài, không phải xác minh chữ ký lại qua UI.
- Windows Python 3.12.10: toàn bộ pytest **396 đạt, 29 bỏ qua, 7 cảnh báo**, 591.65 giây. Các ca bỏ qua cần Linux/broker/Docker/PyTorch. Ruff và diff check đạt; Node **96 đạt**, TypeScript/Vite đạt; wheel dựng và cài sạch thành công.
- Chromium, Firefox và WebKit đều đạt bộ hướng dẫn và ca trạng thái mới: queue=null nhưng có một job chờ vẫn cảnh báo; sau hoàn tất không còn cảnh báo; đổi engine riêng không đổi đối chiếu profile bộ cài. Firefox có ba yêu cầu do phần mềm bảo vệ máy chèn vào, đã bị browser context chặn; không thay cấu hình hệ thống.
- CI #157 tại `f97e218` đạt năm job bắt buộc: build Ubuntu/Windows, browser local/account và Docker CPU. Hai job tùy chọn được skip theo workflow. #158 phải kiểm tra CI ở head sau commit mới.
- ZIP Windows cuối cho lượt sửa này: **125057592 byte**, SHA-256 `366f903a9fafad066027cf8d79b86636407f98ee06704bccf1b239324819e127`, Build ID `0.0.1b1+d7450e7dc956`. Driver CLI thật trả **PASS**: PowerShell plan ngoài checkout, hai lần plan không đổi metadata bộ cài/kho nguồn, apply/status/rollback, hai revision/hai CSV/hash/evaluation/inference/train mới và mở lại hai cặp bản cài–kho. Trên ZIP chưa có engine.json, profile bộ cài là tabular; thay riêng metadata engine sang cpu vẫn giữ tabular, rồi xóa metadata thử trước train. Không coi đây là thử engine CPU/PyTorch thứ hai. Khóa ký chỉ là khóa thử trong RAM; máy chưa ngắt mạng thật và chưa kiểm chứng Bash/Linux ở lượt này.
