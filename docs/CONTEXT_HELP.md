# Trợ giúp tại chỗ

Gợi ý dùng số đếm và trạng thái có cấu trúc, chạy hoàn toàn trong ứng dụng. Không gửi dữ liệu ra ngoài hoặc gọi AI. Nội dung Việt/Anh nằm trong contextHelp.ts, thứ tự chọn gợi ý được kiểm tra độc lập.

| ID | Điều kiện | Đích | Bài học |
|---|---|---|---|
| target | Không có cột nhãn hoặc nhãn trống | csv-target | data |
| features | Không còn đặc trưng | csv-features | data |
| missing-inputs | Có ô đặc trưng trống | csv-features | data |
| duplicates | Có đặc trưng trùng | csv-features | validation |
| imbalance | Phân loại có tỷ lệ lớp nhỏ hơn 0,2 | csv-target | classifiers |
| waiting | Tác vụ đang chạy, chưa có điểm | training-log | — |
| comparison | Các lượt thiếu hoặc khác thông tin đối chiếu | comparison-help | validation |
| backup | Đang ở phần cài đặt | backup-help | — |

Gợi ý lỗi chặn đứng trước rủi ro hiểu sai và tự học. Không tự chuyển nhãn, tạo job hoặc đánh dấu hoàn thành bài học. Đóng gợi ý giữ nguyên lỗi gốc. Escape trả focus về nút bật/tắt. Tùy chọn hiển thị chỉ lưu một cờ theo kho đã băm tên. Nội dung CSV, lịch sử thao tác và đường dẫn không được lưu trong tùy chọn này.

Chạy tests/browser/local_context_help.py và local_a11y_and_help.py bằng wheel đang xét. Ca tự động kiểm tra focus, trở về từ bài học, tắt/bật, Việt/Anh và 320 px. Kết quả này không thay cho buổi thử với người mới của #67.
