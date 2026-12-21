# Bàn giao Neuro Studio · 17/12/2026

> WIP GPU mới nhất: đọc [bàn giao GPU nhiều hãng](GPU_MULTI_VENDOR_HANDOFF.md) và [prompt tiếp tục](NEXT_AGENT_PROMPT.md). Nhánh `feat/web-cuda-worker` chưa hoàn tất/chưa nghiệm thu GPU thật, chưa merge vào main. Người dùng yêu cầu dừng code để bàn giao.

> Mốc mới nhất 19/12: #198 đã merge vào main tại `5dc1c58`, CI main `50499790271` đạt. [Nghiệm thu #133/#134/#142–#144 và bản sửa tiếp theo](ACCEPTANCE_133_144_20261219.md) nằm trong PR #201. Các ghi chú “chưa merge” bên dưới là lịch sử.

> Cập nhật 19/12/2026: bản tích hợp #198 đã nhận #200 và giữ các sửa engine/nâng cấp. Xem [trạng thái hiện tại và đối chiếu 34 issue](INTEGRATION_STATUS_20261219.md) trước các mốc lịch sử bên dưới.

## Cập nhật #199 · tham số mở kho sau khôi phục

Nhánh `fix/199-codex-restore-shell-path`, mã sản phẩm `39d466e`, thêm tham số riêng cho Bash/PowerShell và giữ đường dẫn nguyên văn. 96 Node, 36 backend liên quan và bốn hành trình restore Chromium đạt. Xem [bằng chứng và giới hạn](RESTORE_SHELL_ARGUMENTS_199.md). Chưa merge; đối chiếu CI đúng head PR trước khi tích hợp. Không thay nhánh #197/#198 hoặc đóng issue nghiệm thu.

[Tiếp quản](HUONG_DAN_TIEP_QUAN.md) · [Kế hoạch](MASTERPLAN.md) · [Nghiệm thu Local 1–8](LOCAL_ACCEPTANCE.md) · [Báo cáo kiểm thử](WEB_TEST_REPORT.md) · [Việc nhóm](TEAM_ISSUES.md) · [Cài đặt](LOCAL.md) · [Thử với người mới](NOVICE_USABILITY_SCRIPT.md)

## Bàn giao ngày 17/12/2026

Bắt đầu từ `origin/main`. #119 đã gộp tại `7764751`, [#120](https://github.com/maithedung79/NeuroStudio-LAILA/pull/120) tại `fc73e3f` và [#121](https://github.com/maithedung79/NeuroStudio-LAILA/pull/121) tại `209a354`. Xem [Phase 4](MASTERPLAN.md) để đối chiếu bốn PR kỹ thuật và hai luồng nghiệm thu.

| Mốc tích hợp | Nội dung |
|---|---|
| [#75](https://github.com/maithedung79/NeuroStudio-LAILA/pull/75) và [#91](https://github.com/maithedung79/NeuroStudio-LAILA/pull/91) · `14df85c` | Local 1–8, [CI Windows và Ubuntu](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49937309879) |
| [#116](https://github.com/maithedung79/NeuroStudio-LAILA/pull/116) · `7f9d0c8` | Web 1–3 và Phase 2, gồm các [bản sửa review](REVIEW_HANDOFF.md) |
| [#117](https://github.com/maithedung79/NeuroStudio-LAILA/pull/117) · `d1b2cf6` | Lịch sử phân trang, nhận diện bản dựng, bảo vệ bản sao lưu, PyTorch và TypeScript |
| [#118](https://github.com/maithedung79/NeuroStudio-LAILA/pull/118) · `1d9ae49` | So sánh lượt chạy, Model Card, [8 nhóm CI](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49974559994) |
| [#119](https://github.com/maithedung79/NeuroStudio-LAILA/pull/119) | Thử ZIP, worker cô lập, giao diện Windows và mất kết nối khi đọc cột CSV (`b63cc12`) |

**Chưa đủ bằng chứng nghiệm thu #68.** Cần máy sạch ngắt mạng (#56), Safari và điện thoại thật (#66), [thử với người mới](NOVICE_USABILITY_SCRIPT.md) (#67). Với #110 cần môi trường staging hai UID, HTTPS và SMTP theo [sổ tay vận hành](PRODUCTION.md). Xem [ma trận đã thử](LOCAL_ACCEPTANCE.md) và [kết quả theo bản dựng](WEB_TEST_REPORT.md).

### [PR #120](https://github.com/maithedung79/NeuroStudio-LAILA/pull/120) · Khôi phục dự án nhập CSV

Bản sửa `c173a27` tích hợp lại `7c17197` từ nhánh bàn giao #83. Tại `172f229`, Chromium 156 đã qua [ca mất phản hồi khi hai dự án dùng chung CSV](../tests/browser/local_import.py). Kiểm tra hai tài khoản xác nhận mã 403 khi dùng tác vụ của người khác, 409 khi chọn sai dữ liệu và chỉ có một dự án khi gửi lại yêu cầu hợp lệ. Xem [hợp đồng API](API.md) và [thử nghiệm nâng cấp](WEB_TEST_REPORT.md).

## Lịch sử ngày 16/12/2026

### Các thay đổi sau `fdd1ae9`

| Phạm vi | Commit và kết quả |
|---|---|
| Cài đặt · [#56](https://github.com/maithedung79/NeuroStudio-LAILA/issues/56) | Sau `9159833`, trình khởi động tạo tệp tạm riêng để kiểm tra quyền ghi. [Bài cài mới](../tests/ops/local_launch.py) đã bắt được việc xóa tệp có sẵn trên cả mã nguồn và ZIP trước khi sửa. Trên Linux, cả hai bản đã giữ nguyên tệp, huấn luyện Iris và CSV rồi mở lại ngoại tuyến. Kiểm tra thêm `.tools/.write-probe` trong bước cài từ mã nguồn của CI Windows. |
| Dự đoán và xuất dữ liệu | `e215ba6` dùng nhãn do SVM dự đoán ngay cả khi xác suất lớn nhất thuộc lớp khác. `37853b6` tách cột gốc trùng tên khỏi cột kết quả. `8e7480b` giữ kiểu boolean khi phân cụm. `b23fdc3` khôi phục kiểu theo hồ sơ CSV đúng chủ sở hữu cho lượt cũ. |
| Bản nháp | `53c3e53` giữ thay đổi khi chờ nhân bản dự án. `12c6191` giữ nháp ghi chú theo lượt khi đổi bước. |
| Khám phá dữ liệu | `cd9ffc9` gắn kết quả và ZIP về muộn với đúng lượt. `8265493` xử lý UMAP với ba mẫu. `774a804` cập nhật đặc trưng khi đổi CSV hoặc cột đích. |
| Dự báo | `b202d1a` giữ đánh giá và dự báo đúng lượt khi đổi lựa chọn. `40ed883` đọc cửa sổ và số bước dự báo đã huấn luyện từ cấu hình khi dùng ZIP tùy chỉnh. |
| Năm commit được đồng bộ từ nhánh chung | `8544176` và `e6003fb` xử lý văn bản trùng giữa các tập ở #63. `c65c578` sửa lịch học khi tăng số epoch ở #60. `8e16b52` phân biệt nhãn `(missing)` và ô trống ở #52. `cb2a31c` xuất lại được lượt phân cụm cũ ở #82. |

**Bằng chứng** · [CI của `40ed883`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49772922018) đạt trên Ubuntu và Windows. Trên Linux, 257 bài Python với các thành phần tùy chọn, 42 bài Node và 11 kịch bản Chromium đều đạt. Xem [cách kiểm tra và giới hạn](WEB_TEST_REPORT.md#kiểm-thử-40ed883) trước khi dùng các kết quả này để nghiệm thu.

**Việc tiếp theo** · [Kế hoạch `88d4085`](MASTERPLAN.md) bổ sung [#105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105) và [#106](https://github.com/maithedung79/NeuroStudio-LAILA/issues/106) ở mức P1, [#107](https://github.com/maithedung79/NeuroStudio-LAILA/issues/107) ở mức P2 cho lộ trình [#92](https://github.com/maithedung79/NeuroStudio-LAILA/issues/92). Lỗi [#105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105) vẫn tái hiện được. Nếu danh sách báo trống, kiểm tra lượt theo mã trước khi kết luận mất dữ liệu. Các bước lấy và đẩy mã ở [hướng dẫn `bcf758b`](HUONG_DAN_TIEP_QUAN.md) đã chuyển sang nhánh #91.

---

## Mốc 15/12/2026 · Hoàn thiện Local 1–8 (`#49`–`#68`, `#76`–`#90`) trên `fix/local-issues`

Các mục từ đây trở xuống ghi lại kết quả và chỉ dẫn của các đợt trước.

- **Nhánh & PR:** `fix/local-issues` chồng trực tiếp lên `feat/49-thedung-local-complete@88e8501` (đang mở PR `#75` vào `main@13c8305`). Đã mở PR từ `fix/local-issues` vào `main` để review (**không tự merge PR nào và không tự đóng PR `#75` hay các issue `#49`–`#90`**).
- **Các mốc chính sau `88e8501`:**
  - Local 6 (`#77`–`#84`): `67dbd30` → `6123c4e` (xử lý đủ 8 nhận xét review PR `#75`: giữ nháp 2 tab, race backup copy, gắn retry đúng dự án/revision, cô lập inference theo run, phục hồi lỗi đọc import, mẫu synthetic không `NaN`, tách hướng dẫn mã nguồn/offline, chặn JSON `null` và hiển thị đủ mảng dự đoán).
  - Local 7–8 (`#85`–`#90`): `d90123b` → `88421a8` (Thư viện dữ liệu tại trang chủ, Sổ thí nghiệm có revision & diff snapshot, Dự đoán CSV theo lô trong trình duyệt, Kiểm tra sẵn sàng ngoại tuyến chặn mạng bằng `addaudithook`, Báo cáo thí nghiệm HTML độc lập song ngữ in A4, Khôi phục ZIP sao lưu hai pha từ giao diện).
  - Bổ sung & gia cố: `463fd55` (`#67` kịch bản & CSV tiếng Việt `diem_thi_mau.csv`), `c410cf6` (`#60` assert số tham số, từ chối GPU/thiếu RAM/resume không khớp), `be5bfea` → `f00f2d4` (sửa nháp split sai khi khôi phục, thống nhất `tabular_frame`, chống phản hồi so sánh/xuất về muộn, ghi chú tách theo run, bảo vệ điểm lớp trùng tên `accuracy` kể cả run cũ, diễn tập nâng cấp/quay lui `local_upgrade.py`), `5d496ea` (`#82` khôi phục `feature_dtypes` từ `pipeline.joblib` khi xuất run cũ), `04800e2` (`#66`/`#76` kiểm tra A11y/320px cho bảng Local 6–8 trên 3 trình duyệt), `af59907` (`#66` ngắt request/timer/`EventSource` tại `pagehide` giúp WebKit 26.5 đạt 0 `pageerror`).
- **Kiểm chứng mới nhất (Windows 11 x64, `04800e2` → `af59907`):** `npm test` 42/42, `vite build` sạch (`LF`), Ruff 0 lỗi, `pytest` 220 passed / 11 skipped, wheel + offline bundle `115.2 MB` + `local_launch.py` (source & bundle) PASS, toàn bộ E2E Chromium (`local_journey`, `local_import`, `local_tabular_e2e`, `local_4a_e2e`, `local_extensions`, `web_journey`, `local_upgrade`) PASS, `local_a11y_and_help` PASS trên Chromium/Firefox/WebKit, `local_journey` **PASS 15/15 với 0 `pageerror`** trên Chromium, Firefox và WebKit (2/2 lượt liên tiếp), PyTorch CPU + UMAP cô lập PASS 17/17 (0 skip).
- **Việc còn lại cần quyết định / phần cứng / con người:** review & quyết định giữ/đóng PR `#75` sau khi review PR từ `fix/local-issues` (**không tự merge**), thử nghiệm người dùng mới thật (`#67`), máy thứ hai thật sự tách mạng (`#56`), GPU NVIDIA CUDA thật, điện thoại/Apple Safari thật, và sign-off `#68`.

## Hoàn thành Local 1–5 (`#49`–`#68`) trên `feat/49-thedung-local-complete`

- **Nhánh & PR:** tách từ `main` (`13c8305`) sang `feat/49-thedung-local-complete`, triển khai trọn vẹn cả **20 issue (`#49`–`#68`)** và mở **1 PR chờ review** (**không merge, không đóng issue**).
- **Các mốc chính:** `e863696` (#50 import CSV/ảnh) → `1ba154f` (#51–#55 bảng/validation/provenance/so sánh/export parity) → `5f27e7f` (#56–#57 offline bundle & atomic backup/restore) → `ecfc44c` (#58–#59 Exploration Studio & Learning Studio) → `d51c12d` (#60–#65 ModelGraph PyTorch & 8 Task Studio workflows) → `16ec153` & `5677a9d` (#66–#67 a11y/contrast/responsive, WebKit local sync, redaction `/api/v1/system/diagnostics`, đa trình duyệt) → tài liệu nghiệm thu & CI.
- **Việc còn lại cần phần cứng/con người bên ngoài máy hiện tại:** test PyTorch CUDA trên GPU NVIDIA thật, thử nghiệm chuyển sang máy thứ hai thật sự tách mạng, test trên điện thoại vật lý & Apple Safari thật, buổi thử nghiệm với người dùng mới theo [NOVICE_USABILITY_SCRIPT.md](NOVICE_USABILITY_SCRIPT.md), và review + sign-off PR từ con người.

## Mục tiêu hiện tại · Hoàn thiện local trước khi mở web

Tiếp tục trên `feat/local-beta-checks` theo [kế hoạch](MASTERPLAN.md), giữ nguyên nhánh. Việc đầu tiên là thêm kiểm thử nút **Nhập CSV** trên trang chủ và sửa lỗi tạo nhầm dự án Iris khi nhập thất bại. Xem [ba ca đã thử](WEB_TEST_REPORT.md#nhập-csv-từ-trang-chủ). Hành trình CSV qua API hiện tại vẫn cần giữ để kiểm tra so sánh, xuất và khôi phục.

[CI của `87eeaaf`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49460307060) đạt trên cả hai hệ điều hành. Khi kiểm tra [PR #48](https://github.com/maithedung79/NeuroStudio-LAILA/pull/48), đối chiếu CI với SHA cuối của PR và với commit gộp trên main. Ngoại lệ phê duyệt chỉ áp dụng cho PR #48 sau kiểm thử. Chưa phát hành ZIP công khai hay triển khai máy chủ.

## Bản cá nhân sau PR #47

[PR #47](https://github.com/maithedung79/NeuroStudio-LAILA/pull/47) đã gộp vào main ở `7d0bfe2`. [PR #48](https://github.com/maithedung79/NeuroStudio-LAILA/pull/48) trên nhánh `feat/local-beta-checks` bổ sung tải JSON khi hết chỗ lưu và kiểm tra cả ba mục của kế hoạch trước trên Windows và Ubuntu. Xem [báo cáo](WEB_TEST_REPORT.md) và [cách cài](LOCAL.md). Chỉ chạy bản cá nhân trên loopback.

## Cài đặt Windows và khôi phục bản nháp

[PR #47](https://github.com/maithedung79/NeuroStudio-LAILA/pull/47) dùng nhánh feat/local-studio. Khi lưu thất bại có thể tải JSON, thử lại hoặc phục hồi sau khi tải lại trang. CI Windows ở e0cc8bd thiếu Get-FileHash, đã chuyển sang SHA-256 và giải nén bằng .NET.

## Khởi động bản cá nhân · 15/12/2026

Hai launcher mới cài CPU bằng tệp khóa và bật `--local`. Bản ZIP offline có thêm lựa chọn Start Local. Trình khởi động cũ vẫn mở tài khoản.

## Bàn giao trước khi gộp PR #42 · 15/12/2026

Chủ dự án yêu cầu gộp PR #42 vào main sau kiểm thử. [CI Ubuntu và Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49444351263) đạt ở `08991ed`. Đã hoàn thành và xóa vĩnh viễn #3, #24–#29 theo xác nhận của chủ dự án. Đối chiếu trạng thái PR và SHA trên main trước khi viết tiếp. Nếu PR đã gộp, hỏi chủ dự án về nhánh tiếp theo. Các chỉ dẫn giữ PR mở trước đây là lịch sử. Việc gộp mã không cho phép triển khai công khai.

## Tích hợp công việc nhóm sau `bb16102` · 15/12/2026

Đã sửa #25 để thay đổi bảng users, các chỉ mục tài khoản và cột chủ sở hữu trong cùng giao dịch. Khi cập nhật meta thất bại, SQLite hoàn tác cả thay đổi session_version. Chạy lại được với tài khoản cũ và dữ liệu NULL. Xem [đối chiếu theo thành viên](TEAM_ISSUES.md) và [kết quả](WEB_TEST_REPORT.md).

## Diễn tập cô lập · 15/12/2026

[CI Ubuntu và Windows của `3074371`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49442810191) đã đạt, gồm cả kiểm thử Node. [Báo cáo](WEB_TEST_REPORT.md) có 187 bài Python đạt với Docker, 42 bài Node, 256 yêu cầu HTTPS, hai chế độ SMTP thử và nâng cấp từ main. Đã thêm [bài hết đĩa](PRODUCTION.md#diễn-tập-hết-chỗ-khi-sao-lưu-và-phục-hồi) với hai ổ RAM giới hạn riêng.

**Chưa đủ điều kiện triển khai.** Broker nghiêm ngặt từ chối mở socket do cgroup v2 driver `none`. Khi có máy thử được phép, xác nhận `--require-limits`, hai UID systemd, TLS, thư, dung lượng và khôi phục. Không bỏ cờ trong unit triển khai. Các mốc bên dưới là lịch sử.

## Kiểm tra bản cài và CI sau `905cf46`

[CI sửa sao lưu](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49442496391) đã đạt. Bổ sung npm test trước build và kiểm tra Ruff cho scripts. Đã sửa ba lỗi Ruff trong bootstrap, giữ nguyên lệnh cài.

## Sao lưu ngoại tuyến sau `17495e1` · #46

Đã sửa lỗi ZIP báo thành công dù không đọc được thư mục con. Khi lệnh báo lỗi quyền, kiểm tra quyền đọc và đi xuyên thư mục của UID sao lưu, sau đó chạy lại khi kho đã dừng. Với ZIP cũ, đối chiếu danh sách tệp với nguồn trước khi dùng để phục hồi. SHA-256 chỉ xác nhận nội dung đã đóng gói.

## Đọc trước khi tiếp tục

- **Chỉ một nhánh cho công việc của Codex**. Chủ dự án chọn giữ `feat/38-codex-account-workspace` cùng [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42). Bản sao `token` trùng hoàn toàn tại `31ef263` đã được bỏ theo yêu cầu. Không tạo lại. Mọi ghi chú, prompt và commit mới đều nằm cùng mã nguồn.
- **Mốc mã `e11db86`** xử lý hủy khi container đang khởi động và giữ nguyên thư mục được launcher khác khóa lúc phục hồi. Kết quả từ 14–15/12/2026 gồm 186 bài Python đạt khi bật cả hai chế độ Docker, 42 bài Node, Ruff, Vite và wheel. Khi không cấu hình Docker, 183 bài Python đạt và 3 bài được bỏ qua. Xem [báo cáo](WEB_TEST_REPORT.md).
- Đã đối chiếu lại [15 issue](TEAM_ISSUES.md), PR #40 và #42. [CI của `31ef263`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49325249697) đạt trên Ubuntu và Windows. Kiểm tra tab Checks của PR #42 để biết kết quả ở SHA mới nhất.
- Tại `f3347bb`, [CI Ubuntu và Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49323276214) đã đạt. Mốc `d7fe88f` bổ sung kiểm tra mất broker có container thật và tùy chọn trình duyệt. Đã qua các hành trình chính trên Chromium 156, Firefox 153, WebKit 26.5. `a71821b` cập nhật tài liệu API, sơ đồ kiến trúc và địa chỉ kho trong wheel.
- Bước đầu tiên của phiên sau là kiểm tra lại SHA mới nhất, CI, review và issue mới. Nếu không phát sinh lỗi, ưu tiên diễn tập trên máy thử có cgroup v2 thực sự áp hạn mức, hai UID dịch vụ, TLS và SMTP được xác nhận. Kiểm tra thiết bị thật và chính sách lưu giữ dữ liệu trước khi mở dịch vụ. Tiếp tục dùng dữ liệu tổng hợp khi chưa có đích được ủy quyền.
- Không tự gộp PR, đóng issue hay đổi phân công. Không có dữ liệu người dùng thật trong bộ thử. Thao tác phát hành công khai vẫn cần máy đích và quyền triển khai.

## Mốc tiếp nối từ `cbe0ed0` · PR #42

- Đã rà đủ 15 issue mở, gồm phần của các thành viên khác. Mã #3, #24–#30, #38, #39, #41, #43–#45 đã có trên nhánh. Đầu đợt kiểm tra lại đạt 158 bài Python với Docker và broker thật, 42 bài Node và build Vite. Xem [bảng đối chiếu](TEAM_ISSUES.md).
- **#43 và #46** đã có chế độ web `--production`, hai probe, broker kiểm tra image, từ chối tác vụ mới khi mất dịch vụ và giữ hàng chờ. Xem [mẫu triển khai](PRODUCTION.md), kiểm thử `tests/test_production.py` và `tests/browser/account_lifecycle.py --production`. Web cài từ wheel cơ sở không có thư viện engine, không thấy CLI hay socket Docker. Đã kiểm tra Nginx, SMTP STARTTLS cục bộ, đóng tài khoản và huấn luyện Iris bằng Docker.
- **Giới hạn máy thử** Docker dùng cgroup v2 với driver `none`. Trong container đo được 4 CPU, 16 GiB RAM và PID `max`. Cờ `--require-limits` đã chặn broker trên máy này. Chỉ dùng chế độ thử trên dữ liệu giả. Chưa khởi chạy systemd trên máy chủ, chưa có tên miền hoặc hộp thư thật được xác nhận.
- **Mốc `93d8adb`** đạt 176 bài Python khi bật hai cách dùng Docker. [CI Ubuntu và Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49321644224) đã đạt. `8170c46` thêm `neurostudio-maintenance` cho bản sao ngoại tuyến. Lệnh dùng chung khóa với launcher, kiểm tra SQLite và từng tệp, không ghi đè, vô hiệu hóa phiên và liên kết email cũ sau khôi phục.
- **Mốc `95666cb`** thêm cảnh báo mất kết nối CPU Việt/Anh, khóa các nút chạy khi dịch vụ dừng và tự mở lại. Kiểm tra trên trình duyệt với SMTP TLS trực tiếp và hai chiều rộng 320, 390 px.
- **Diễn tập #46** đạt trên bản cài từ wheel. Dùng main `a4f4b05` tạo dữ liệu cũ, thử quay lại trước nâng cấp, sau đó lên bản mới, bốn phiên HTTPS, 256 yêu cầu, mất broker, vượt hạn mức, train, tải và khôi phục ZIP sang thư mục mới. Đã mở lại lịch sử, bài học, chạy lại CSV và kiểm tra dữ liệu NULL qua `--local`. Xem [báo cáo và lệnh](WEB_TEST_REPORT.md) cùng [điều kiện máy đích](PRODUCTION.md#trước-khi-mở-dịch-vụ).

<details>
<summary>Ghi chú bàn giao trước đây · chỉ để tra cứu</summary>

## Đợt sau mốc `7731c5c` (lịch sử)

Tiếp tục trên cùng nhánh tích hợp của PR #42, không gộp main. Đã xác nhận 11 issue trước đó trên GitHub, chạy lại 34 bài tập trung và 38 bài Node. Đợt mở rộng có bốn issue #43–#46. Đọc trạng thái mới nhất tại đây trước các ghi chú cũ.

- **#43** Đã thêm dịch vụ `neurostudio-broker`, giao thức truyền tệp có giới hạn, image CPU dùng tmpfs và `--worker-socket` cho tiến trình web. Chạy lại từ [hướng dẫn Docker](DOCKER_CPU.md). Đã chạy thật bảy tác vụ từ nhập CSV đến kiểm tra chéo và xuất ZIP trên Docker Linux VFS. Chế độ `--worker-image` cũ chỉ dùng nội bộ.
- **#44** Sau `2a2e0fe`, hạn mức mặc định 5 GiB và 20.000 tệp mỗi tài khoản. Bảng Dung lượng trên trang Tài khoản hiển thị mức dùng và dọn theo nhóm. Xem [cấu hình và phạm vi](WEB_ACCOUNTS.md#dung-lượng-tài-khoản). Đạt 150 bài Python với Docker và broker, 38 bài Node, build Vite.
- **#45** API xác minh, đặt lại mật khẩu, đổi email, kết thúc mọi phiên và đóng tài khoản đã có sau `476d65b`. Xem [vận hành email](WEB_ACCOUNTS.md#email-và-khôi-phục). Kiểm tra `tests/test_account_lifecycle.py`. API ở `600b1cd`. Đã nối giao diện Việt/Anh, dùng lại ảnh Iris của phiên trước và kiểm tra trình duyệt với Nginx, SMTP TLS nội bộ, Docker thật. Lệnh tại [báo cáo](WEB_TEST_REPORT.md).
- **#46** Tại `7715948`, Chromium đã chạy hết vòng đời tài khoản qua HTTPS với SMTP nội bộ, train thật và dọn dữ liệu. Tiếp theo kiểm tra chế độ production, web không có kết nối Docker, tải, sao lưu và phục hồi. Không tự mở Internet hoặc gửi thư thật khi chưa có cấu hình vận hành.

## Ghi chú bàn giao trước đây

Lần này bắt đầu từ `9bb16f2`. Đã kiểm tra `origin/main` ở `a4f4b05` và PR #40 ở `d3691a6`. Cả hai đã có trong lịch sử nhánh. Không merge vào main, không phát hành lên Internet. Bản thử nghiệm dành cho nhóm tin cậy. Không có dữ liệu tài khoản thật trong repo.

| Commit | Thay đổi | Vị trí kiểm tra |
|---|---|---|
| `fe26093` | Tối đa 3 tác vụ chưa kết thúc cho mỗi tài khoản. SQLite kiểm tra khi ghi và giữ yêu cầu gửi lại cùng khóa. Worker luân phiên tài khoản. Quản lý tác vụ hiện số chỗ. | `storage.py`, `supervisor.py`, `ProductPages.tsx`, `tests/test_account_workspace.py` |
| `6232e80` | Giới hạn đăng ký, đăng nhập và đổi mật khẩu. HTTP 429 có Retry-After và thông báo VI/EN. | `auth/throttle.py`, `tests/test_auth_throttle.py` |
| `252d503` | Tùy chọn Docker CPU trên Linux, một container mỗi tác vụ dữ liệu bảng. Giới hạn tài nguyên, tắt mạng ngoài, dọn tác vụ bị ngắt. | [Hướng dẫn Docker CPU](DOCKER_CPU.md), `docker_worker.py`, `packaging/worker/`, `tests/test_docker_worker.py` |
| `610b1ff` | Xác thực trước khi đọc multipart, giới hạn kích thước cả khi truyền theo từng phần. | `body_limit.py`, `tests/test_body_limit.py`, [API](API.md) |
| `016ae97` | Ước tính đĩa khi gửi và chạy lượt xuất ZIP, dọn bản sao tạm sau khi xuất Docker. Thêm cấu hình Nginx riêng. | `supervisor.py`, [Nginx](nginx-private.conf), [vận hành](WEB_ACCOUNTS.md) |
| `cae24f7` | Kiểm tra gửi đồng thời từ bốn tài khoản và thứ tự lấy lượt. | `tests/test_account_workspace.py` |
| `fed75cf` | Tách Quản lý tác vụ thành thành phần riêng, đổi bố cục điện thoại và bổ sung trạng thái trống theo bộ lọc. | `apps/web/src/TaskManager.tsx`, `tests/browser/queue_journey.py` |

Mốc trước đợt issue nhóm có 128 bài Python. Đợt #3 và #24–#30 đạt 135 bài Python khi bật Docker, 38 bài Node và kiểm tra Chromium trên wheel. Không có lỗi trong các lượt kiểm tra lại. Xem [báo cáo và lệnh tái hiện](WEB_TEST_REPORT.md) trước khi sửa. Kiểm tra riêng Quản lý tác vụ bằng `tests/browser/queue_journey.py`. Nếu thay đổi giao diện, chờ hoàn tất kịch bản đang chạy trước khi build lại vì mỗi lần khởi động đều đối chiếu index và tệp JS/CSS.

Kiểm tra lại cả đĩa chứa dữ liệu và Docker trước khi chạy. Trong môi trường thử 7,9 GB với Docker VFS, nhiều bản dựng tạm kết hợp với các container chạy đồng thời từng làm đầy đĩa. Đã dọn cache build và image thử cũ, sau đó chạy tuần tự. Không dọn image của người khác. Nếu mật độ dữ liệu cao, đặt thư mục Docker và dữ liệu trên các phân vùng có dung lượng phù hợp.

## Cách chạy ở phiên trước

Với thư mục mới, chạy các lệnh sau.

```bash
git clone --branch feat/38-codex-account-workspace https://github.com/maithedung79/NeuroStudio-LAILA.git
cd NeuroStudio-LAILA
git log -5 --oneline
uv sync --locked --extra engine --extra dev
npm ci --prefix apps/web --no-audit --no-fund
uv run --no-sync neurostudio --data-dir ./.tmp-workspace
```

Nếu đã có repository, kiểm tra `git status` trước, chạy `git fetch origin`, chuyển sang nhánh tích hợp và dùng `git pull --ff-only` khi cây làm việc sạch. Không ghi đè thay đổi của phiên trước. Khi máy chủ chạy, mở URL launcher in ra, đăng ký tài khoản thử nghiệm và chọn mẫu Iris. Dừng launcher bằng Ctrl+C.

## Đã hoàn thành trên nhánh

| Mốc có thể kiểm tra | Nội dung | Điểm vào mã nguồn |
|---|---|---|
| `25ef50b` · [#38](https://github.com/maithedung79/NeuroStudio-LAILA/issues/38) | SQLite, phân quyền theo chủ sở hữu, khởi động tài khoản, tương thích dữ liệu cũ, hàng đợi và tệp kết quả | `src/neurostudio/launcher.py`, `api.py`, `storage.py`, `supervisor.py`, `auth/`, `project_routes.py`, `account_data.py` |
| `a06470e` · [#39](https://github.com/maithedung79/NeuroStudio-LAILA/issues/39) và [#41](https://github.com/maithedung79/NeuroStudio-LAILA/issues/41) | Đăng nhập, hồ sơ, đổi mật khẩu, đồng bộ tab, VI/EN, giao diện di động, tìm kiếm, bản sao, lịch sử, khôi phục, ZIP | `apps/web/src/main.tsx` → `auth/bootstrap/SessionGate.tsx` → `Workspace.tsx`. Xem thêm `WorkspaceNav.tsx`, `auth/AccountSettings.tsx` và `projects/ProjectLibrary.tsx` |
| `61cbd9d` | Bản web đóng gói và quy trình Chromium từ đăng ký tới huấn luyện, tải tệp và khởi động lại | `src/neurostudio/static/`, `tests/browser/web_journey.py` |

Các mốc trên là commit đầu tiên cho từng phần. Luôn lấy HEAD của nhánh để nhận các cập nhật mới nhất. Chi tiết có trong [hướng dẫn sử dụng và nâng cấp](WEB_ACCOUNTS.md), [API](API.md) và [báo cáo kiểm thử](WEB_TEST_REPORT.md).

</details>

[Prompt hiện hành](NEXT_AGENT_PROMPT.md) · [Hướng dẫn lưu mốc tiếp theo](HUONG_DAN_TIEP_QUAN.md) · [Lịch sử bàn giao cũ](https://github.com/maithedung79/NeuroStudio-LAILA/blob/cbe0ed0/docs/HANDOFF.md)
