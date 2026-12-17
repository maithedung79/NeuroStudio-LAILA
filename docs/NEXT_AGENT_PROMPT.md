# Prompt cho phiên tiếp theo

```text
Tiếp tục dự án LAILA Neuro Studio tại maithedung79/NeuroStudio-LAILA trên nhánh `fix/local-issues`, trả lời bằng tiếng Việt. Tuyệt đối KHÔNG tự merge PR và KHÔNG tự đóng issue khi chưa có xác nhận rõ của chủ dự án.

1. Kiểm tra `git status -sb` và `git branch --show-current`. Làm theo `docs/HUONG_DAN_TIEP_QUAN.md` để lấy đúng các nhánh, kể cả khi bản clone chỉ theo dõi `main`. Giữ nguyên mọi commit mới của người khác.
   - Đối chiếu PR #75 và #91, đầu nhánh `fix/local-issues`, `main` và CI của đúng SHA. Nếu #91 đã gộp hoặc đóng, kiểm tra lại nhánh đích cho việc được giao.
2. Đọc `docs/HANDOFF.md` và `docs/MASTERPLAN.md` trước. Đối chiếu kết quả từng SHA ở `docs/LOCAL_ACCEPTANCE.md` và `docs/WEB_TEST_REPORT.md`. Kịch bản thử với người mới ở `docs/NOVICE_USABILITY_SCRIPT.md`.
3. Chọn việc theo yêu cầu của chủ dự án.
   - Khi review #91, kiểm tra các nhận xét mới trên cả hai PR. Đối chiếu với mã đầu nhánh trước khi sửa vì nhiều lỗi đã có commit xử lý.
   - Sau khi tích hợp bản nền, theo kế hoạch #92. Hai việc P1 là #105 (lịch sử) và #106 (CI). Việc P2 là #107 (nhận diện bản dựng). Kiểm tra trạng thái từng issue trước khi bắt đầu.
   - Hỗ trợ tổng hợp kết quả sau khi chủ dự án thực hiện các hạng mục ngoài tự động hóa: buổi thử nghiệm người dùng mới (`#67`), thử gói offline trên máy thứ hai tách mạng (`#56`), GPU NVIDIA CUDA thật, thiết bị di động/Apple Safari thật, và quyết định nghiệm thu `#68`.
4. Cách kiểm thử và bàn giao cho PR #91
   - Chỉ dùng kho tạm và dữ liệu giả; giữ đường chạy CSV trên CPU; không mở cổng công khai, không gửi thư thật hay cấp quyền Docker cho web.
   - Sau mỗi phần hoàn tất và kiểm thử đạt (Ruff, pytest, `npm test`, Vite đồng bộ `src/neurostudio/static/` chuẩn LF, và bài trình duyệt liên quan), commit & push ngay lên `origin/fix/local-issues` để dễ bàn giao sang phiên khác.
   - Không merge, không đóng issue. Báo lại rõ SHA, liên kết CI và giới hạn chưa thử bằng tiếng Việt.
```
