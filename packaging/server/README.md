# LAILA Server · Linux x86-64

Gói dành cho người quản trị máy chủ. Người dùng truy cập bằng trình duyệt và
đăng nhập tài khoản; dữ liệu và tác vụ huấn luyện nằm trên máy chủ. Người dùng
không cần cài LAILA Client để truy cập Server.

## Cài và chạy demo riêng

Cần Linux x86-64, Python **3.12** với `venv`/`pip`, và Internet để cài thư viện
lần đầu. Gói có wheel ứng dụng, giao diện web đã dựng và danh sách phụ thuộc
khóa phiên bản/kèm SHA-256. Không cần Git hoặc Node.js trên máy cài.

Giải nén vào thư mục mới có quyền ghi, sau đó:

```sh
bash install.sh
bash start-server.sh
```

Mở **http://127.0.0.1:8766/** trên cùng máy, đăng ký tài khoản demo và nhập CSV.
CPU tabular/Iris được cài sẵn. Không có tài khoản/mật khẩu mặc định. Trình
khởi động không tự mở trình duyệt, không cài dịch vụ hệ thống, không đổi firewall
và chỉ nghe trên loopback. Đóng tab không dừng huấn luyện; Ctrl+C ở terminal
dừng ứng dụng. Đây là demo subprocess cho người tham gia tin cậy.

Nếu máy chủ ở xa, giữ địa chỉ loopback và dùng SSH tunnel từ máy cá nhân:

```sh
ssh -N -L 8872:127.0.0.1:8766 user@your-private-server
```

Sau đó mở http://localhost:8872/ ở máy cá nhân. Không cần mở cổng ứng dụng.

Dữ liệu mặc định nằm ở `$XDG_DATA_HOME/NeuroStudio/server`, hoặc
`~/.local/share/NeuroStudio/server` khi chưa đặt XDG_DATA_HOME. Có thể chọn
thư mục riêng bằng `bash start-server.sh --data-dir /path/to/server-data`.
`NEUROSTUDIO_DATA` thay thế thư mục cơ sở. Không dùng chung thư mục với Client.

Gói phát hành có thư mục `wheelhouse/` có thể cài bằng `bash install.sh --offline`.
Python 3.12 vẫn là điều kiện tiên quyết; gói Server không mang Python Windows.
Kiểm tra tệp bằng `python3.12 install.py --verify-only`.

## Triển khai dịch vụ Linux

Đọc [hướng dẫn production](docs/PRODUCTION.md) trước. Gói kèm cấu hình systemd,
Nginx riêng, SMTP và broker Docker CPU. Không chạy demo subprocess để phục vụ
người dùng không tin cậy. Bản Server này chưa đóng gói GPU/PyTorch.

1. Giải nén vào `/opt/laila` và cài để tạo `/opt/laila/venv`. Dựng worker bằng
   `bash build-worker.sh` với quyền Docker đã được quản trị viên cấp; ghi lại
   image ID. Lệnh này cần Internet để lấy wheel Linux và image nền nếu chưa có.
2. Làm theo `docs/PRODUCTION.md` để chuẩn bị hai danh tính web/broker tách biệt,
   thư mục dữ liệu, HTTPS riêng, SMTP và socket broker. Các unit mẫu dùng
   `/opt/laila/venv` và port **8765** cho upstream production; port **8766** ở trên
   chỉ là mặc định của trình khởi động demo. Đối chiếu đường dẫn trước khi dùng.
3. Kiểm tra cấu hình và readiness trước khi cho người dùng truy cập. Bộ cài
   không tự thực hiện các thay đổi dịch vụ, quyền tài khoản hoặc mạng này.

## Nâng cấp

Dừng ứng dụng và broker, sao lưu dữ liệu bằng công cụ maintenance theo tài liệu.
Giải nén bản mới vào thư mục khác và cài môi trường mới; không ghi đè `venv`
hoặc dùng lại môi trường của bản cũ. Chỉ mở bản sao dữ liệu để kiểm thử nâng cấp.
Giữ cặp ứng dụng/dữ liệu cũ để quay lui. Tệp tải xuống không chứa database,
phiên đăng nhập, khóa bí mật hoặc dữ liệu huấn luyện của người dùng.
