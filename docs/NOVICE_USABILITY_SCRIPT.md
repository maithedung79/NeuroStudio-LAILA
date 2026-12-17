# Thử LAILA cùng người mới · #67

**Chưa có kết quả người thật.** Đây là kịch bản để điều phối viên dùng trực tiếp. Ghi kết quả đã ẩn danh vào bảng nghiệm thu #68 sau khi thử. Không tính buổi chạy tự động hay tự kiểm tra của người phát triển vào số người mới.

## Chuẩn bị

Dành khoảng 30–45 phút. Chọn người chưa tham gia phát triển. Giải thích rằng buổi thử đánh giá ứng dụng và họ có thể dừng bất kỳ lúc nào. Không ghi tên, tài khoản, nội dung riêng tư, ảnh màn hình hoặc đường dẫn cá nhân.

- Dùng kho thử trống, tách khỏi dữ liệu đang dùng. Chuẩn bị ZIP cài đặt đúng nền tảng và SHA-256 của nó, hoặc bản mã nguồn có mạng lần đầu. Ghi rõ loại đã thử. Chưa chạy launcher hộ người tham gia.
- Để [diem_thi_mau.csv](fixtures/diem_thi_mau.csv) và [hướng dẫn cá nhân](LOCAL.md) ở nơi dễ thấy. CSV hoàn toàn giả lập, không dùng cho quyết định về người học.
- Đọc riêng cột nhiệm vụ. Bắt đầu bấm giờ khi giao T1. Sau 90 giây bế tắc hỏi người tham gia có muốn một gợi ý không. Đếm từng lần trợ giúp, ghi bước đầu tiên gây nhầm lẫn và thời điểm dừng. Dừng thử nếu có nguy cơ ghi vào kho thật.

## Nhiệm vụ và điều cần đối chiếu

| Mã | Lời đọc cho người tham gia | Điều phối viên kiểm tra |
|---|---|---|
| T1 | Hãy mở LAILA trên máy này và chỉ nơi bạn sẽ lưu công việc. | Chọn đúng launcher, mở trang dự án không đăng nhập. Xác định đúng kho và địa chỉ loopback. Ghi lỗi cài đặt và thời gian chờ. |
| T2 | Hãy thử một ví dụ Iris và cho biết lần chạy đầu tiên đạt kết quả nào. | Dừng đồng hồ lần đầu khi hiện kết quả huấn luyện thành công. Phân biệt validation và test. |
| T3 | Dùng tệp điểm mẫu để dự đoán kết quả học tập. Hãy kiểm tra dữ liệu trước khi chạy. | 60 dòng, cột đích thứ hai `kết_quả`, hai lớp, hai ô trống ở `bài_tập`. Không dùng `buổi` làm nhãn. Kiểm tra lượt chạy dùng CSV thay vì Iris. |
| T4 | Thử hai cấu hình, so sánh và giải thích bạn sẽ giữ lượt nào. | Có thể đổi C của LogisticRegression từ 1 sang 0.25. Hai lượt cùng dữ liệu, seed và tập validation. Chỉ dùng test sau khi chọn. |
| T5 | Thử dự đoán với 45 phút ôn, 7 bài tập vào buổi Sáng. Lưu mô hình để dùng trong Python. | Đúng lượt, nhãn và xác suất. Nhận ra ZIP mô hình, JSON dự án, ZIP cài đặt và ZIP sao lưu toàn kho. |
| T6 | Hãy mang các dự án sang kho khác, rồi tìm lại hai lượt vừa so sánh. | Tạo ZIP toàn kho và lưu riêng mã SHA-256. Chọn khôi phục từ tệp sang thư mục mới, mở lại và huấn luyện CSV. Quay lại kho cũ và đối chiếu lịch sử. |
| T7 | Tìm cách báo lỗi an toàn và mở một bài học khi không có mạng. | **Máy & cài đặt → Xuất chẩn đoán (không có dataset)**. Người dùng xem lại `neurostudio-diagnostics.json` trước khi chia sẻ. Phân biệt tài liệu ngoài cần mạng. |

## Phiếu quan sát cho từng buổi

- Mã buổi ngẫu nhiên, ngày, SHA ứng dụng, hệ điều hành, trình duyệt, gói cài, trạng thái mạng
- Thời gian tới lần huấn luyện thành công đầu tiên, thời gian cài đặt, tổng số lần trợ giúp
- Mỗi hàng chọn một kết quả trong **Tự làm / Có hỗ trợ / Bỏ dở / Chưa thử**.

| Mã | Kết quả | Phút và giây | Số gợi ý | Bước vướng, dữ liệu hoặc lượt đã chọn nhầm | Sau khi thử lại |
|---|---|---|---|---|---|
| T1 | | | | | |
| T2 | | | | | |
| T3 | | | | | |
| T4 | | | | | |
| T5 | | | | | |
| T6 | | | | | |
| T7 | | | | | |

Sau mỗi buổi, thử lại bước vướng trên kho sạch và ghi SHA đã sửa. Ghi riêng phần người tham gia tự làm và phần do điều phối viên chạy. Với nhóm nhỏ, báo cáo cả số người và tỷ lệ tự hoàn thành T1–T6. Mốc tham khảo là 80% tự hoàn thành. Lỗi mất dữ liệu, chạy nhầm hoặc đánh giá sai lượt phải được xử lý và thử lại trước khi kết luận đạt.
