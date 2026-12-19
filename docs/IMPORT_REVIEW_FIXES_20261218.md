# Hồi quy nhập CSV #159–#161

Main gốc `c24f814`; Windows, Python 3.12.10, Chromium 151.0.7922.34; chỉ kho tạm.

- #159: chỉ tính mất cân bằng cho phân loại, duyệt min/max bằng vòng lặp. Node thử 180.000 khóa ở cả regression/classification và lớp lệch. Playwright nhập CSV hồi quy 180.000 nhãn khác nhau qua form chia tự động, mở Studio không pageerror và không cảnh báo lớp; CSV phân loại lệch vẫn hiện gợi ý.
- #160: lấy đủ mẫu trước khi gửi upload tạo dự án; mẫu chưa có báo lỗi có thể thử lại. Playwright giữ riêng phản hồi templates đầu tiên: upload/project đúng một lần, không lỗi JS; mở dự án đã lưu khi mẫu vẫn đang chờ. Khi mọi lần đọc mẫu thất bại không gửi import, thử lại thành công với đúng một upload/project mới.
- #161: mọi lần đọc danh sách dataset (khởi động, thư viện và sau import) qua cùng bộ đếm yêu cầu. Playwright giữ phản hồi khởi động hai dataset, nhập CSV thứ ba rồi trả phản hồi cũ: CSV vẫn chọn đúng, nút train vẫn bật, mở được hộp kiểm tra trước train.

93 bài Node đạt; TypeScript/Vite đạt; cả ba ca trong `local_review_imports.py` đạt trên Chromium. Chưa chạy các ca mới trên Firefox/WebKit/Linux tại máy này; CI hiện có tiếp tục kiểm tra hồi quy chung. Không sửa backend/lockfile/CI, không merge.
