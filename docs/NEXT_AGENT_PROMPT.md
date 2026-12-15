# Prompt cho phiên tiếp theo

```text
Tiếp tục LAILA Neuro Studio tại GitHub maithedung79/NeuroStudio-LAILA, trả lời bằng tiếng Việt. PR #47 đã gộp vào main ở 7d0bfe2. PR #48 (feat/local-beta-checks) tiếp tục bản cá nhân --local. CI 49458851676 của b711d39 đã đạt trên Ubuntu và Windows, gồm Chromium, CSV và ZIP ngoại tuyến. Xem docs/WEB_TEST_REPORT.md.

1. Chạy git status -sb, git fetch origin và gh pr view 48 --json state,headRefOid,reviewDecision,mergeStateStatus,statusCheckRollup. Nếu PR còn mở, đối chiếu SHA mới nhất với CI và kiểm tra yêu cầu phê duyệt trước khi gộp. Nếu đã gộp, kiểm tra main và xác nhận nhánh tiếp theo với chủ dự án trước khi ghi. Giữ thay đổi đang có.
2. Đọc docs/LOCAL.md, docs/HANDOFF.md, docs/HUONG_DAN_TIEP_QUAN.md, docs/TEAM_ISSUES.md và docs/WEB_TEST_REPORT.md. Ưu tiên cài đặt, lưu dự án, huấn luyện, so sánh và sao lưu. Giữ dữ liệu cũ và tách tài khoản. Không cấp Docker cho web hoặc tự chạy cục bộ nếu broker hỏng.
3. Dùng kho mới và dữ liệu giả. Chạy Ruff, pytest, npm test, Vite, wheel, tests/ops/local_launch.py và kiểm thử trình duyệt. Đồng bộ src/neurostudio/static khi đổi giao diện. Không gửi thư thật hay chạm dữ liệu đang sử dụng.
4. Cập nhật bốn tài liệu bàn giao sau mỗi mốc. Push đúng nhánh được chọn, xác minh SHA và CI. Gửi kết quả, link và giới hạn bằng tiếng Việt.
```
