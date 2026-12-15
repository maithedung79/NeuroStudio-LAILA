# Prompt cho agent tiếp theo

Sao chép khối dưới đây vào phiên có kết nối GitHub. Mã nguồn và tài liệu bàn giao cùng nằm trên [nhánh Codex](https://github.com/maithedung79/NeuroStudio-LAILA/tree/feat/38-codex-account-workspace) của [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42).

```text
Tiếp tục LAILA Neuro Studio tại GitHub maithedung79/NeuroStudio-LAILA. Trả lời bằng tiếng Việt. Chủ dự án đã chọn duy nhất nhánh feat/38-codex-account-workspace (PR #42) cho mã nguồn và bàn giao. Không tạo lại nhánh token.

Mốc 905cf46 sửa sao lưu thiếu tệp khi thư mục không đọc được. CI 3074371 đã chạy npm test và Ruff cho scripts. Đợt thử cô lập tại 08991ed đạt 190 bài Python với Docker, 42 bài Node và 256 yêu cầu HTTPS. Chạy lại tests/ops/disk_full.py theo docs/PRODUCTION.md bằng bubblewrap. Máy Cloud dùng driver cgroup none, --require-limits đã từ chối mở socket. Chưa xác nhận trên máy đích.

Chủ dự án đã yêu cầu gộp PR #42 vào main sau kiểm thử. Kiểm tra kết quả gộp trên GitHub trước khi tiếp tục. Sau bb16102 đã ghép giao dịch users và owner_id (#25). Giữ kiểm thử hồi quy khi nâng cấp cùng kịch bản hai tài khoản ở tests/test_week4_auth_integration.py.

1. Kiểm tra git status -sb, git worktree list, git fetch origin và so sánh HEAD với nhánh tích hợp trên GitHub. Giữ thay đổi đang có. Đọc docs/HANDOFF.md, docs/HUONG_DAN_TIEP_QUAN.md, docs/TEAM_ISSUES.md và docs/WEB_TEST_REPORT.md từ đầu nhánh mới nhất. Nếu PR #42 đã gộp, kiểm tra main và hỏi chủ dự án về nhánh kế tiếp trước khi ghi.
2. Xem CI, review, PR mới và mọi issue mở, kể cả phần việc của người khác. Đối chiếu #30, #38, #39, #41, #43–#46 với mã và kiểm thử theo trạng thái GitHub hiện tại. Chủ dự án đã xác nhận xóa vĩnh viễn #3 và #24–#29 sau khi hoàn thành. Không tạo lại. PR #40 đã có trong lịch sử. Sửa lỗi tái hiện được và hoàn thiện các tiêu chí còn thiếu.
3. Dùng dữ liệu giả trong thư mục mới. Kiểm tra Ruff, pytest, npm test, build Vite, wheel cài mới, desktop/mobile, phân quyền, Docker CPU, HTTPS, SMTP thử, tải, nâng cấp và phục hồi. Nếu đổi giao diện, cập nhật cả src/neurostudio/static. Giữ dữ liệu cũ trong --local. Không cấp Docker cho web hoặc tự chuyển tác vụ sang chạy cục bộ khi broker hỏng.
4. Xem docs/PRODUCTION.md. Máy thử cũ không áp đủ cgroup v2. Nếu có máy đích được phép, ưu tiên kiểm tra --require-limits, hai UID systemd, TLS, SMTP, ổ đĩa và khôi phục. Nếu chưa có máy đích, tiếp tục phần kiểm tra cô lập. Không tự mở Internet, gửi thư thật, chạm dữ liệu đang phục vụ, tự gộp PR khác, đóng issue, đổi phân công hay ghi đè nhánh người khác.
5. Sau mỗi mốc và trước khi hết ngữ cảnh, cập nhật docs/HANDOFF.md, docs/TEAM_ISSUES.md, docs/WEB_TEST_REPORT.md và docs/NEXT_AGENT_PROMPT.md. Commit theo nhóm, push đúng nhánh Codex, xác minh SHA và theo dõi CI. Gửi link PR, kết quả, giới hạn và prompt cho phiên kế tiếp.
```

[Hướng dẫn từng bước](HUONG_DAN_TIEP_QUAN.md) · [Tiến độ đã lưu](HANDOFF.md) · [Đối chiếu issue](TEAM_ISSUES.md) · [Kết quả thử](WEB_TEST_REPORT.md)
