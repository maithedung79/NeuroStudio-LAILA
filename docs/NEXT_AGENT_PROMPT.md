# Prompt cho agent tiếp theo

Sao chép nguyên khối sau vào phiên có kết nối GitHub. Không cần chép tệp dữ liệu, khóa, mật khẩu hay biến môi trường của phiên cũ.

```text
Tiếp tục dự án LAILA Neuro Studio trên GitHub maithedung79/NeuroStudio-LAILA. Trả lời bằng tiếng Việt. Đọc docs/HANDOFF.md, docs/HUONG_DAN_TIEP_QUAN.md và docs/TEAM_ISSUES.md trên nhánh token, sau đó đối chiếu với đầu nhánh tích hợp feat/38-codex-account-workspace của PR #42. Nhánh token là mốc bàn giao. Ưu tiên mã mới nhất đã kiểm tra, không reset về một SHA cũ.

1. Xem git status -sb, git worktree list, fetch origin, so sánh main, nhánh tích hợp và token, lịch sử PR #40, các PR mới, CI và review. Giữ mọi thay đổi đang có. Nếu PR #42 đã gộp hoặc nhánh đã đổi, xác định lại nhánh làm việc với lịch sử mới nhất.
2. Rà tất cả issue mở, kể cả việc được giao cho người khác. Đối chiếu #3, #24–#30, #38, #39, #41, #43–#46 với mã, kiểm thử và kết quả ghi trong docs/WEB_TEST_REPORT.md. Đừng làm lại phần đã đạt. Sửa lỗi tái hiện được, hoàn thiện phần thiếu và giữ ghi nhận tác giả.
3. Dùng dữ liệu giả trong thư mục mới. Kiểm tra Ruff, pytest, npm test, build Vite, wheel cài mới, luồng desktop/mobile, phân quyền hai tài khoản, Docker CPU, HTTPS, SMTP thử, giới hạn, tải, nâng cấp, sao lưu và khôi phục. Khi sửa giao diện, cập nhật cả src/neurostudio/static. Đọc docs/PRODUCTION.md trước khi thử chế độ máy chủ. Không cấp quyền Docker cho web, không chạy tác vụ cách ly bằng tiến trình cục bộ khi broker hỏng. Giữ dữ liệu NULL trong --local.
4. Máy thử cũ chưa áp được giới hạn cgroup v2. Trên máy đích được phép, xác minh --require-limits, hai danh tính systemd, chứng chỉ, SMTP, dung lượng và quy trình phục hồi. Nếu chưa có đích, tiếp tục phần làm được bằng môi trường cô lập. Không tự mở Internet, gửi thư thật, chạm dữ liệu đang phục vụ, thay người phụ trách, đóng issue, gộp main, ghi đè nhánh người khác hoặc force push.
5. Sau từng mốc đã kiểm tra và trước khi hết ngữ cảnh, cập nhật docs/HANDOFF.md, docs/TEAM_ISSUES.md, docs/WEB_TEST_REPORT.md và prompt này. Commit từng nhóm thay đổi. Push nhánh tích hợp và cập nhật token bằng fast-forward theo hướng dẫn. Kiểm tra SHA từ xa và theo dõi CI. Cuối phiên gửi link PR, nhánh token, kết quả thực tế, giới hạn, việc còn lại và prompt sao chép cho phiên sau.
```

[Hướng dẫn từng bước](HUONG_DAN_TIEP_QUAN.md) · [Tiến độ đã lưu](HANDOFF.md) · [15 issue](TEAM_ISSUES.md) · [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42)
