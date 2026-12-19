# Prompt cho phiên tiếp theo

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
