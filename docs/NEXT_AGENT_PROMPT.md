# Prompt tiếp quản LAILA

Sao chép toàn bộ khối dưới đây vào phiên mới có kết nối GitHub. Không cần chép mật khẩu, khóa, biến môi trường hay dữ liệu người dùng.

```text
Tiếp tục trực tiếp phát triển GitHub maithedung79/NeuroStudio-LAILA trên duy nhất nhánh feat/38-codex-account-workspace (PR #42). Mục tiêu là sản phẩm LAILA công khai thực sự dùng được, dễ dùng trên máy tính và điện thoại. Hãy thực hiện, kiểm thử, sửa lỗi và bàn giao bằng tiếng Việt.

1. Kiểm tra git status -sb, git worktree list, fetch origin và so sánh HEAD với origin/feat/38-codex-account-workspace, main và các PR mới. Bắt đầu từ đầu nhánh mới nhất. 7731c5c là mốc lịch sử, không reset về mốc này. Nếu có thay đổi chưa commit, đọc và giữ chúng. Không force push, không ghi đè nhánh cá nhân, không tự merge main, không đóng issue hay thay người phụ trách.
2. Đọc phần cập nhật mới nhất trước trong docs/HANDOFF.md và docs/TEAM_ISSUES.md. Đọc kỹ docs/WEB_TEST_REPORT.md, docs/MASTERPLAN.md, docs/DOCKER_CPU.md, docs/DOCKER_WORKER_RFC.md, docs/WEB_ACCOUNTS.md và docs/PRODUCTION.md nếu đã có. Kiểm tra GitHub Actions và đối chiếu tiêu chí của #3, #24–#30, #38, #39, #41, #43–#46 với mã nguồn, cả các phần việc của thành viên khác. Không áp dụng lại PR đã có trong lịch sử.
3. Theo danh sách việc còn mở ở đầu HANDOFF.md, hoàn thiện và kiểm tra tiếp dịch vụ Docker tách khỏi web, hạn mức và dọn dữ liệu theo chủ sở hữu, email xác minh và phục hồi, quản lý tài khoản, giao diện Việt/Anh, hiệu năng, độ tin cậy, sao lưu và triển khai. Giữ chức năng cục bộ và dữ liệu cũ. Không cho web quyền Docker hoặc âm thầm chuyển tác vụ cách ly sang chạy trực tiếp.
4. Dùng dữ liệu giả, thư mục tạm, hộp thư thử và cơ sở dữ liệu riêng khi kiểm tra. Chạy lại Ruff, pytest, npm test, npm run build, đóng gói wheel mới, thử các hành trình Chromium desktop/mobile, Docker thật và HTTPS/SMTP theo WEB_TEST_REPORT.md. Kiểm tra tải, lỗi, khởi động lại và phục hồi vào thư mục mới. Ghi rõ phần đã chạy, phần chưa xác minh và điều kiện còn thiếu. Nếu cập nhật giao diện, commit cả src/neurostudio/static và đối chiếu với bản cài mới.
5. Chỉ phát hành lên máy chủ Internet sau khi xác định đúng đích và quyền triển khai. Không ghi bí mật vào repo, log hoặc chat. Nếu thiếu hạ tầng thật, hoàn tất mọi kiểm thử và cấu hình triển khai có thể làm trong môi trường cô lập. Phân biệt kết quả thử với website thực sự đang phục vụ.
6. Commit và push từng mốc vào đúng refs/heads/feat/38-codex-account-workspace, theo dõi và xử lý CI. Trước khi hết ngữ cảnh, cập nhật docs/HANDOFF.md, docs/TEAM_ISSUES.md, docs/WEB_TEST_REPORT.md và docs/NEXT_AGENT_PROMPT.md. Trong trả lời cuối ghi commit đã push, link PR, kết quả kiểm thử, giới hạn, việc tiếp theo và prompt sao chép cho phiên sau.
```
