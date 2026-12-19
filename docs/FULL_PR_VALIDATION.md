# Kiểm tra bản tích hợp các PR đang mở

> Cập nhật 19/12/2026: bản tích hợp #198 đã nhận #200 và giữ các sửa engine/nâng cấp. Xem [trạng thái hiện tại và đối chiếu 34 issue](INTEGRATION_STATUS_20261219.md) trước các mốc lịch sử bên dưới.

Bản thử bắt đầu từ main `c24f814`, ghép các head của #157, #158, #170, #177, #178, #179, #180, #192, #196 và #197. #157 đã nằm trong lịch sử #158. Main và các nhánh gốc giữ nguyên; merge commit ghi nguồn của từng phần. Danh sách SHA nằm trong `FULL_PR_INPUT_HEADS.json`. Trong lúc kiểm tra, main đã tiến tới `db7456b` sau các merge #196/#170/#178/#179/#177. Đã nhận head mới #180 `f3feff3` và #192 `65e9028`, giữ nguyên commit sửa `0b5b585`. Tại commit đồng bộ `0bdb7c0`, sau khi build lại static, `src`, `apps` và `tests` không khác `6a218c5`. Bản sửa kiểm thử Task Studio được thêm sau mốc đó. Sau comment mới của #187, bản cuối nhận #197 `b2f40e2` (có main `3d8d591`) và sửa thêm kiểm tra horizon trong `engine/tasks.py`; không dùng kết quả source cũ để xác nhận thay đổi mới này.

## Comment và hồi quy

Điều kiện nghiệm thu #185 cần cả #179 (clean) và #197 (profile/exploration). Test mới `test_integrated_dataset_reads.py` chạy API và worker thật cho cả ba job, với CSV giữ nguyên hoặc đổi từ 30 thành 61 dòng. Sáu ca đều đạt: nguồn đổi phải FAILED/DATASET_CHANGED, không công bố kết quả hoặc dataset con; nguồn nguyên vẹn vẫn hoàn tất với 30 dòng. Không viết lại phần clean đã có ở #179.

#192 có hai lỗi kiểm thử đã tái hiện: luồng restore không reload giữ thêm đường dẫn preview nên có ba thẻ code; luồng exploration giữ phản hồi mạng rồi chờ làm mới danh sách tác vụ bị chập chờn. Bản sửa kiểm tra đủ đường dẫn và hai lệnh restore theo đúng trạng thái, giữ bộ chặn mạng hoạt động ổn định trong ca giữ phản hồi, chờ cả danh sách tác vụ và trạng thái hệ thống trước lần đối soát kế tiếp. Giữ nguyên kiểm tra kết quả cũ không ghi đè lựa chọn mới, không đọc lại cột trên mỗi lần poll, số job và dữ liệu sau restore.

Run CI `50429507547` phát hiện cùng kiểu chờ thụ động trong `local_task_runs.py:107`: backend Torch/UMAP 41/41 đạt, nhưng script Task Studio chờ `/runs` quá 30 giây. Đã chuyển `stable_interception` và `reconcile_jobs` sang helper dùng chung `local_api.py`, áp dụng cho cả Exploration và Task Studio. Vẫn kiểm đủ hai vòng đối soát, đúng ID/trạng thái FAILED, không hiển thị phản hồi hoặc lỗi của lượt cũ, đúng window/horizon và chỉ đánh giá test lượt được chọn. Script Task Studio đã chạy lại đạt trên wheel PyTorch CPU cài riêng. Không tăng timeout hoặc bỏ assertion.

Comment mới #187 (`7858831406`) tìm thấy ZIP horizon=3 khai báo thiếu một bước trong source_end nên giấu target train ở đầu validation. Đã tái hiện ca này trên source cũ, sửa horizon phải là số nguyên dương và end phải đúng start + window + horizon - 1. Nhận đủ 27 test mới từ #197: ba ca ZIP qua API/worker thật, không công bố dataset khi lỗi, không tạo model trước khi kiểm tra, và train/holdout horizon 1/3 với manifest có/không có chỉ số. 111 test mới + hồi quy engine đã đạt, file mới chạy lại riêng 27/27 đạt. CI Torch được bổ sung chính file này; helper Task/Exploration của #198 cũng được mang về #197 để CI tùy chọn chạy ổn định.

Xung đột merge gồm tài nguyên static sinh tự động và một dòng trạng thái tài liệu #185; đã dựng lại toàn bộ từ mã nguồn đã ghép bằng TypeScript/Vite và build hướng dẫn offline.

## Kết quả kiểm tra

Bộ mã sản phẩm tích hợp tại `df78660212325256f68e2010e69c901808ebc6d8` đã đạt:

| Nhóm | Kết quả |
|---|---|
| Backend đầy đủ, có PyTorch CPU và UMAP | 529 đạt, 5 skip phụ thuộc Docker/broker, 12 cảnh báo |
| Docker CPU và broker thật tại máy Cloud | 29 đạt, không skip; bao gồm bốn ca đã skip ở lượt backend |
| Node | 98/98 đạt |
| TypeScript, Vite, hướng dẫn offline, Ruff, uv lock | Đạt |
| Wheel cài riêng và kiểm tra dependency | Đạt |
| UI review imports, CSV validation, reports/restore, upgrade guide, AutoML, sync | 6/6 script đạt |
| UI bổ sung startup, CSV preflight, context help, restore recovery | 4/4 script đạt trên 6a218c5 |
| GitHub Actions run 50351829643 trên đúng SHA trên | 8/8 job đạt: Ubuntu, Windows, browser local, browser account, Docker CPU, Torch CPU/UMAP, Firefox, WebKit |

Job Docker của GitHub Actions đã bật nhãn `ci:torch-cpu`, build thêm image torch-cpu và chạy ca hợp đồng hai chủ sở hữu thực tế, không skip. Các nhóm Firefox/WebKit cũng được bật bằng nhãn `ci:cross-browser`. Không cộng các lượt kiểm tra chồng nhau thành số ca độc lập.

Sau mốc bảng trên, có sửa kiểm thử #192/Task Studio, kiểm tra horizon #187 và tài liệu. Bộ backend đầy đủ đang được chạy lại với cả PyTorch CPU/UMAP sau sửa horizon. Kết quả cuối được ghi trong mô tả PR. Local 4A đầy đủ đã chạy lại đạt trên Chromium 151 và Firefox 153. Sáu vòng lặp hai ca đồng bộ với tab nền đều đạt trên #192; ba vòng tương tự trên bản tích hợp 6a218c5 cũng đạt. CI được chạy lại trên head cuối của cả #192 và bản tích hợp; liên kết run và kết quả cuối được ghi trong phần mô tả PR để không tạo vòng lặp commit tài liệu rồi đổi head đã kiểm tra.

## Phạm vi còn mở

Docker tại máy Cloud dùng cgroup driver `none`; kết quả local chỉ xác nhận chức năng, không xác nhận cưỡng chế CPU/RAM. CI Docker dùng `--require-limits`. WebKit trên Linux không thay cho nghiệm thu Safari/macOS hay thiết bị di động. Chưa nghiệm thu CUDA, khóa phát hành chính thức, máy sạch ngắt mạng thật, người mới hoặc staging sản xuất.

Comment mới nhất của #196/#197 đã xác nhận chức năng trên các head riêng; #185 được kiểm tra thêm trên bản tích hợp. Sáu thread của #157/#158 đã có sửa và bằng chứng, vẫn giữ mở để reviewer xác nhận. Các issue kế hoạch và nghiệm thu máy/người thật không được coi là hoàn tất chỉ vì test tự động đạt.

## Kết quả mới sau sửa horizon

Trên source sản phẩm `5b628d8`, bộ backend đầy đủ có PyTorch CPU/UMAP đạt **556, 5 skip, 12 cảnh báo**, không lỗi, trong 417,58 giây. Các skip hạ tầng được tách kiểm tra: CI của #197 trên `b2f40e2` đạt 28 Docker CPU qua broker `--require-limits` và 7 ca container Torch; ca Docker cancellation chạy thêm local đạt. CI Torch đạt 68/68 backend (gồm toàn bộ 27 ca horizon) và 2/2 script Torch UI.

Run `50431687542` còn timeout WebKit ở `local_journey.py::edit_during_recovery` khi chờ PUT autosave. Fixture mới giữ interception xuyên suốt hành trình, đưa tab ra trước và kiểm tra visibility/tổng tỷ lệ 100% trước khi chờ. Giữ nguyên phản hồi 404/409, số bản sao, bản nháp 60/25 và dữ liệu đã gửi 65/20; thêm trạng thái input/visibility vào lỗi để lần thất bại sau có bằng chứng cụ thể. Chromium chạy trọn hành trình đã đạt; Firefox đã qua ca hồi phục. Kết quả WebKit và hai hệ điều hành trên head cuối được ghi tại mô tả PR. Sau mốc `5b628d8`, thay đổi này chỉ ở fixture trình duyệt/tài liệu, không đổi `src` hoặc `apps`.

## Bao phủ các regression cần Torch trong CI

Job backend cơ bản chủ ý không cài Torch/UMAP. Danh sách của job Torch nay gồm cả `test_issue_regressions_dec18.py` (84 ca) và `test_series_horizon_chronology.py` (27 ca), bên cạnh 41 ca tích hợp sẵn. Như vậy 152 ca được thực thi với bộ Torch CPU khóa phiên bản, không để các guard mới chỉ nằm trong lượt skip của job cơ bản. Hai bộ mới đã chạy đầy đủ trong lượt local 556 đạt ở trên; việc bổ sung danh sách CI không đổi mã sản phẩm. Kết quả CI head cuối tiếp tục ghi ở mô tả PR.
