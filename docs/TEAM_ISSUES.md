# Bàn giao công việc nhóm LAILA · 14/12/2026

Nhánh tích hợp `feat/38-codex-account-workspace`. Mốc bắt đầu đợt này là `e5350d3`. Đã đối chiếu 11 issue mở trên GitHub. Trạng thái mở khác với mức độ hoàn thành trên nhánh. Không đóng issue, không thay người phụ trách, không push nhánh cá nhân hoặc merge main.

## Form và điểm khởi động

- [#24 · Tuấn Khang](https://github.com/maithedung79/NeuroStudio-LAILA/issues/24) và [#30 · Thế Dũng](https://github.com/maithedung79/NeuroStudio-LAILA/issues/30). Form nhận AuthClient từ bootstrap. Khi đổi tab trước khi nhận phản hồi, hủy fetch và bỏ kết quả cũ kể cả khi client bỏ qua tín hiệu. Sau khi máy chủ đã gửi cookie, giữ khóa đến khi xác nhận bằng /me. Hủy fetch không hoàn tác thao tác mà máy chủ đã ghi.
- `tests/browser/auth_handoff.py` mô phỏng riêng phản hồi đăng nhập chậm, sau đó đăng ký thật với SQLite và giữ lại bước /me để kiểm tra. Đã qua kiểm tra gửi hai lần, đổi tab, phản hồi đến muộn và xác nhận phiên. Xem [desktop](../assets/screenshots/accounts/login-desktop.png), [mobile](../assets/screenshots/accounts/register-mobile.png). Lỗi HTTP và mất mạng được kiểm tra trong `tests/browser/web_journey.py`.
- Chạy `npm test --prefix apps/web` và `npm run build --prefix apps/web`, cài lại wheel theo [WEB_TEST_REPORT.md](WEB_TEST_REPORT.md), sau đó chạy `python tests/browser/auth_handoff.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium`.

## Prompt tiếp tục

> Tiếp quản repo maithedung79/NeuroStudio-LAILA, nhánh feat/38-codex-account-workspace. Đọc docs/TEAM_ISSUES.md và docs/HANDOFF.md, fetch và kiểm tra git status trước khi sửa. Đối chiếu từng tiêu chí #3, #24–#30 với HEAD và các PR mới. Giữ phần đã tích hợp, bổ sung phần thiếu, kiểm tra lại #38, #39, #41. Không sửa nhánh cá nhân, không đóng issue hay merge main. Chạy test, cập nhật hai tài liệu bàn giao và commit, push lên đúng nhánh tích hợp.
