# LAILA trên máy cá nhân

Bạn có thể lưu dự án, huấn luyện bằng CPU và xem lại kết quả trên máy của mình. Chế độ `--local` không hỏi tài khoản và chỉ nhận kết nối từ chính máy đó. Hãy dùng trên máy bạn tin cậy.

## Mở ứng dụng

Giải nén toàn bộ thư mục vào nơi bạn có quyền ghi. Tránh mở trực tiếp tệp trong cửa sổ xem ZIP.

| Bản cài | Windows x64 | Linux x86-64 |
|---|---|---|
| Mã nguồn, có mạng khi cài lần đầu | Nhấp đúp **Start LAILA Local.cmd** | `bash start-local.sh` |
| Gói offline đã tạo cho đúng hệ điều hành | Nhấp đúp **Start Local.cmd** | `bash "Start Local.sh"` |

Bản mã nguồn chuẩn bị uv, Python 3.12, giao diện và các thư viện CPU cần cho Iris, Diabetes và CSV. Không cần tự cài Node.js hay Docker. Giữ cửa sổ lệnh mở trong khi làm việc. Lần đầu có thể mất vài phút. Nếu trình duyệt không tự mở, dùng đúng địa chỉ in trong cửa sổ lệnh. Cổng mặc định là 8765, ứng dụng chọn cổng khác khi cần.

Muốn dùng môi trường Python đã cài sẵn, chạy `uv sync --locked --extra engine`, sau đó `uv run --no-sync neurostudio --local`. Các tác vụ PyTorch, GPU, tải mô hình và tải dữ liệu cần chuẩn bị riêng. Để dùng máy không có mạng, vào phần cài đặt trên máy cùng hệ điều hành, tạo gói offline cho CSV và chuyển ZIP sang máy đích. ZIP cài đặt không kèm dự án cá nhân.

## Mô hình đầu tiên

1. Chọn mẫu **Iris** trong danh sách dự án. Đổi tên để dễ nhận ra.
2. Xem dữ liệu và cách chia tập. Trong bước mô hình, giữ cấu hình mặc định cho lần đầu.
3. Mở **Huấn luyện** và nhấn **Bắt đầu huấn luyện**. Chờ trạng thái hoàn tất.
4. Xem **Đánh giá** trên tập validation. Chỉ dùng holdout test khi đã chọn xong mô hình. Vào bước xuất để tải mã Python và kết quả.

## Khi lưu dự án bị gián đoạn

Khi đổi tên hoặc sửa cấu hình, chờ trạng thái **Đã lưu**. Nếu lưu không thành công, chọn **Thử lưu lại** hoặc **Tải JSON** để giữ cấu hình. Nếu trình duyệt cho phép, ứng dụng giữ tạm cấu hình chưa lưu trong sessionStorage của tab cá nhân, theo thư mục dữ liệu. Tải lại cùng địa chỉ trong chính tab đó để mở hộp thoại khôi phục. Bản nháp có thể gồm mã tùy chỉnh, không chứa tệp dữ liệu hay trọng số.

- Chọn **Lưu vào dự án** khi phiên bản gốc chưa thay đổi.
- Nếu tab khác đã lưu hoặc dự án gốc vào thùng rác, chọn **Lưu thành bản sao** hoặc tải JSON.
- Khi trình duyệt chặn lưu trữ hoặc báo hết chỗ, tải JSON trước khi rời trang. Đóng tab có thể xóa bản nháp. Bản nháp không thay thế bản sao lưu đầy đủ.

Ở bước **Xuất dự án**, nút **Nhân bản dự án** lưu thay đổi trước khi tạo bản sao. Nếu lưu thất bại, bạn vẫn ở dự án hiện tại. Chọn **Sao lưu project JSON** để giữ bản đang sửa, hoặc thử nhân bản lại khi kết nối ổn định.

## Giữ dữ liệu

- Kho mặc định nằm trong `%LOCALAPPDATA%\\NeuroStudio` trên Windows và `~/.local/share/NeuroStudio` trên Linux nếu không đổi XDG_DATA_HOME. Xem đường dẫn thực tế trong cửa sổ lệnh.
- Thêm `--data-dir "đường dẫn"` để chọn kho. Dùng đúng đường dẫn mỗi lần khởi động. Khi thử nghiệm, chọn một thư mục mới. Mỗi kho chỉ được mở bởi một phiên máy chủ.
- Đóng tab vẫn để tác vụ chạy. Chờ tác vụ và việc lưu hoàn tất rồi dùng Ctrl+C trong cửa sổ lệnh để dừng. Với kho cũ, sao lưu trước khi nâng cấp. Dự án chưa có chủ vẫn thuộc chế độ cá nhân. Các dự án đã gắn tài khoản chỉ mở trong chế độ tài khoản.
- Trình khởi động cũ `Start Neuro Studio.cmd` hoặc `bash start.sh` vẫn mở chế độ tài khoản. Không cấu hình cổng công khai, proxy hoặc SMTP cho bản cá nhân.
