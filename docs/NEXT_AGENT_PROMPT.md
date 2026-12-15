# Prompt cho phiên tiếp theo

```text
Tiếp tục LAILA Neuro Studio tại maithedung79/NeuroStudio-LAILA, trả lời bằng tiếng Việt. Chủ dự án muốn hoàn thiện bản cá nhân --local trước khi mở rộng website. Dùng đúng feat/local-beta-checks, không tạo nhánh mới.

1. Kiểm tra git status -sb, git branch --show-current, git ls-remote origin refs/heads/main refs/heads/feat/local-beta-checks và gh pr view 48 --json state,headRefOid,mergeCommit,statusCheckRollup. Đối chiếu main, PR và CI của từng SHA. Giữ thay đổi đang có. Ngoại lệ phê duyệt của #48 không áp dụng cho PR khác.
2. Đọc docs/MASTERPLAN.md, docs/LOCAL.md, docs/HANDOFF.md, docs/HUONG_DAN_TIEP_QUAN.md và docs/WEB_TEST_REPORT.md. Bắt đầu Local 1. Trên hai bản 7d0bfe2 và 87eeaaf, nhập CSV rỗng hoặc sai dấu nháy từ trang chủ vẫn sinh dự án Iris. Dùng nút Nhập CSV trong Chromium, thêm bài hồi quy trước khi sửa Workspace.tsx. Kiểm tra thử lại, hủy, đổi dự án và tải lại. Giữ bài CSV qua API và kiểm tra đăng nhập riêng.
3. Chỉ dùng kho tạm và dữ liệu giả. Chạy Ruff, pytest, npm test, Vite, wheel và các bài trình duyệt liên quan. Đồng bộ src/neurostudio/static khi đổi giao diện. Không dùng dữ liệu thật, gửi thư thật, mở cổng công khai hoặc cấp quyền Docker cho web.
4. Cập nhật tài liệu bàn giao theo kết quả, ghi rõ phần chưa thử. Kiểm tra nhánh trước khi đẩy, đối chiếu SHA từ xa. Nếu PR #48 đã gộp, đẩy lên nhánh này không tự chạy CI của PR cũ. Báo lại SHA, liên kết và giới hạn bằng tiếng Việt.
```
