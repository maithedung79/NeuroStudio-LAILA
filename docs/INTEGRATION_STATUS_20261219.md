# Bản tích hợp sửa lỗi · 19/12/2026

> Sau báo cáo này, #198 đã merge tại `5dc1c58be5e3642c85637a3728fc42b0e108691b`; CI PR `50497242661` và CI main `50499790271` đều đạt 8/8. 18 issue lỗi đã đóng, 16 issue nghiệm thu/kế hoạch còn mở trước đợt [PR #201](ACCEPTANCE_133_144_20261219.md). Phần còn lại giữ nguyên như biên bản trước merge.

PR [#198](https://github.com/maithedung79/NeuroStudio-LAILA/pull/198) ghép toàn bộ các bản sửa đang mở trên main `3d8d591`. Mã sản phẩm tại `a3911c5823837c3be72f29437daaeb324b613eac` chứa #157 `f97e218`, #158 `edce186`, #197 `8017d04` và #200 `ac0eacc`, cùng mọi bản sửa đã có trên main. Các SHA đầu vào được giữ trong [manifest](FULL_PR_INPUT_HEADS.json). Không viết lại hoặc bỏ lịch sử nguồn.

Build ID nguồn, wheel và ZIP Linux đều là **`0.0.1b1+7a836e291ceb`**. Các commit sau `a3911c5` chỉ bổ sung kiểm thử/tài liệu, không thay mã sản phẩm hoặc static. Main và các nhánh PR nguồn chưa được thay đổi.

## Thay đổi tích hợp

- Giữ cả `upgradeReceipt.test.ts` và `restoreArgument.test.ts` trong bước biên dịch lẫn chạy test Node. Dựng lại static từ mã nguồn đã ghép, không chọn asset của một phía khi merge.
- Khôi phục hiển thị đường dẫn nguyên văn và tham số literal riêng cho Bash/PowerShell. Giữ nguyên `$$`, `$&`, Unicode, khoảng trắng và dấu nháy trong kho mới lẫn kho cũ, kể cả sau mất phản hồi/reload.
- Sửa fixture hàng đợi `web2_compute_ui.py` và `queue_journey.py`: gửi tác vụ qua fetch thô đã bỏ qua sự kiện của StudioApi; timeout 10 giây trùng với nhịp poll rảnh 10 giây. Dùng `reconcile_jobs` để chờ cả `/runs` và `/system/status`, xác nhận đúng một/ba job QUEUED rồi giữ nguyên kiểm tra vị trí #1, hạn mức, mã 429, hủy, nhả chỗ, VI/EN và 320 px. Không tăng timeout hoặc giảm assertion.
- Driver nâng cấp nhận `--previous-bundle`, kiểm tra platform/architecture/profile và hai Build ID khác nhau. Đối chiếu Build ID bản cũ sau rollback; báo rõ `distinct_builds` để không coi việc cài lại cùng ZIP là nâng cấp hai phiên bản.

## Kiểm chứng trên máy Cloud Linux

Python 3.12.14, Node 24.22.3, Chromium 156.0.8078.79, PyTorch 2.8.0+cpu, torchvision 0.23.0+cpu, UMAP 0.5.7. Kho tạm và dữ liệu giả; không dùng dữ liệu người dùng hoặc khóa phát hành thật.

| Nhóm | Kết quả |
|---|---|
| Backend đầy đủ với Torch CPU/UMAP | 556 đạt, 5 skip hạ tầng, 12 cảnh báo, 565,99 giây; không lỗi. Bốn ca skip được chạy riêng trong nhóm Docker 29 ca bên dưới; ca container Torch còn lại theo CI. |
| Frontend | 100 đạt, không skip; có cả Bash và PowerShell 7.5.4 thật. |
| TypeScript/Vite, hướng dẫn offline, Ruff, uv lock, diff check | Đạt. |
| Wheel cài riêng | Dependency check đạt; 11 tệp static khớp từng byte với nguồn. |
| Chromium: reports/restore, restore recovery, upgrade guide, AutoML, CSV preflight, startup, Task Studio | 7/7 script đạt; không skip. Bốn tên kho đặc biệt đều nhận đúng đối số qua hai shell thật. |
| Chromium local journey | Đạt: nháp, CSV, so sánh, export Python, backup/restore và train lại. |
| Chromium account journey | CI trên `0070b51` đạt cả 6 script. Lượt local đầy đủ phát hiện cùng race ở fixture queue đầy; hai script queue/compute sau sửa chạy riêng đạt 2/2 trên `2fd02c4`. Báo cáo local toàn bộ ghi riêng kết quả trước sửa. |
| Docker CPU chức năng + hủy tác vụ | 29 đạt, không skip. Broker của lượt này không bật `--require-limits`; không dùng làm bằng chứng cưỡng chế cgroup. |
| ZIP Linux tabular trong namespace chỉ có loopback | Đạt: cài sạch, Iris + CSV, khởi động lại ngoại tuyến và giữ lịch sử. Python đi kèm 3.12.16; ZIP 181929530 byte, SHA-256 `cca690be25d662428d268ba38f97dbda9173c4dda8801647580ddcbf2172b2af`. |
| Nâng cấp/quay lui hai ZIP khác Build ID, ngắt mạng bằng namespace | Đạt: `24ced4a9715d` → `7a836e291ceb`, plan hai lần không thay kho/bản cài, Bash CLI ngoài checkout, hai revision/hai lượt CSV, hash, evaluation, inference, train mới, bài học và mở lại cả hai cặp ứng dụng–kho. Digest kho nguồn giữ nguyên trước khi mở lại bản cũ. Khóa ký thử chỉ trong RAM. |

Lượt ZIP trên filesystem Cloud ban đầu dừng đúng với `UPGRADE_DISK_SPACE` do thiếu dung lượng. Không thay ngưỡng trong sản phẩm. Lượt hai bản dùng filesystem tmpfs 6 GiB riêng dưới `/workspace/scratch/upgrade-memory`, mạng bị tách, root chỉ đọc và cache mới. Đây là diễn tập Linux trong namespace, không thay thế máy sạch vật lý. Gói trước lấy từ #158 `edce186`, Build ID `0.0.1b1+24ced4a9715d`; gói đích có Build ID ở đầu báo cáo.

CI `50495919535` trên `a3911c5` bắt được fixture compute nêu trên. Bản sửa `0070b51` được kiểm tra lại ở [run 50496500157](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50496500157), với hai nhãn `ci:torch-cpu` và `ci:cross-browser`; job account đã đạt cả 6 script. Bản sửa queue đầy được thêm sau lượt này, không thay sản phẩm. Không coi run lỗi, bị hủy hoặc job skip là pass. Đối chiếu CI của SHA head hiện tại trước khi quyết định gộp.

Báo cáo máy đọc: [7 script local](reports/integration-local-20261219.json), [2 script queue/compute sau sửa](reports/integration-queue-20261219.json). Các con số từ nhiều lượt kiểm tra không được cộng thành số test độc lập.

## Đối chiếu toàn bộ 34 issue đang mở

Đã đọc mô tả và comment hiện tại của cả 34 issue qua GitHub. “Có mã sửa” không đồng nghĩa đã có trên main hoặc đã đủ nghiệm thu môi trường thật.

| Issue | Mã sửa/bằng chứng trong bản tích hợp |
|---|---|
| #173, #194 | Định danh CSV có kiểu, giữ mã phân loại và chuẩn hóa signed zero; test import, vector mô hình, CV/AutoML trong `test_issue_regressions_dec18.py`. |
| #174, #190 | Kiểm tra inventory ảnh trước chuyển đổi và trong gói Python sau di chuyển dữ liệu; test thêm/sửa/xóa ảnh và split thủ công. |
| #175 | Prompt causal không lấy đáp án; giữ nguồn đầu vào seq2seq. |
| #181 | AG News dùng cùng text identity với loader; hồi quy nguồn benchmark và bản sửa từ #197. Lượt này không tải lại toàn bộ AG News. |
| #182 | Feature maps công khai đầu vào tổng hợp; không nhận nhầm là mẫu validation, không xuất ảnh riêng. |
| #183 | Giữ kết quả cụm hiếm khi tính silhouette; test ba phương pháp và bốn seed. |
| #184 | Kiểm tra circular padding 1D/2D/3D và hai phía của same padding, đối chiếu forward Torch. |
| #185 | Profile, clean và exploration đều kiểm lại nguồn; sáu ca API/worker từ chối CSV 30 → 61 dòng, không công bố kết quả. |
| #186, #189 | Task train/study/adapt kiểm đúng manifest; nguồn đổi giữa các trial phải dừng. |
| #187 | Horizon nguyên dương, source_end chính xác trước khi so ranh giới; 27 ca trong `test_series_horizon_chronology.py`, gồm API/worker và legacy. |
| #188 | CSV văn bản giữ riêng nhãn `01` và `1`. |
| #191 | Resume khôi phục đúng best checkpoint sau gián đoạn công bố, đối chiếu tensor và giữ nguyên checkpoint cha. |
| #193 | Một mẫu RMSE ghi JSON hữu hạn; yêu cầu R² không xác định có lỗi rõ ràng. |
| #195 | Định danh PNG/WAV dựa trên nội dung giải mã, tách checksum tệp; 12 ca cho ba cặp split. |
| #199 | Đã nhận #200; Node và bốn hành trình restore kiểm đối số thật qua Bash/PowerShell. |
| #133 | Đã có trên main; Chromium startup mở dự án khi curriculum bị giữ, lỗi learning có retry riêng. |
| #134 | Đã có trên main và #180; Chromium CSV preflight, backend hồi quy kiểm nhãn/đặc trưng/split và mẫu R². |
| #142, #143, #144 | AutoML đã có trên main; test plan/execution/copy, CV độc lập và UI Iris/Diabetes/CSV, không tự train bản sao. |
| #140, #141 | #157/#158 đã tích hợp, có hồi quy inventory/lệnh ZIP/profile/job count, hướng dẫn VI/EN và driver hai bản. Còn ma trận Windows/Linux ba profile và gián đoạn thực tế. |
| #56 | Có bằng chứng ZIP tabular Linux ngắt mạng bằng namespace. Còn máy sạch Windows/Ubuntu vật lý, analysis/cpu riêng. |
| #66 | Có kiểm tra tự động VI/EN, theme, 320 px và CI đa trình duyệt. Còn nghiệm thu ma trận màn hình/trạng thái/bàn phím và thiết bị thật. |
| #67 | Có kịch bản; chưa có người mới thật và số liệu thử lại. |
| #68 | Giữ mốc nghiệm thu tổng hợp mở theo #56/#66/#67 và CI ứng viên. |
| #110 | Unit/timer, backup retention và test có trong mã. Cloud từ chối khởi động broker strict vì không xác minh được CPU/RAM/swap/PID. Còn staging hai UID, cgroup cưỡng chế, HTTPS/SMTP thật, sự cố/ENOSPC. |
| #49, #108, #126, #129 | Kế hoạch tổng hợp; theo dõi bằng nghiệm thu issue con, không tự đóng theo số test đạt. |

Không đánh dấu các giới hạn môi trường/người dùng ở bảng trên là lỗi đã sửa. Không tự merge main, tự Approve, đóng các mốc nghiệm thu hoặc resolve thread #157/#158 thay reviewer.

## Chạy lại phần mới

```bash
npm test --prefix apps/web
npm run build --prefix apps/web
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run --no-sync pytest -q -ra
uv run --no-project --python 3.12 --with playwright==1.62.0 python \
  tests/browser/web2_compute_ui.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium
uv run --no-sync python tests/ops/side_by_side_upgrade.py \
  --previous-bundle /path/to/trusted-older.zip --bundle /path/to/candidate.zip
```

Driver tự tạo khóa ký thử trong RAM và dữ liệu giả. Kiểm tra checksum ZIP đầu vào từ nguồn tin cậy; không dùng ZIP fixture này làm bản phát hành được ký chính thức.
