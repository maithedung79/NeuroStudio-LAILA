# Worker Docker cho dữ liệu bảng

Chế độ thử nghiệm cho nhóm tin cậy trên Linux. Máy chủ web quản lý phiên, quyền sở hữu, SQLite và hàng đợi. Mỗi tác vụ chạy trong một container mới. Dùng thư mục dữ liệu riêng để tránh trộn các lượt chạy của hai chế độ. Giữ proxy riêng và giới hạn người truy cập.

## Dựng và khởi động

Dùng tài khoản Linux thường, Python 3.12 có pip, uv và Docker Engine cục bộ có hỗ trợ giới hạn cgroup. Máy chạy launcher phải truy cập được Docker daemon và chia sẻ cùng đường dẫn tuyệt đối với daemon. Tài khoản có quyền Docker thường có quyền quản trị máy. Chỉ cấp quyền này cho người vận hành. Không dùng thư mục dữ liệu có dấu phẩy hoặc liên kết tượng trưng.

Từ thư mục gốc của repo, chạy các lệnh sau.

```bash
uv sync --locked --extra engine --extra dev
bash packaging/worker/build.sh
uv run --no-sync neurostudio --worker-image neurostudio-worker:cpu \
  --no-browser --data-dir "$HOME/neurostudio-docker" --port 8765
```

Mở http://127.0.0.1:8765 trên máy chủ. Nếu dùng proxy HTTPS, xem [hướng dẫn tài khoản](WEB_ACCOUNTS.md#dùng-thử-trong-nhóm-tin-cậy). Cờ `--local` chỉ dành cho chế độ cá nhân và không kết hợp với `--worker-image`.

Script dựng image tải các wheel theo hàm băm trong tệp khóa, đóng gói mã nguồn hiện tại, rồi cài đặt ngoại tuyến trong Docker. Image nền được ghim theo digest. Chạy lại script và khởi động lại máy chủ khi cập nhật. Launcher xác định ID image tại lúc khởi động và không tự tải image trong khi chạy. Chỉ sử dụng image do người vận hành kiểm soát.

## Kiểm tra sau khi cài

1. Đăng nhập và mở **Môi trường huấn luyện**. Kiểm tra Docker CPU, danh sách 6 mẫu và `worker_mode` bằng `docker-cpu` trong `GET /api/v1/system/status`.
2. Tạo Iris, chạy huấn luyện, đánh giá holdout và tải ZIP. Nhập một CSV nhỏ và mở thông tin các cột. Thử hủy tác vụ và kiểm tra số chỗ ở **Quản lý tác vụ**.
3. Khi đang chạy, dùng `docker ps --filter name=neurostudio-` để xem container. Khi kết thúc, Docker tự xóa container. Các kết quả vẫn nằm trong thư mục dữ liệu.

Kiểm thử tự động với thư mục tạm và tài khoản giả.

```bash
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu \
  uv run --no-sync pytest -q tests/test_account_workspace.py tests/test_docker_worker.py
```

Để chạy Chromium, cài wheel và Playwright theo [báo cáo kiểm thử](WEB_TEST_REPORT.md), rồi thêm `NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu` trước lệnh chạy `web_journey.py`.

## Phạm vi và khắc phục sự cố

- Hỗ trợ Iris, Diabetes và CSV với scikit-learn. Dùng chế độ thông thường cho GPU, ảnh, tải benchmark, Task Studio và các chức năng ngoài phạm vi. Khi bật Docker, máy chủ từ chối tác vụ không được hỗ trợ. Không tự đổi sang thực thi trên máy chủ khi Docker gặp lỗi.
- Worker dùng UID/GID của launcher, root filesystem chỉ đọc, không có mạng ngoài, tắt các capability, giới hạn 2 CPU, 2 GiB bộ nhớ, 128 PID và 256 MiB cho `/tmp`. Worker được ghi thư mục chạy hiện tại và thư mục dữ liệu đích nếu cần. Thư mục lượt chạy cha và dữ liệu đầu vào đã lưu chỉ đọc. Không gắn cơ sở dữ liệu, khóa ký phiên hay Docker socket vào container.
- Khi Docker không hoạt động, khôi phục daemon và kiểm tra `worker.log` của lượt chạy. Nếu không thể dọn container, hàng đợi dừng. Khởi động lại launcher sau khi Docker hoạt động để dọn container còn lại. Tác vụ đang chạy khi máy chủ bị ngắt được đánh dấu gián đoạn. Tác vụ đã xếp hàng với Docker cần tiếp tục bằng Docker.
- Hạn mức CPU và RAM không giới hạn dung lượng thư mục gắn ngoài. Thiết lập hạn mức đĩa và inode, giám sát dung lượng và sao lưu khi đã dừng launcher. API và launcher vẫn dùng chung máy chủ. Cần tách quyền Docker khỏi tiến trình web, kiểm soát tệp kết quả và có môi trường cách ly mạnh hơn trước khi tiếp nhận người dùng không tin cậy. Xem [RFC](DOCKER_WORKER_RFC.md). Giữ chức năng Python tùy chỉnh ở chế độ cá nhân.
