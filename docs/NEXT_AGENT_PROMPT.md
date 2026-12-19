# Prompt cho phiên tiếp theo

Đọc [trạng thái tích hợp hiện tại](INTEGRATION_STATUS_20261219.md) trước khi dùng các mốc lịch sử.

```text
Tiếp tục Neuro Studio tại maithedung79/NeuroStudio-LAILA. Trả lời bằng tiếng Việt.
Kiểm tra git status -sb, worktree, origin/main và head mới nhất của PR #198 trước khi sửa; giữ mọi thay đổi dở dang.
Đọc docs/INTEGRATION_STATUS_20261219.md, HANDOFF.md và FULL_PR_INPUT_HEADS.json.
#198 đã chứa #157, #158, #197 và #200; không tích hợp lại hoặc chọn asset từ một nhánh riêng.
Mã sản phẩm a3911c5 có Build ID 0.0.1b1+7a836e291ceb. Các commit tiếp theo chỉ thêm kiểm thử và tài liệu.
Đối chiếu CI trên đúng SHA head: giữ nhãn ci:torch-cpu và ci:cross-browser, đọc log nếu có lỗi; không dùng run cũ bị hủy/job skip làm bằng chứng pass.
Đã chạy 556 backend đạt/5 skip hạ tầng, 100 Node với hai shell, 7 script Chromium và 29 Docker chức năng. Đọc báo cáo cho kết quả tài khoản, ZIP loopback và nâng cấp hai bản Linux.
Đọc lại mô tả/comment của các issue còn mở nếu có cập nhật mới. Rà soát 34 issue hiện tại đã được ánh xạ trong báo cáo; không viết lại các bản sửa có sẵn.
Giữ #56/#66/#67/#68/#110 và #140/#141 theo bằng chứng nghiệm thu; không giả lập người mới, máy vật lý, CUDA hoặc staging sản xuất. Cloud hiện không xác minh được cgroup strict, không bỏ cờ trong unit triển khai.
Nếu sửa UI, build lại toàn bộ static. Dùng dữ liệu giả/kho tạm, test, commit từng phần và đẩy vào nhánh PR đã xác minh, không force-push.
Không tự merge main, Approve, đóng các mốc nghiệm thu hoặc resolve thread #157/#158 thay reviewer.
```
