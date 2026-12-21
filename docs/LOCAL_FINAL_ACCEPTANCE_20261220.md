# Nghiệm thu Local đầy đủ · 20/12/2026

**Cập nhật 21/12:** [chủ dự án đã chấp nhận ngoại lệ](OWNER_ACCEPTANCE_20261221.md),
merge PR #203 tại `9fc43e6` và đóng #49/#56/#66/#67/#68/#129/#140/#141.
Các yêu cầu chờ thủ công/giữ draft dưới đây thuộc thời điểm trước quyết định đó.
Report gốc vẫn `manual=null`/`NEEDS_MANUAL_REVIEW`; không đổi thành đã thử với
người thật hoặc ngắt mạng vật lý. Staging #108/#110 và phần Web #126 còn mở.

Người dùng tạm bỏ **VPS, tên miền và SMTP**. Đợt này hoàn thiện bộ chạy Local
Windows x64 / Ubuntu x86_64; không thay trạng thái staging #110/#108 hoặc phần
server của #126. PR #203 vẫn là WIP GPU, không tự duyệt hay đóng issue từ CI.

**Báo cáo người dùng mới nhất:** [Ubuntu 22.04.5 thử lại ngày 21/12](LOCAL_UBUNTU_RETEST_20261221.md)
đạt **11/11 nhóm, UI 14/14, CPU 27/27, faults 92/92**, đúng bộ đầy đủ và năm
payload. Lỗi thiếu `libatk-1.0.so.0` ở [lượt trước](LOCAL_UBUNTU_FINAL_USER_REPORT_20261220.md)
đã hết. Runner báo dọn 5.783 tệp; bản ghi bổ sung khai báo dọn deps/cache riêng,
không sửa receipt gốc. Chưa có novice/offline vật lý; giữ NEEDS_MANUAL_REVIEW.

## Gói giao người thử

Mã bộ chạy: `fd5d3b72cf8a4dc602a0d55427d85b5c70ccdbae`.
Baseline thật: `007e718af87ad080f4b55ed0eebae0455b066797`.
[Local acceptance kits](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410)
đạt **5/5 job** trên đúng mã này. Artifact giữ 30 ngày; dùng đúng link đã
kiểm tra dưới đây. Commit tài liệu sau đó không thay mã bộ chạy/ứng dụng.

| OS | Artifact | Dung lượng | SHA-256 của artifact |
|---|---|---:|---|
| Windows x64 | [Tải ZIP](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410/artifacts/17374136436) | 1.849.698.414 byte | `3065075ad930c0238e5c7270c436cc766c298febbece184428ae74996ef29675` |
| Ubuntu x86_64 | [Tải ZIP](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410/artifacts/17374090515) | 1.576.237.723 byte | `ad9c1ce640382e4057f11fa8f5a59f3e270a65c62ccc344b75711f6559028e0e` |

Giải nén toàn bộ vào thư mục mới, còn ít nhất 8 GiB trống **sau giải nén**.
Ngắt Wi-Fi/rút mạng trước chạy nếu nghiệm thu offline; trả lời `OFFLINE` hoặc
`SKIP` đúng thực tế. Bộ chạy chỉ đọc trạng thái adapter, không tự ngắt mạng.

Windows: mở CMD thường trong thư mục giải nén, không chọn Run as administrator.
Ghi chú nếu phiên thử được nâng quyền; UAC riêng của installer MSVC không nâng
quyền tiến trình app. Lệnh:

```bat
Run-Local-Acceptance.bat --final-local
```

Ubuntu 22.04/24.04 desktop:

```bash
bash Run-Local-Acceptance.sh --final-local
```

Python, uv, wheel đã pin hash, công cụ test và Chromium headless nằm trong gói.
Không cần Python/Git/Node/pip, WSL hoặc PowerShell 7. Windows sử dụng PowerShell
5.1; nếu thiếu MSVC, installer Microsoft đi kèm được kiểm hash/chữ ký và có thể
hỏi UAC. Không tự reboot hoặc gỡ runtime dùng chung. Ubuntu cần thư viện nền
của desktop; bộ chạy không chạy sudo/apt hay cấu hình server.

## Bằng chứng tự động

Cùng SHA `fd5d3b7`: [Application checks 8/8](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948481),
[Client/Server 3/3](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948406),
[Windows NVIDIA tooling 2/2](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948429),
[Linux NVIDIA tooling 3/3](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948484).
Cộng Local kits là **21/21 job**. Hosted CUDA import không được tính là GPU
phần cứng. Không dùng bằng chứng bốn nhóm `cc6c221` để thay cho bộ mới.

Đã tải ba ZIP báo cáo CI, kiểm CRC, commit sạch, đủ 11 case và 14 browser
scripts mỗi OS; đối chiếu report JSON trong/ngoài ZIP, receipt sealed cleanup,
JUnit không có hostname, và báo cáo cũ không bị gắn receipt mới. Không tải
kit hàng GiB về Cloud; chính ba job native tải lại và xác minh artifact giao thật.
Host focused 65 passed/2 Windows-only skips; bộ chạy 18 passed/2 skips, Ruff,
Bash/JS syntax và diff check đạt. Smoke phiếu bằng Chromium là fixture, không
được tính thành nghiệm thu người mới.

11 nhóm: tabular, test-runtime, source-install, wheel-install, analysis, cpu,
cpu-advanced, side-by-side-upgrade-rollback, signed-cli-upgrade, upgrade-faults,
browser-local. Native verifier tải lại artifact đã upload, chạy BAT/SH ở đường
dẫn Unicode/`! & ()`, kiểm JSON/HTML/ZIP, exit code và dọn sạch.

- Source launcher cài editable offline; wheel riêng; ba ZIP Client dùng cache
  mới/no-index. Mỗi lượt có Iris, CSV 60 dòng nhãn cột thứ hai/ô trống, hai cấu
  hình cùng split, prediction, Python export chạy thực, restart, backup/hash,
  restore kho khác và retrain. Analysis có UMAP; CPU có Torch backward/optimizer.
- CPU nâng cao: 27 test, không cho skip; tám tác vụ dựng sẵn, ModelGraph,
  standalone export, khám phá và bài học. Không tải pretrained weights ngoài.
  Công cụ pytest/httpx/UMAP chỉ được bổ sung vào venv CPU tạm sau khi kiểm tra
  profile CPU gốc, không gọi venv bổ sung này là môi trường CPU nguyên bản.
- CLI thật: hai build khác nhau, plan hai lần, apply/status/rollback, lịch sử,
  nguồn cũ không đổi, việc mới ở bản sao. Metadata ký bằng khóa **test tạm**,
  không phải release production. Gói generic thật cập nhật CLI legacy trước,
  rồi CLI mới plan/apply/status/rollback bằng chính ZIP Client.
- Faults: JUnit giữ số test/skip và lý do theo OS. Checkpoint/IO/space/locks/
  tamper injection, không tuyên bố đã rút điện hoặc làm đầy ổ đĩa vật lý.
- 14 suite Chromium: CSV, AutoML, lịch sử >200 jobs, restore/export, Task Studio,
  VI/EN, ba theme, 1440/320px, keyboard/focus, chẩn đoán và hướng dẫn nâng cấp.
  Receipt thật từ CLI được nhập vào guide; cùng build nhưng khác kho phải báo
  khác. Fixture riêng kiểm các trường hợp khớp/sai/malformed/reload/clipboard.
  Shell khôi phục được parse bằng Bash trên Linux, PowerShell 5.1 trên Windows.
  Firefox/WebKit thuộc CI ứng dụng riêng; không gọi viewport là điện thoại thật.

| Máy native CI | Nhóm tự động | CPU nâng cao | Upgrade faults | Chromium | Dọn dẹp |
|---|---:|---:|---:|---:|---|
| Windows Server 2025 | 11/11, 21 phút 9 giây | 27/27, 0 skip | 87 passed, 5 skip theo POSIX | 14/14 · 151.0.7922.34 | Đạt; helper CMD nhỏ, báo cáo cũ không đổi |
| Ubuntu 22.04 | 11/11, 15 phút 30 giây | 27/27, 0 skip | 92/92, 0 skip | 14/14 · 151.0.7922.34 | Đạt; 5.783 sealed files, báo cáo cũ không đổi |
| Ubuntu 24.04 | 11/11, 15 phút 17 giây | 27/27, 0 skip | 92/92, 0 skip | 14/14 · 151.0.7922.34 | Đạt; 5.783 sealed files, báo cáo cũ không đổi |

| Nền tảng | Ứng viên | Baseline |
|---|---|---|
| Windows | `0.0.1b1+ed540f2d392d` | `0.0.1b1+846af59bd41a` |
| Linux | `0.0.1b1+7328f903e6b1` | `0.0.1b1+c78e07eb9194` |

Hash theo OS có thể khác vì line endings. Source/offline build có git_sha null;
report ngoài ghi SHA checkout sạch và hash từng payload. Generic và Client
ứng viên phải có cùng content Build ID, không relabel bản mới thành bản cũ.

Báo cáo CI: [Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410/artifacts/17374583087),
[Ubuntu 22.04](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410/artifacts/17374234535),
[Ubuntu 24.04](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50644948410/artifacts/17374740580).
Windows skip ba ca đối kháng rename POSIX, một tên chứa backslash và một
filesystem phân biệt hoa/thường. Giữ nguyên lý do skip trong JUnit; không
gọi các ca đó là Windows pass.

## Lỗi đã được native test phát hiện và sửa

- Verifier từ chối tên launcher `Start LAILA Client.*`: thêm đúng ba tên vào
  allowlist, vẫn kiểm signature/hash/path và từ chối chương trình root khác.
  CLI legacy được cập nhật bằng generic ZIP thật trước, không vá/relabel bản cũ.
- Readiness trình duyệt chưa bắt TimeoutError khi Windows trả HTTP chậm: retry
  trong deadline, vẫn đối chiếu index/assets, không bỏ assertion.
- Test shell chọn nhầm Windows bash.exe của WSL chưa cài distro, và đòi pwsh:
  dùng shell native của OS; không thêm Git/WSL/PS7 vào điều kiện chạy bộ portable.
- Python con chạy -E/-I có thể bỏ qua biến cấm bytecode, để lại cache stdlib:
  runtime điều phối được sao chép vào work tạm trước tạo venv test, nên cả cache
  nền của interpreter cũng bị xóa; không xóa tệp lạ để che phần dư.
- Launcher từng gắn receipt vào mọi ZIP trong Reports: dùng handoff của đúng
  lượt hiện tại. Verifier đặt sẵn báo cáo cũ chưa hoàn tất và handoff cũ, rồi
  kiểm báo cáo cũ không đổi byte nào, handoff hiện tại được tiêu thụ.

Sửa verifier làm Build ID ứng dụng đổi so với `4ceb0d5`; adapter GPU/UI không
đổi trong đợt này. [Báo cáo GPU Windows](GPU_NATIVE_ACCEPTANCE_20261220.md)
vẫn thuộc đúng SHA/Build ID cũ, không được gắn vào ứng viên mới.

## Phần cần người thật và việc đóng issue

Sau tự động, phiếu `NOVICE TEST` yêu cầu người mới tự giải nén Client ZIP rồi
mở launcher lần đầu trên môi trường/kho mới. Có timer T1–T7, số gợi ý, chỗ
vướng, nút lưu lần đầu và mở kho sạch để thử lại. Training cũ từ backup không
được tính là training mới. Phiếu đã gửi trước reset vẫn được giữ nếu Ctrl+C.
HTML/HTTP protocol đã smoke bằng fixture; không tính đó là người mới thật.

CI phải giữ `manual=null`, mạng vật lý `not_observed`,
`status=NEEDS_MANUAL_REVIEW`. `READY_FOR_REVIEW` chỉ ghi đủ: tự động đạt, xác
nhận ngắt mạng, người mới đủ T1–T7/tự giải nén, cài lạnh, retrain trên kho sạch,
không còn UI fail đã ghi. Vẫn cần đọc ghi chú, hint và trạng thái chưa thử.

| Issue | Bằng chứng bộ này bổ sung | Còn cần |
|---|---|---|
| #56 | Source/wheel/ba ZIP, version/Build ID, offline no-index, cache mới, restart, OS | Máy người thử ngắt mạng trước chạy, báo cáo đúng gói/OS |
| #66 | 14 suite và CI Firefox/WebKit riêng; phiếu quan sát UI | Review ma trận trạng thái, lỗi/ghi chú thực tế; không tự đánh đạt từ phiếu trống |
| #67 | Tự giải nén/cài lạnh, T1–T7 có thời gian/gợi ý, clean retest | Người mới thật thao tác, sửa điểm vướng rồi ghi kết quả thử lại |
| #68/#49 | Tổng hợp Local/các tác vụ và evidence đúng SHA | Review tiêu chí và các issue con, ứng viên tích hợp |
| #140/#141/#129 | CLI ký test thật, hai build, generic→Client, faults, guide/receipt | Review phạm vi; #129 là kế hoạch sau Beta 2, không tự thêm release gate |
| #110/#108/phần server #126 | Không nghiệm thu trong đợt này | Hoãn theo yêu cầu người dùng; không yêu cầu VPS/DNS/SMTP lúc này |

## Dọn và gửi kết quả

Bấm Kết thúc, đợi console báo dọn xong, gửi ZIP của lượt mới trong Reports.
Xóa work/kho thử/venv/cache/Chromium tạm/bộ giải nén theo manifest; giữ Reports và
tệp lạ của người dùng. Windows giữ helper CMD nhỏ để thoát đúng sau tự xóa.
JSON/HTML/JUnit/log có redaction đường dẫn và bỏ hostname khỏi JUnit; không
đóng gói dataset/DB/wheel. Báo cáo cũ giữ nguyên. ZIP tải ban đầu không bị xóa;
người thử có thể xóa nó sau khi đã giữ report. Không tự đóng issue từ exit 0.

Các report người dùng [Windows 11](LOCAL_WINDOWS_ACCEPTANCE_20261220.md)
và [Ubuntu 22.04/VPS](LOCAL_UBUNTU_ACCEPTANCE_20261220.md) tại `cc6c221`
giữ nguyên bằng chứng bốn nhóm cũ. VPS Local không thay staging hoặc GPU Linux.
