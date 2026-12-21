# Worker Docker cho dữ liệu bảng


Cập nhật GPU: xem [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md) cho build targets, readiness nền, máy thuê, bộ nghiệm thu opt-in và phạm vi bằng chứng. Phần số liệu/lộ trình lịch sử bên dưới không thay thế nghiệm thu GPU thật.
## Kiểm tra giới hạn trước triển khai

Dùng [mẫu systemd và Nginx](PRODUCTION.md) với `neurostudio-broker --require-limits` trên máy đích. Cờ này chạy một container kiểm tra cgroup v2 trước khi mở socket, sau đó kiểm tra trong từng tác vụ. Chỉ nhận cờ Docker chưa chứng minh giới hạn có hiệu lực. Xem [kết quả trên máy thử](WEB_TEST_REPORT.md). Các ví dụ bên dưới giữ chế độ thử có dữ liệu giả.

## Dịch vụ CPU riêng · #43

Ở chế độ `--worker-socket`, máy chủ web chỉ có quyền mở Unix socket của Neuro Studio. Chạy `neurostudio-broker` bằng tài khoản Linux riêng có quyền điều khiển Docker. Tài khoản web không được thuộc nhóm Docker, không được cấp Docker socket hay API Docker TCP. Không chạy dịch vụ này bằng root. Không chia sẻ ổ dữ liệu, cấu hình SMTP, khóa phiên hay studio.db với broker. Chỉ dùng một web server và một broker cho mỗi hàng đợi.

1. Cài cùng phiên bản wheel cho hai dịch vụ. Trên máy chạy broker, dựng image từ cùng mã nguồn bằng `bash packaging/worker/build.sh`. Tạo thư mục socket do tài khoản broker sở hữu, nhóm chung chỉ chứa dịch vụ web và broker, quyền `2750`. Broker tạo socket với quyền `0660`. Dùng thư mục riêng cho dữ liệu web.
2. Khởi động hai tiến trình độc lập. Thay đường dẫn bằng vị trí cài đặt và thư mục dữ liệu thực tế.

```bash
neurostudio-broker --socket /run/laila/worker.sock --image neurostudio-worker:cpu
```

```bash
neurostudio --no-browser --data-dir /srv/laila/data --worker-socket /run/laila/worker.sock
```

3. Với proxy HTTPS, đặt thêm `--trusted-origin https://studio.example.org` ở tiến trình web, giữ cổng nội bộ riêng. Kiểm tra `worker_service=true` và `worker_mode=docker-cpu` trong trạng thái hệ thống sau đăng nhập. Khi thay đổi image phải khởi động lại broker vì ID được cố định từ lúc khởi động.
4. Chạy lại bằng `NEUROSTUDIO_TEST_BROKER=/run/laila/worker.sock uv run --no-sync pytest -q tests/test_worker_broker.py tests/test_account_workspace.py` với dịch vụ thử nghiệm. Biến tương tự được hỗ trợ trong `tests/browser/web_journey.py`.

### Hợp đồng dịch vụ

- Máy chủ vẫn giữ SQLite, lịch sử, trạng thái hủy và SSE. Chỉ tác vụ CPU được phép mới được gửi. Dịch vụ truyền dữ liệu và kết quả qua stdin/stdout, không nhận tên image, lệnh, thư mục gắn ngoài hay tham số Docker từ web. Container không gắn bất kỳ thư mục host nào. Mỗi tác vụ dùng lại đúng ID lượt chạy, tạo mã dự án từ cấu hình đã kiểm tra trong image và chỉ đọc các tệp được phép.
- Container chạy bằng UID/GID 65532, tắt mạng và root chỉ đọc. Cấu hình yêu cầu tối đa 2 CPU, 2 GiB RAM và 128 PID. Thư mục làm việc trong RAM giới hạn 768 MiB và 2.048 inode. Mỗi tệp tối đa 256 MiB, tổng mỗi chiều 480 MiB. Mỗi tệp JSON tối đa 16 MiB. Tác vụ tối đa một giờ. Tắt mã Python, GPU, tải mô hình và bảo trì trong chế độ này.
- Chỉ xuất bản kết quả sau khi nhận đủ tệp, kiểm tra tên, kích thước, trạng thái thoát, định dạng, quyền sở hữu và mã băm dữ liệu CSV. Web không nạp pipeline joblib. Broker giám sát thời gian, kiểm tra nguyên nhân thoát và thu hồi container theo nhãn riêng kể cả sau khởi động lại. Không chuyển sang chạy trực tiếp khi mất dịch vụ. Khi một tác vụ lỗi, kiểm tra tình trạng dịch vụ rồi gửi tác vụ mới. Broker không tự chạy lại thao tác của người dùng.

## Chế độ tương thích cho nhóm tin cậy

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
