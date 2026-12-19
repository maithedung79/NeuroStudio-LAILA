# Prompt tiếp tục GPU nhiều hãng

Copy khối đầu tiên dưới đây sang agent mới. Bàn giao chính: [GPU_MULTI_VENDOR_HANDOFF.md](GPU_MULTI_VENDOR_HANDOFF.md). Các mốc #201 ở cuối file là lịch sử, không phải nhiệm vụ hiện tại.

```text
Tiếp tục Neuro Studio, repo maithedung79/NeuroStudio-LAILA, trả lời bằng tiếng Việt.

Người dùng muốn bổ sung GPU cho web, tự nhận/chọn GPU tương thích và hỗ trợ các họ phổ biến: NVIDIA/CUDA, AMD/ROCm, Intel/XPU, Apple Silicon/MPS. Agent trước được yêu cầu dừng viết code và bàn giao vì gần hết context. Hãy tiếp tục bản WIP hiện có, không viết lại từ main.

Đầu tiên đọc docs/GPU_MULTI_VENDOR_HANDOFF.md và bản cập nhật docs/GPU_STABILIZATION.md. Kiểm tra git status -sb, log, worktree và branch. Workspace /workspace/NeuroStudio-LAILA; nhánh feat/web-cuda-worker, base main 1dbe7ee3aa5ba786742f1d018d3e3bd4e9efcf0b (#201 đã merge). Giữ mọi sửa WIP/untracked; không reset/clean/checkout đè. Nếu sang workspace khác, fetch nhánh WIP này và kiểm tra commit mới nhất trước khi sửa.

GPU CHƯA HOÀN TẤT. Đã có adapter native CUDA/ROCm/XPU/MPS, broker CDI torch-gpu/auto, quota/resource ledger, capability API, UI và locks mới. Chưa có recipe image GPU/build.sh auto, chưa có GPU hardware E2E. Không dùng CI #201 hoặc test CPU trung gian để tuyên bố nhánh GPU đã đạt.

Ưu tiên: đọc/rà diff; chạy lại checks mục Lệnh khởi đầu trong handoff; thêm test CDI/broker/capability/manifest/quota/recovery; test canonical adapter chia sẻ budget với compiled runtime/watchdog; hoàn thiện images và auto installer theo vendor; dựng lại toàn bộ static; test wheel, CPU fallback và GPU acceptance opt-in. Các điểm còn thiếu/bug cần rà nằm cụ thể trong handoff.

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
