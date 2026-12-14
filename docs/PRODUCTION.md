# Vận hành LAILA trên một máy Linux

Đây là cấu hình tham chiếu cho [#46](https://github.com/maithedung79/NeuroStudio-LAILA/issues/46). Các phép thử dùng dữ liệu giả, Nginx trên loopback và SMTP thử. Chưa phát hành lên Internet. Đọc [kết quả thực tế](WEB_TEST_REPORT.md), [hướng dẫn tài khoản](WEB_ACCOUNTS.md) và [dịch vụ CPU](DOCKER_CPU.md).

## Kiến trúc

```text
Trình duyệt ── HTTPS ── Nginx ── 127.0.0.1:8765 ── neurostudio --production
                                                         ├── SQLite + tệp riêng
                                                         ├── SMTP TLS
                                                         └── /run/laila-worker/worker.sock
                                                                      │
                                                            neurostudio-broker
                                                                      │
                                                           Docker CPU không mạng
```

Một tiến trình web quản lý một kho và một hàng đợi. Một broker phục vụ một web. Giữ SQLite trên ổ cục bộ có khóa tệp. Không tăng số worker Uvicorn hay ghép nhiều máy vào cùng thư mục. Cấu hình này chỉ hỗ trợ tác vụ bảng đã duyệt. Ảnh, âm thanh, NLP, mã tùy biến và GPU cần môi trường phù hợp khác. Giữ `neurostudio --local` trên loopback cho dữ liệu cũ chưa có chủ.

## Chuẩn bị bản cài

Trên máy dựng dùng Python 3.12, uv và Node theo CI. Chạy từ đầu nhánh tích hợp đã duyệt. Tạo môi trường mới cho từng phiên bản vì các wheel hiện có thể cùng số phiên bản. Kiểm tra SHA-256 của wheel và ghi lại ID image để quay lại đúng cặp đã kiểm thử.

```sh
npm ci --prefix apps/web --no-audit --no-fund
npm run build --prefix apps/web
uv build --wheel
uv export --locked --no-dev --no-emit-project -o web-requirements.txt
sha256sum dist/neurostudio-*.whl
bash packaging/worker/build.sh
docker image inspect --format='{{.Id}}' neurostudio-worker:cpu
```

Trên máy được phép thử, đặt wheel, tệp phụ thuộc và image đã kiểm tra vào nơi dành cho bản phát hành. Các ví dụ systemd dùng `/opt/laila/venv`. Nên liên kết đường dẫn này tới môi trường đã kiểm tra của phiên bản cụ thể trong lúc dừng dịch vụ.

```sh
uv venv --python 3.12 /opt/laila/venv
uv pip install --python /opt/laila/venv/bin/python --require-hashes -r web-requirements.txt
uv pip install --python /opt/laila/venv/bin/python --no-deps dist/neurostudio-*.whl
uv pip check --python /opt/laila/venv/bin/python
```

Web chỉ cần các phụ thuộc cơ sở. Image riêng mang theo thư viện học máy. Dùng tài khoản dựng được ủy quyền để tạo image. Tránh cấp quyền Docker cho tài khoản web.

## Danh tính và cấu hình dịch vụ

| Thành phần | Quyền cần có | Mẫu |
|---|---|---|
| Nginx | Đọc chứng chỉ và khóa máy chủ. Chuyển tiếp tới web loopback | [nginx-private.conf](nginx-private.conf) |
| `laila-web` | Nhóm chính `laila-web`, nhóm phụ `laila-workers`. Sở hữu `/var/lib/neurostudio` chế độ 0700. Không thuộc nhóm docker | [neurostudio-web.service](deploy/neurostudio-web.service) |
| `laila-broker` | Nhóm chính `laila-workers`, có quyền Docker. Tạo `/run/laila-worker` chế độ 0750, socket 0660. Không cần dữ liệu hoặc thư SMTP | [neurostudio-broker.service](deploy/neurostudio-broker.service) |

- Tạo hai người dùng hệ thống riêng, không đăng nhập tương tác. Tệp chương trình và các unit do quản trị viên sở hữu. Kiểm soát quyền nhóm Docker như quyền quản trị máy. Kiểm tra đường dẫn Docker, nhóm và socket trên máy đích.
- Mẫu dùng systemd có `LoadCredential` và Docker cgroup v2. Chép [web.conf.example](deploy/web.conf.example) thành `/etc/neurostudio/web.conf`, thay tên miền, cổng và nhà cung cấp thư. Dùng đường dẫn tệp mật khẩu `/etc/neurostudio/smtp-password` chỉ quản trị viên đọc, chế độ 0600. systemd cấp bản riêng lúc chạy. Với relay tin cậy không có mật khẩu, bỏ cả `NEUROSTUDIO_SMTP_USER`, `LoadCredential` và dòng `Environment` cấp tệp. TLS luôn bắt buộc. Xem [cấu hình email](WEB_ACCOUNTS.md#email-và-khôi-phục).
- Dùng đúng nguồn HTTPS gồm tên miền và cổng ngoài nếu khác 443. Không thêm đường dẫn. Đặt cấu hình Nginx trong `http {}`, thay tên miền, chứng chỉ và đường dẫn khóa. Mặc định chỉ nghe `127.0.0.1:8443`. Giữ web ở `127.0.0.1:8765`. Chỉ đổi địa chỉ lắng nghe Nginx khi đã xác nhận máy, quyền triển khai, tường lửa và DNS. Nginx thay tiêu đề chuyển tiếp, tắt ghi URL và giới hạn tải lên. Tách log vận hành với quyền hạn chế.
- Kiểm tra `nginx -t` và `systemd-analyze verify /etc/systemd/system/neurostudio-{web,broker}.service` trước khi chạy dịch vụ trên máy đích. Khởi động broker trước, sau đó web và proxy. Dừng theo thứ tự ngược lại để bảo trì. Đừng hạ mức bảo vệ nếu có lỗi.
- `--production` yêu cầu Linux, người dùng thường, loopback, nguồn HTTPS, SMTP và socket broker tuyệt đối ngoài kho dữ liệu. Chế độ này từ chối quyền Docker trực tiếp thường gặp. Kiểm tra quyền ở hệ điều hành vẫn bắt buộc.
- `--require-limits` trong unit broker chạy một container trống để kiểm tra cgroup v2, sau đó mỗi container tự xác nhận trước khi đọc dữ liệu. Yêu cầu tối đa 2 CPU, 2 GiB RAM, 128 tiến trình và không swap. Nếu kiểm tra thất bại, cấu hình bộ điều khiển cgroup v2, kiểm tra image rồi chạy lại. Docker chỉ nhận cờ chưa đủ để chứng minh giới hạn. Không bỏ cờ này trên máy phục vụ người dùng.

## Theo dõi và xử lý

Gọi từ cùng máy qua HTTPS với tên và chứng chỉ khớp. Không đưa thông tin đăng nhập vào probe.

```sh
curl --fail --silent --show-error --max-time 5 https://studio.example.org:8443/health/live
curl --fail --silent --show-error --max-time 5 https://studio.example.org:8443/health/ready
```

- `live` phản ánh khả năng trả lời HTTP của web. `ready` kiểm tra luồng điều phối, giao diện đã đóng gói, phiên bản SQLite, quyền ghi, đĩa trống ít nhất 250 MiB và broker. Broker kiểm tra image bằng Docker tối đa mỗi 5 giây. Đáp ứng 200 hoặc 503, không lộ người dùng hay đường dẫn. Proxy giới hạn probe trên loopback. Kiểm tra riêng việc gửi/nhận thư bằng hộp thư thử đã được phép.
- Nếu broker mất, người dùng vẫn có thể xem và lưu dự án. Yêu cầu tính toán mới nhận 503 `WORKER_UNAVAILABLE` với `Retry-After: 10`. Tác vụ đang xếp hàng chờ kết nối lại. Kiểm tra trạng thái tác vụ đang chạy trước khi gửi lại. Không tự chuyển sang chạy trên web. Tránh khởi động lại web liên tục chỉ vì lỗi dịch vụ phụ thuộc.
- Theo dõi thời gian chờ hàng đợi, lỗi 5xx, 413, 429, dung lượng đĩa, inode, RAM, CPU, số lần dừng do thiếu tài nguyên và tuổi bản sao lưu. Chừa đĩa cho SQLite WAL, tải tạm, kết quả, ZIP và phục hồi. Hạn mức từng tài khoản không thay cho giới hạn tổng của ổ đĩa.
