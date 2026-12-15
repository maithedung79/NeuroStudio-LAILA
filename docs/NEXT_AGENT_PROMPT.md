# Prompt cho phiên tiếp theo

```text
Tiếp tục LAILA Neuro Studio tại GitHub maithedung79/NeuroStudio-LAILA, trả lời bằng tiếng Việt. PR #42 đã gộp ở 706cfdd. Chủ dự án chọn feat/local-studio từ main cho bản cá nhân --local. Chưa triển khai lên mạng. Không tạo lại nhánh token hoặc các issue đã xóa.

Bản mã nguồn có start-local.sh và Start LAILA Local.cmd. Gói offline có Start Local.sh và Start Local.cmd.

Giữ bài kiểm thử tests/browser/local_journey.py cho bản nháp, xung đột giữa các tab và nhân bản sau khi lưu lỗi (c5604d1). Xem kế hoạch sau PR #47 trong docs/HANDOFF.md.

1. Kiểm tra git status -sb, git worktree list, git fetch origin, so sánh với GitHub, xem PR, review và CI. Giữ thay đổi đang có. Nếu PR local đã gộp, kiểm tra main và hỏi chủ dự án nhánh tiếp theo trước khi ghi.
2. Đọc docs/LOCAL.md, docs/HANDOFF.md, docs/HUONG_DAN_TIEP_QUAN.md, docs/TEAM_ISSUES.md và docs/WEB_TEST_REPORT.md. Ưu tiên cài đặt, lưu dự án, huấn luyện, so sánh và sao lưu. Giữ dữ liệu cũ và tách tài khoản. Không cấp Docker cho web hoặc tự chạy cục bộ nếu broker hỏng.
3. Dùng kho mới và dữ liệu giả. Chạy Ruff, pytest, npm test, Vite, wheel, tests/ops/local_launch.py và kiểm thử trình duyệt. Đồng bộ src/neurostudio/static khi đổi giao diện. Không gửi thư thật hay chạm dữ liệu đang sử dụng.
4. Cập nhật bốn tài liệu bàn giao sau mỗi mốc. Push đúng nhánh được chọn, xác minh SHA và CI. Gửi kết quả, link và giới hạn bằng tiếng Việt.
```
