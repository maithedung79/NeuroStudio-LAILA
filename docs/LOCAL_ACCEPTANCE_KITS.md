# Bộ nghiệm thu Local Windows và Ubuntu

**Bản mới đã kiểm tra:** [gói đầy đủ, lệnh chạy và bằng chứng 21/21 job](LOCAL_FINAL_ACCEPTANCE_20261220.md),
mã `fd5d3b7`. Windows/Ubuntu 22.04/24.04 đều đạt 11/11 nhóm, 14 suite Chromium,
CLI thật và dọn sạch; báo cáo cũ giữ nguyên. Người mới và ngắt mạng vẫn cần
thao tác thật. VPS/tên miền/SMTP để sau theo yêu cầu người dùng.

[Gói tải và bằng chứng đã kiểm tra trên ba OS](LOCAL_ACCEPTANCE_VALIDATION_20261220.md)
tại mã bộ chạy `cc6c221` là bản bốn nhóm cũ, giữ làm lịch sử riêng. Bản mới
chạy đầy đủ Local theo mặc định; dùng artifact ở báo cáo mới phía trên.

Hai gói tự chứa được dựng bằng `scripts/build_local_acceptance.py` trên từng OS.
Workflow **Local acceptance kits** phát hành artifact `LAILA-Local-Acceptance-Windows-x64`
và `LAILA-Local-Acceptance-Ubuntu-x64`. Dùng artifact của đúng commit có cả ba
job verify Windows / Ubuntu 22.04 / Ubuntu 24.04 đạt. CI là bằng chứng tự động;
chưa phải kết quả người mới hoặc máy thật đã ngắt mạng.

## Người thử cần làm

1. Tải đúng artifact, giải nén toàn bộ vào thư mục mới, có quyền ghi và khoảng
   8 GiB trống sau giải nén. Nên dùng đường dẫn ngắn; không bỏ tệp riêng vào đây.
2. Nếu thử offline, tắt Wi-Fi/rút mạng **trước** khi mở bộ chạy. Không cần mạng
   trong quá trình test: Python, uv, wheel có hash, công cụ test và Chromium
   headless đi kèm. Khi console hỏi, nhập `OFFLINE` hoặc `SKIP` đúng thực tế.
   Bộ chạy chỉ đọc trạng thái adapter; không tự tắt mạng hoặc cấu hình máy.
3. Windows x64: `Run-Local-Acceptance.bat --final-local`. Ubuntu x86_64:
   `bash Run-Local-Acceptance.sh --final-local`. Không cần Python/Git/Node hoặc sudo. Windows
   thường không cần Administrator; nếu thiếu MSVC, installer chính thức đi kèm
   được kiểm hash/chữ ký và có thể yêu cầu UAC. Không tự reboot hay gỡ runtime
   dùng chung sau test; kết quả cài được ghi trong phần prerequisites.
4. Đợi phần tự động, dự kiến 30–90 phút tùy máy. Khi phiếu `NOVICE TEST` mở,
   người mới tự giải nén Client ZIP vào đường dẫn trên phiếu, rồi bấm mở lần đầu.
   Launcher sản phẩm cài venv mới vào gói vừa giải nén, dùng kho riêng; không
   mượn ứng dụng đã chuẩn bị bởi tự động. Ghi T1–T7, thời gian/gợi ý/lỗi. Bấm
   **Lưu lần thử này · mở kho sạch**, thử lại bước vướng và huấn luyện trên kho
   mới; giữ cả hai lần quan sát. Chưa thử thì để nguyên, không điền đạt hộ.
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
| #56 cài offline | Source launcher editable, wheel riêng, ba ZIP tabular/analysis/cpu, cache mới/no-index, Unicode/kho riêng; Iris và CSV rồi restart | Người thử ngắt mạng trước khi chạy; review báo cáo đúng OS/profile |
| CSV / export / backup | 60 dòng, nhãn cột thứ hai, ô trống; hai revision C=1/0.25 cùng split, prediction, Python export chạy độc lập, SHA-256 backup, restore và retrain | UI và trường hợp sử dụng ngoài các case đã ghi |
| Analysis / CPU | UMAP fit, Torch backward/optimizer, 8 tác vụ dựng sẵn, ModelGraph/export và bài học; JUnit không cho skip ở nhóm bắt buộc | Không bao gồm pretrained weights ngoài; review phạm vi từng test |
| #140/#141 | Hai build thật; CLI ký bằng khóa test tạm: plan hai lần/apply/status/rollback; kho cũ nguyên vẹn, làm việc mới ở bản sao; checkpoint/IO/space/lock/tamper regression; hướng dẫn offline trong browser | Review JUnit, receipt và phạm vi test key; không tuyên bố mất điện vật lý hay chữ ký production |
| #67 | Phiếu T1–T7 có bấm giờ, số gợi ý, tự giải nén/cài lạnh và mở kho sạch để thử lại; mặc định chưa thử | Người mới thật làm và ghi nhận; sửa điểm vướng trước duyệt |
| #66 | 14 suite Chromium: VI/EN, ba theme, keyboard/focus, dialog/download, desktop/320px, CSV/AutoML/Task Studio, guide; phiếu quan sát bổ sung | Review trạng thái màn hình trong suite/log và ghi chú thực tế; không coi mô phỏng viewport là điện thoại thật |
| #68 và issue cha | Báo cáo tổng hợp đúng SHA/Build ID/profile | Review toàn bộ tiêu chí, CI ứng viên, những phạm vi chưa phủ và các issue con |

Không kiểm thử staging #110 hoặc GPU production trong gói Local. Không tự
đóng issue. `READY_FOR_REVIEW` chỉ xuất hiện khi tự động đạt và đã có xác nhận
ngắt mạng, người mới đủ T1–T7, cài lạnh, thử lại/huấn luyện trên kho sạch; vẫn
phải đọc lỗi/ghi chú trước duyệt. `--automated-only` vẫn chạy Chromium nhưng bỏ
phiếu, giữ `manual=null` và mạng vật lý chưa quan sát. Exit 0 không đồng nghĩa
issue được nghiệm thu. `--basic` chỉ chạy bốn nhóm cũ để chẩn đoán.

**Tương thích CLI cũ:** native test đã phát hiện verifier chưa chấp nhận ba tên
launcher `Start LAILA Client.*`. Verifier mới chỉ thêm đúng ba tên này vào
allowlist, giữ kiểm tra chữ ký/hash/path. Vì không sửa mã của bản cũ `007e718`,
gói kèm thêm một ZIP generic thật của ứng viên để cập nhật CLI cũ trước; sau đó
CLI mới thực hiện plan/apply/status/rollback với chính ZIP Client. Cả hai ZIP
ứng viên phải có cùng content Build ID. Đây là chuyển tiếp tương thích, không
relabel hay chép vá app cũ. Thay đổi verifier làm Build ID ứng viên đổi; báo
cáo GPU phần cứng tại `4ceb0d5` vẫn giữ đúng phạm vi mã cũ, không gắn vào ID mới.

## Dựng và kiểm tra

Checkout bản cũ sạch vào `work/local-previous`, giữ checkout ứng viên sạch:

```bash
uv build --wheel
uv run --no-sync python scripts/build_local_acceptance.py --previous-source work/local-previous --wheel dist/neurostudio-0.0.1b1-py3-none-any.whl
```

Mỗi builder dùng chính `build_offline` của checkout tương ứng. Không relabel
mã mới thành bản cũ, không tái dùng venv cũ. Runtime điều phối lấy bản Python
portable đã pin URL/SHA trong cấu hình gói GPU; các payload dùng lock của app.
Manifest và SHA256SUMS kiểm tra toàn bộ tệp trước chạy. Các hash chống hỏng
gói; chúng không thay cho chữ ký phát hành độc lập.

CI tải lại artifact đã upload, chạy BAT/SH thật ở đường dẫn có Unicode, khoảng
trắng, `!`, `&`, dấu ngoặc; kiểm tra 11 nhóm, các giới hạn bằng chứng, ZIP báo
cáo và xóa toàn bộ tệp sinh ra. Cố ý thêm một tệp riêng để chứng minh nó được
bảo toàn. Bộ nghiệm thu vẫn cần người thật trên máy đích để tiến tới đóng issue.
