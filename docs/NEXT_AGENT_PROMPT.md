# Prompt cho phiên tiếp theo

```text
Tiếp tục dự án LAILA Neuro Studio tại maithedung79/NeuroStudio-LAILA trên nhánh `fix/local-issues`, trả lời bằng tiếng Việt. Tuyệt đối KHÔNG tự merge PR và KHÔNG tự đóng issue khi chưa có xác nhận rõ của chủ dự án.

1. Kiểm tra trạng thái Git và GitHub trước khi sửa bất kỳ tệp nào:
   - `git status -sb`, `git branch --show-current`, `git fetch origin`, đối chiếu `origin/main`, `origin/feat/49-thedung-local-complete` và `origin/fix/local-issues`.
   - Kiểm tra PR `#75`, PR của `fix/local-issues` vào `main`, và kết quả CI gần nhất của đúng SHA đầu nhánh `fix/local-issues`.
2. Đọc `docs/HANDOFF.md`, `docs/LOCAL_ACCEPTANCE.md`, `docs/WEB_TEST_REPORT.md` và `docs/NOVICE_USABILITY_SCRIPT.md` để nắm chính xác các phần đã kiểm chứng trên `fix/local-issues` (Local 1–8 `#49`–`#68`, `#76`–`#90`, gồm WebKit `pagehide` fix `af59907` đạt 0 `pageerror`).
3. Các việc ưu tiên tiếp theo (chỉ làm theo yêu cầu chủ dự án):
   - Hỗ trợ xử lý nhận xét review từ PR của `fix/local-issues` và đối chiếu trạng thái PR `#75`.
   - Hỗ trợ tổng hợp kết quả sau khi chủ dự án thực hiện các hạng mục ngoài tự động hóa: buổi thử nghiệm người dùng mới (`#67`), thử gói offline trên máy thứ hai tách mạng (`#56`), GPU NVIDIA CUDA thật, thiết bị di động/Apple Safari thật, và quyết định nghiệm thu `#68`.
4. Quy tắc bắt buộc:
   - Chỉ dùng kho tạm và dữ liệu giả; giữ đường chạy CSV trên CPU; không mở cổng công khai, không gửi thư thật hay cấp quyền Docker cho web.
   - Sau mỗi phần hoàn tất và kiểm thử đạt (Ruff, pytest, `npm test`, Vite đồng bộ `src/neurostudio/static/` chuẩn LF, và bài trình duyệt liên quan), commit & push ngay lên `origin/fix/local-issues` để dễ bàn giao sang phiên khác.
   - Không merge, không đóng issue. Báo lại rõ SHA, liên kết CI và giới hạn chưa thử bằng tiếng Việt.
```
