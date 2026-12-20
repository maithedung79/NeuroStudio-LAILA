# Bộ nghiệm thu Local Windows và Ubuntu

[Gói tải và bằng chứng đã kiểm tra trên ba OS](LOCAL_ACCEPTANCE_VALIDATION_20261220.md)
tại mã bộ chạy `cc6c221`; gồm kết quả dọn dẹp và giới hạn nghiệm thu.

Hai gói tự chứa được dựng bằng `scripts/build_local_acceptance.py` trên từng OS.
Workflow **Local acceptance kits** phát hành artifact `LAILA-Local-Acceptance-Windows-x64`
và `LAILA-Local-Acceptance-Ubuntu-x64`. Dùng artifact của đúng commit có cả ba
job verify Windows / Ubuntu 22.04 / Ubuntu 24.04 đạt. CI là bằng chứng tự động;
chưa phải kết quả người mới hoặc máy thật đã ngắt mạng.

## Người thử cần làm

1. Tải đúng artifact, giải nén toàn bộ vào thư mục mới, có quyền ghi và khoảng
   5 GiB trống sau giải nén. Nên dùng đường dẫn ngắn; không bỏ tệp riêng vào đây.
2. Nếu thử offline, tắt Wi-Fi/rút mạng **trước** khi mở bộ chạy. Không cần mạng
   trong quá trình test: Python, uv và wheel có hash của ba profile đều đi kèm.
3. Windows x64: nhấp đôi `Run-Local-Acceptance.bat`. Ubuntu x86_64:
   `bash Run-Local-Acceptance.sh`. Không cần Python/Git/Node hoặc sudo. Windows
   thường không cần Administrator; nếu thiếu MSVC, installer chính thức đi kèm
   được kiểm hash/chữ ký và có thể yêu cầu UAC. Không tự reboot hay gỡ runtime
   dùng chung sau test; kết quả cài được ghi trong phần prerequisites.
4. Đợi phần tự động. Khi phiếu mở, người quan sát ghi kết quả T1–T7 và UI; có
   CSV giả và nút mở ứng dụng với kho trống. Không biến bước chưa thử thành đạt.
   Bộ chạy đã chuẩn bị ứng dụng: T1 này chỉ kiểm tra mở Local, chưa chứng minh
   người mới tự cài đặt từ đầu. Muốn nghiệm thu việc tự cài, cần buổi riêng.
5. Bấm **Kết thúc** trên phiếu, đợi thông báo dọn dẹp xong, gửi ZIP trong `Reports`.
   `Ctrl+C` bỏ phần bằng tay và vẫn lưu kết quả có được. Không tắt cưỡng bức.

Mỗi report có SHA nguồn, hai Build ID thực, OS, profile, thời gian, kết quả
từng case, quan sát thủ công, log chọn lọc và receipt dọn dẹp. Không thu tên,
hostname, thông tin đăng nhập, dự án riêng hoặc dataset thật. Người thử xem
lại ghi chú tự nhập trước khi chia sẻ; ZIP chứa report JSON và HTML đọc offline.

## Dọn dẹp theo yêu cầu người dùng

Sau khi kết thúc (kể cả case lỗi), runner dừng cây tiến trình và xóa kho thử,
backup/export giả, venv và cache do **lần chạy đó** tạo. Launcher đợi Python
thoát rồi xóa các tệp đóng gói trong manifest: payload, Python portable và
launcher. Giữ `Reports`, không xóa tệp lạ người dùng tự thêm, không đụng dữ liệu
ngoài bộ chạy. ZIP tải về ban đầu không bị xóa. Muốn chạy lại phải giải nén lại.
Windows chuyển CMD sang helper vài trăm byte trong `Reports/launcher.cmd` trước
khi chạy PowerShell, giữ helper đó để CMD thoát đúng sau khi xóa bộ cài. Helper
không được đưa vào ZIP báo cáo; không giữ lại Python/thư viện/cache/kho dữ liệu.

`report.json.cleanup.test_data_deleted` ghi kết quả xóa dữ liệu thử;
`launcher-cleanup.json` trong ZIP và `Reports/cleanup.json` ghi kết quả xóa bộ
cài sau khi Python thoát. Không báo dọn sạch khi xóa thất bại. Mất điện, kill
cưỡng bức hoặc Python không khởi động có thể để lại tệp; cần đọc receipt và
chỉ xóa thư mục bộ thử đã giải nén sau khi chắc chắn không có dữ liệu riêng.

## Phạm vi bằng chứng

| Hạng mục | Bộ chạy thực hiện | Còn cần để nghiệm thu issue |
|---|---|---|
| #56 cài offline | ZIP thật, ba profile tabular/analysis/cpu, cache mới, no-index, đường dẫn Unicode/kho riêng; Iris và CSV rồi restart | Máy người thử đã ngắt mạng thật; ma trận source/wheel và điều kiện của issue |
| CSV / export / backup | 60 dòng, nhãn cột thứ hai, ô trống; hai revision C=1/0.25 cùng split, prediction, Python export chạy độc lập, SHA-256 backup, restore và retrain | UI và trường hợp sử dụng ngoài các case đã ghi |
| Analysis / CPU | UMAP fit thực và PyTorch backward/optimizer CPU thực | Các modality nâng cao không tự được tính đạt |
| #140/#141 | Bản cũ `007e718` tạo hai revision CSV/bài học; bản mới mở bản sao đã restore; quay lui bằng bản cũ; nguồn/backup không đổi; hai môi trường riêng | Signed release verify/plan/apply/receipt, interruption/disk-full/tamper và ma trận nâng cấp ba profile |
| #67 | Phiếu T1–T7: outcome, giây, số gợi ý, bước vướng; mặc định chưa thử | Người mới thật, tự cài trong buổi riêng, xử lý và thử lại các điểm vướng |
| #66 | Phiếu quan sát 10 màn hình, VI/EN, ba theme, bàn phím, download, desktop/320px/điện thoại thật ghi riêng | Điền bằng quan sát thực; thêm phiên trên trình duyệt/thiết bị khác và đủ trạng thái UI |
| #68 và issue cha | Báo cáo tổng hợp đúng SHA/Build ID/profile | Review toàn bộ tiêu chí, CI ứng viên, những phạm vi chưa phủ và các issue con |

Không kiểm thử staging #110 hoặc GPU production trong gói Local. Không tự
đóng issue; trạng thái tổng luôn yêu cầu review. `--automated-only` chỉ chạy
tự động, bỏ browser/phiếu, giữ `manual=null` và xác nhận mạng vật lý là chưa
quan sát. Exit 0 không đồng nghĩa issue được nghiệm thu.

## Dựng và kiểm tra

Checkout bản cũ sạch vào `work/local-previous`, giữ checkout ứng viên sạch:

```bash
uv run --no-sync python scripts/build_local_acceptance.py --previous-source work/local-previous
```

Mỗi builder dùng chính `build_offline` của checkout tương ứng. Không relabel
mã mới thành bản cũ, không tái dùng venv cũ. Runtime điều phối lấy bản Python
portable đã pin URL/SHA trong cấu hình gói GPU; các payload dùng lock của app.
Manifest và SHA256SUMS kiểm tra toàn bộ tệp trước chạy. Các hash chống hỏng
gói; chúng không thay cho chữ ký phát hành độc lập.

CI tải lại artifact đã upload, chạy BAT/SH thật ở đường dẫn có Unicode, khoảng
trắng, `!`, `&`, dấu ngoặc; kiểm tra bốn case, các giới hạn bằng chứng, ZIP báo
cáo và xóa toàn bộ tệp sinh ra. Cố ý thêm một tệp riêng để chứng minh nó được
bảo toàn. Bộ nghiệm thu vẫn cần người thật trên máy đích để tiến tới đóng issue.
