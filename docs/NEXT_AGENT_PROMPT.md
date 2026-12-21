# Prompt tiếp tục GPU nhiều hãng

**Quyết định mới nhất:** [chủ dự án chấp nhận ngoại lệ ngày 21/12](OWNER_ACCEPTANCE_20261221.md).
PR #203 đã merge vào main tại `9fc43e6`; #49/#56/#66/#67/#68/#129/#140/#141
đã đóng với waiver thủ công/người mới/offline vật lý, không sửa raw report.
Chỉ #108/#110 và phần Web #126 còn hoãn. Bản CPU riêng trên Cloud đã chạy
train/dự đoán Iris. Các câu giữ draft/chờ duyệt Local bên dưới là lịch sử,
không thực hiện lại hoặc tự mở lại issue. Giới hạn GPU chưa nghiệm thu vẫn áp dụng.

**Báo cáo người dùng mới nhất:** đọc [Ubuntu 22.04.5 thử lại ngày 21/12](LOCAL_UBUNTU_RETEST_20261221.md).
Đúng `fd5d3b7`, năm payload khớp CI: **11/11 nhóm, 14/14 UI, CPU 27/27 và
faults 92/92 đạt**, CLI thật đạt. Lỗi `libatk-1.0.so.0` của lượt trước đã hết.
Receipt runner dọn 5.783 tệp không lỗi; JSON bổ sung khai báo gỡ deps/cache sau
thử, giữ riêng với hành vi runner. ZIP gốc đã đối chiếu SHA khi tách phần thêm.
Không có manual/offline, giữ NEEDS_MANUAL_REVIEW; không chạy lại hay rebuild app
chỉ vì thiếu quan sát người mới. VPS triển khai/tên miền/SMTP vẫn để sau.

Copy khối đầu tiên dưới đây sang agent mới. Bàn giao chính: [GPU_MULTI_VENDOR_HANDOFF.md](GPU_MULTI_VENDOR_HANDOFF.md). Các mốc #201 ở cuối file là lịch sử, không phải nhiệm vụ hiện tại.

**Phạm vi mới theo người dùng:** tạm bỏ VPS, tên miền và SMTP. [Bộ Local đầy đủ](LOCAL_FINAL_ACCEPTANCE_20261220.md)
đã đạt **21/21 job** đúng mã `fd5d3b7`; Windows/Ubuntu 22.04/24.04 đều 11/11
nhóm (source/wheel, 3 ZIP, CPU nâng cao, CLI thật/faults, 14 suite Chromium),
đã kiểm dọn sạch và giữ nguyên báo cáo cũ. Có phiếu tự giải nén/cài lạnh/T1–T7/
clean retest, nhưng CI vẫn manual=null, mạng vật lý chưa quan sát. Chờ báo cáo
người thật đúng gói; không rebuild vì NEEDS_MANUAL_REVIEW. Giữ staging #110/#108
và phần server #126 mở, không yêu cầu DNS/SMTP/VPS.

Lượt mới sửa verifier để nhận đúng ba tên launcher Client, có generic ZIP thật
làm cầu nối CLI legacy rồi nâng cấp bằng Client; không vá/relabel bản cũ.
App Build ID mới Windows `0.0.1b1+ed540f2d392d`, Linux `0.0.1b1+7328f903e6b1`.
Adapter GPU/UI không đổi, nhưng báo cáo GPU vật lý `4ceb0d5` vẫn thuộc đúng mã
cũ; không gọi toàn bộ ứng viên mới đã nghiệm thu GPU. Các mốc cc6c221 bên dưới
là bản bốn nhóm lịch sử, không thay bằng chứng mới hoặc bằng chứng người mới.

Cập nhật Local sau đợt GPU: [bộ nghiệm thu Windows/Ubuntu đã kiểm tra](LOCAL_ACCEPTANCE_VALIDATION_20261220.md), mã `cc6c221`, CI 5/5 job đạt; tự dọn dữ liệu và kèm phiếu T1–T7. Chưa nhận report người mới/offline vật lý. Không dựng lại hoặc coi các issue đã đóng chỉ vì có bộ chạy; đọc giới hạn và chờ báo cáo đúng SHA/Build ID. Không đổi source ứng dụng so với `4ceb0d5`.

Đã nhận [report Windows 11](LOCAL_WINDOWS_ACCEPTANCE_20261220.md) và [Ubuntu 22.04/VPS](LOCAL_UBUNTU_ACCEPTANCE_20261220.md), cả hai đạt 4/4 nhóm và cleanup, hash/payload trùng artifact `cc6c221`. Ubuntu do người dùng xác nhận; report chỉ thu kernel/glibc. Chưa có T1–T7/UI/ngắt mạng được ghi nhận. VPS chạy Local không phải staging #110 hoặc GPU Linux/container. Không chạy lại hay sửa code chỉ vì trạng thái tổng `NEEDS_MANUAL_REVIEW`: đó là giới hạn bằng chứng, không phải lỗi bốn case tự động.

```text
Tiếp tục Neuro Studio, repo maithedung79/NeuroStudio-LAILA, trả lời bằng tiếng Việt.

Đọc cập nhật docs/GPU_NATIVE_ACCEPTANCE_20261220.md trước các snapshot cũ: native NVIDIA/Windows đã đạt 8/8 trên RTX 3050 Laptop 4 GiB, driver 552.27, Torch 2.7.1+cu118, tại mã 4ceb0d5. Build targets theo vendor/readiness nền và gói portable Windows/Linux đã có. Các dòng "chưa có" tương ứng phía dưới thuộc snapshot đầu; không viết lại phần đã làm. Linux/container/nhiều account, CUDA 12.8 và ROCm/XPU/MPS vẫn chưa có hardware acceptance. Không reset về commit kiểm thử vì nhánh còn có các commit cập nhật tài liệu sau đó.

Người dùng muốn bổ sung GPU cho web, tự nhận/chọn GPU tương thích và hỗ trợ các họ phổ biến: NVIDIA/CUDA, AMD/ROCm, Intel/XPU, Apple Silicon/MPS. Agent trước được yêu cầu dừng viết code và bàn giao vì gần hết context. Hãy tiếp tục bản WIP hiện có, không viết lại từ main.

Đầu tiên đọc docs/GPU_MULTI_VENDOR_HANDOFF.md và bản cập nhật docs/GPU_STABILIZATION.md. Kiểm tra git status -sb, log, worktree và branch. Workspace /workspace/NeuroStudio-LAILA; nhánh feat/web-cuda-worker, base main 1dbe7ee3aa5ba786742f1d018d3e3bd4e9efcf0b (#201 đã merge). Giữ mọi sửa WIP/untracked; không reset/clean/checkout đè. Nếu sang workspace khác, fetch nhánh WIP này và kiểm tra commit mới nhất trước khi sửa.

GPU PRODUCTION CHƯA HOÀN TẤT. Đã có adapter native CUDA/ROCm/XPU/MPS, broker CDI torch-gpu/auto, quota/resource ledger, capability API, UI, locks, build targets/auto theo vendor và readiness nền. Native Windows/CUDA legacy đã có phần cứng 8/8 ở báo cáo mới; Linux/container/nhiều account và các vendor khác vẫn chưa có hardware acceptance. Không dùng CI #201 hoặc test CPU để mở rộng kết luận ngoài phạm vi đã chạy.

Ưu tiên: rà trạng thái hiện tại trong PR #203 và GPU_ACCEPTANCE.md trước khi chọn việc tiếp. Không viết lại builder/readiness/bộ portable đã có; các TODO của snapshot dưới đây cần đối chiếu với code hiện tại. Phần nghiệm thu còn lại cần GPU Linux/container thật cho broker, nhiều account, quota/recovery/orphan và các vendor khác. Khi có sửa code, chạy checks phù hợp; chỉ dựng lại static nếu có sửa frontend. Giữ rõ mã/OS/driver/profile được kiểm thử.

Giữ default tabular/CPU hoạt động. HTTP client không được chỉ định CDI selector, host path hay Docker args. Operator cấu hình thiết bị. Job đã được nhận là GPU không được âm thầm chạy CPU; native auto hoặc broker auto lúc startup được fallback và phải báo rõ. Giữ non-root, network none, read-only/cap-drop, cgroup CPU/RAM/PID/no-swap; không cấp privileged/wildcard device để chữa quyền. Không host ML fallback khi broker mất.

Không gọi allocator fraction/watchdog là hard VRAM partition. XPU Torch 2.8 không có fraction setter, watchdog có thể overshoot; hard boundary cần MIG/partition được xác minh. Apple MPS phải native macOS, không giả qua Linux Docker. Không hứa mọi model/driver/toán tử tương thích. GPU thuộc worker, không thuộc máy mở browser.

Broker hiện chỉ hỗ trợ ModelGraph bảng/chuỗi 1D; production Task Studio ảnh/audio/NLP ngoài wire allowlist. Native Task Studio đã dùng adapter chung nhưng chưa nghiệm thu backend thật. Không quảng cáo đã xong phần đó. Nếu mở rộng modality, cần thiết kế/test artifact transport tương ứng.

Môi trường: .venv Torch 2.8.0+cpu/torchvision CPU/UMAP/dev/PyYAML 6.0.3; chưa có GPU được kiểm thử. .venv-wheel và Docker images vẫn bản trước GPU. Đừng uv sync tùy tiện vì gỡ Torch/UMAP cài thêm; dùng uv run --no-sync. Đĩa còn khoảng 2 GiB; đừng cài GPU wheels vào venv CPU để giả lập hardware.

Snapshot test: 34 Python adapter/engine/Torch đạt trước sửa cuối; 104 Node đạt trước UI cuối; Vite trung gian đạt nhưng static hiện chưa khớp source cuối. Broker/quota từng có 39 pass, 1 fail vì assert cũ coi torch-gpu là unknown; assert đã đổi torch-unknown, CHƯA chạy lại. Chưa full-suite/final-head CI/GPU image test. Cập nhật bằng chứng trung thực; không đổi fixture mô phỏng thành tuyên bố GPU thật.

Người dùng muốn hành động, không hỏi lại tên card để thiết kế auto. Tiếp tục độc lập với dữ liệu giả/kho tạm, commit/push từng phần, mở PR sau khi kiểm tra phần đã làm và attach PR vào chat. Không tự Approve, fake GPU test hoặc đóng mốc nghiệm thu từ unit CPU. Phân biệt code hoàn tất với hardware acceptance chưa chạy.

Lịch sử: #198/#201 đã merge; #133/#134/#142/#143/#144 đã đóng; không tích hợp lại. 11 issue còn mở về kế hoạch/máy thật/người mới/staging chưa đủ bằng chứng, không tự đánh dấu đạt trong đợt GPU.
```

---

## Prompt lịch sử sau PR #201

Đọc [nghiệm thu mới nhất](ACCEPTANCE_133_144_20261219.md) trước khi dùng các mốc lịch sử.

```text
Tiếp tục Neuro Studio tại maithedung79/NeuroStudio-LAILA. Trả lời bằng tiếng Việt.
Kiểm tra git status -sb, worktree, origin/main và head/trạng thái PR #201 trước khi sửa; giữ mọi thay đổi dở dang.
Đọc docs/ACCEPTANCE_133_144_20261219.md, INTEGRATION_STATUS_20261219.md, HANDOFF.md và FULL_PR_INPUT_HEADS.json.
#198 đã merge tại 5dc1c58, chứa #157, #158, #197 và #200; không tích hợp lại hoặc chọn asset từ nhánh riêng. CI main 50499790271 đạt.
Mã sản phẩm mới 523a2e7 có Build ID 0.0.1b1+e00a0b7d5a77. PR #201 sửa khóa CSV preflight, chốt báo cáo AutoML sau thu hồi worker và xử lý báo cáo sai schema. Các commit tiếp theo chỉ thêm kiểm thử/tài liệu.
Đối chiếu CI trên đúng SHA head: giữ nhãn ci:torch-cpu và ci:cross-browser, đọc log nếu có lỗi; không dùng run cũ bị hủy/job skip làm bằng chứng pass.
Đã chạy 583 backend đạt/5 skip hạ tầng, 102 Node với hai shell. Đọc báo cáo mới cho ma trận CSV/AutoML, startup hai đợt, hồi quy trình duyệt và CI đúng head. Kết quả ZIP hai bản ở báo cáo tích hợp trước chỉ thuộc Build ID cũ.
Đọc lại mô tả/comment của các issue còn mở nếu có cập nhật mới. Rà soát 34 issue hiện tại đã được ánh xạ trong báo cáo; không viết lại các bản sửa có sẵn.
Giữ #56/#66/#67/#68/#110 và #140/#141 theo bằng chứng nghiệm thu; không giả lập người mới, máy vật lý, CUDA hoặc staging sản xuất. Cloud hiện không xác minh được cgroup strict, không bỏ cờ trong unit triển khai.
Nếu sửa UI, build lại toàn bộ static. Dùng dữ liệu giả/kho tạm, test, commit từng phần và đẩy vào nhánh PR đã xác minh, không force-push.
Không Approve PR cùng tác giả, đóng mốc chưa đủ bằng chứng hoặc resolve thread #157/#158 thay reviewer. Kiểm tra trạng thái GitHub hiện tại trước khi cập nhật issue; quyền merge/đóng issue trong phiên trước đến từ chỉ dẫn rõ của người dùng.
```
