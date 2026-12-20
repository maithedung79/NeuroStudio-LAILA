# Kiểm tra bộ nghiệm thu Local · 20/12/2026

**Báo cáo người dùng:** [Windows 11](LOCAL_WINDOWS_ACCEPTANCE_20261220.md) và
[Ubuntu 22.04/VPS](LOCAL_UBUNTU_ACCEPTANCE_20261220.md) đều đạt 4/4 nhóm tự động
và dọn dẹp, đúng mã `cc6c221` và payload đã giao. Người dùng xác nhận bản Ubuntu;
report gốc chỉ thu kernel/glibc. Chưa có T1–T7/UI hoặc xác nhận ngắt mạng;
các kết quả CI bên dưới vẫn giữ phạm vi riêng. VPS chạy Local không thay staging.

Mã bộ chạy: `cc6c2215a80c4107f711c925495034a8c4c395cd`, nhánh
`feat/web-cuda-worker`, PR #203. Không sửa mã ứng dụng trong `src/` hoặc
`apps/` so với `4ceb0d5`; đợt này thêm bộ nghiệm thu, tests và tài liệu.
Bản cũ dựng từ checkout sạch `007e718af87ad080f4b55ed0eebae0455b066797`.

Hướng dẫn và giới hạn: [LOCAL_ACCEPTANCE_KITS.md](LOCAL_ACCEPTANCE_KITS.md).

## Gói gửi người thử

| OS | Artifact | Dung lượng | SHA-256 do GitHub công bố |
|---|---|---:|---|
| Windows x64 | [Tải ZIP](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17362039664) | 1.243.242.756 byte | `db54c505df1637f25d1a7ddd5769b6aad0ed7bc82b02e503f298151fd1ce99a6` |
| Ubuntu x86_64 | [Tải ZIP](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17362602491) | 948.385.367 byte | `e9ca92fbab3d531cd642bd5eaf7dedcb3b16fa41c3f43c96b5c604032cb79840` |

Artifact giữ 30 ngày. Không cần Python/Git/Node; Python/uv, ba profile wheel
offline và bản cũ đã nằm trong gói. Windows có installer MSVC chính thức,
chỉ dùng nếu thiếu runtime, kiểm hash/chữ ký và có thể hỏi UAC; không tự reboot
hoặc gỡ runtime dùng chung. Chạy xong bộ giải nén tự xóa, giữ Reports và tệp lạ
người dùng tự thêm. ZIP tải về ban đầu ở ngoài bộ chạy không bị xóa.

## Bằng chứng từ artifact thực

[Local acceptance kits](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155)
đạt **5/5 job**: dựng native Windows/Ubuntu rồi tải lại chính artifact đã upload. BAT/SH xác
minh tệp trước chạy; verifier dùng đường dẫn có dấu, khoảng trắng, `! & ()`,
kiểm tra JSON/HTML/ZIP và dữ liệu đã xóa. Không dùng kết quả từ thư mục build
để thay cho artifact giao người thử.

| Máy CI | Tabular | Analysis | PyTorch CPU | Hai bản: upgrade/rollback | Dọn kho thử và bộ giải nén |
|---|---:|---:|---:|---:|---|
| Ubuntu 22.04 | 25,976 s | 34,441 s | 31,073 s | 17,521 s | Đạt, receipt không có lỗi |
| Ubuntu 24.04 | 34,500 s | 53,702 s | 44,143 s | 26,561 s | Đạt, receipt không có lỗi |
| Windows Server 2025 hosted | 42,516 s | 64,734 s | 73,015 s | 34,906 s | Đạt, receipt không có lỗi; exit code 0 |

Mỗi profile thực hiện cài mới no-index/cache trống, Iris, CSV 60 dòng có nhãn
cột thứ hai/UTF-8 BOM/ô trống, hai cấu hình cùng split, prediction, chạy Python
export độc lập, restart, backup SHA-256, restore sang kho mới và retrain.
Analysis có UMAP fit thật; CPU có Torch backward/optimizer thật. Upgrade dùng
hai Build ID thật, hai venv riêng, hai revision CSV, bài học, lịch sử và
retrain; quay lui bằng bản cũ từ backup cũ, xác nhận nguồn và backup không đổi.

| Nền tảng | Build ID ứng viên | Build ID cũ |
|---|---|---|
| Windows | `0.0.1b1+71ded8aae942` | `0.0.1b1+846af59bd41a` |
| Linux | `0.0.1b1+14d42f6b300d` | `0.0.1b1+c78e07eb9194` |

Hash nội dung theo OS có thể khác do line endings. Offline app dựng từ source
có `build.git_sha=null`; report ngoài cùng ghi SHA checkout sạch và hash từng
payload, còn app được đối chiếu bằng content Build ID. Không gọi đây là
receipt phát hành có chữ ký độc lập.

Local focused: **18 passed, 2 skipped** gồm 13 kiểm tra bộ nghiệm thu và 5
distribution; hai skip là test CMD chỉ chạy trên Windows. Native Windows có
**14 passed, 1 skipped**: hai ca mã thoát 0/7 sau khi xóa BAT đã đạt, skip duy
nhất thuộc symlink POSIX. Không nới assertion để che mã lỗi kết thúc.
Ruff/shell syntax/diff check đạt. Đã thử các API CSV/prediction/export/restart/
backup/restore/retrain trên môi trường phát triển; phần cài offline thật thuộc
ba job native ở trên. Phiếu loopback được smoke test bằng fixture cho render,
token sai bị từ chối và lưu trạng thái chưa quan sát; không tính là người mới.

Các workflow khác trên **cùng SHA `cc6c221`** đều đạt, không dùng run cũ hoặc
job bị hủy để thay thế: [Application checks 8/8](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332176),
[Client/Server 3/3](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332181),
[Windows NVIDIA tooling 2/2](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332165),
[Linux NVIDIA tooling 3/3](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332201).
Cộng với Local kits là **21/21 job**. Các job import CUDA trên hosted CI vẫn
không phải kết quả GPU vật lý. Commit ghi báo cáo sau đó chỉ thay tài liệu;
artifact tải ở trên cố định vào SHA bộ chạy đã kiểm tra, không gắn nhãn head
tài liệu thành một lần nghiệm thu phần cứng mới.

## Không mở rộng kết luận

CI có `automated_status=PASSED` nhưng `manual=null`,
`status=NEEDS_MANUAL_REVIEW`, mạng vật lý là `not_observed`. JSON và receipt
được kiểm riêng: dữ liệu thử đã xóa, sealed files đã xóa, tệp riêng đánh dấu
vẫn còn. Ubuntu xóa 4.884 tệp đóng gói (gồm bundle.json/SHA256SUMS).
Windows giữ đúng helper CMD nhỏ trong Reports, không nằm trong ZIP gửi người
review; toàn bộ sealed files gốc và kho thử đã xóa. MSVC đã có sẵn ở CI nên
không chạy cài hệ thống; kiểm nhánh thiếu/lỗi installer bằng unit, không giả
kết quả UAC trên máy mới. Đã tải ba ZIP báo cáo CI về và đối chiếu JSON/receipt
đúng SHA, bốn case mỗi OS, `manual=null`, không ghi novice/offline vật lý đạt.

ZIP báo cáo CI: [Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17363195417),
[Ubuntu 22.04](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17363205505),
[Ubuntu 24.04](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17363295413).

Chưa có kết quả người mới T1–T7 hoặc máy người thử ngắt mạng. T1 trong phiếu chỉ
kiểm mở app đã chuẩn bị, không chứng minh novice tự cài từ đầu. Bộ này không
phủ source/wheel install, toàn bộ modality, signed upgrade plan/apply/fault
injection/ba profile upgrade, mọi browser/device, staging #110 hoặc GPU
production. Không tự đóng #56/#66/#67/#68/#140/#141 hay issue cha.

Lượt đầu `8afa8be` lỗi builder cố dọn thư mục không được xuất bản (builder chỉ
xuất ZIP); đã sửa. Tại `bbe6d9c`, cả ba OS chạy đạt bốn case và xóa dữ liệu,
nhưng Windows verifier vẫn thất bại vì BAT tự xóa trước khi CMD đọc dòng cuối
và thiếu assembly khi gắn receipt ZIP. `4794ed2` sửa assembly, bổ sung MSVC và
guard directory alias; hai cách tự xóa BAT tại chỗ vẫn không giữ được mã thoát.
`cc6c221` chuyển quyền điều khiển CMD sang helper vài trăm byte trong Reports
trước khi xóa bộ cài. Helper được giữ ngoài ZIP báo cáo để CMD thoát bình thường;
không giữ Python, wheel, venv, cache hay dữ liệu thử.
