# LAILA Client và LAILA Server

Hai gói dùng chung lõi ứng dụng, có trình khởi động và nơi lưu dữ liệu riêng.
Trình duyệt truy cập Server không cần cài gói Client.

| Gói | Dành cho | Tài khoản | Khởi động |
|---|---|---|---|
| `LAILA-Client-windows-x64-<build>.zip` | Người dùng Windows x64, huấn luyện trên máy cá nhân | Không cần | Giải nén toàn bộ, mở `Start LAILA Client.cmd` |
| `LAILA-Client-linux-x64-<build>.zip` | Người dùng Linux x64, huấn luyện trên máy cá nhân | Không cần | Giải nén toàn bộ, chạy `bash "Start LAILA Client.sh"` |
| `LAILA-Server-linux-x64-<build>.zip` | Quản trị viên Linux x64, huấn luyện trên server | Có | Python 3.12 với venv/pip; `bash install.sh`, `bash start-server.sh` |

Client mang sẵn Python, uv, giao diện web và wheel CPU cho CSV/Iris; có thể cài
lần đầu khi ngoại tuyến. Server mang wheel ứng dụng và khóa phụ thuộc, cần
Internet khi cài lần đầu trừ khi có `wheelhouse/` và dùng `install.sh --offline`.
Không cần Node.js/Git trên máy cài. Cả hai chưa đóng gói GPU/PyTorch, UMAP,
trọng số bên ngoài hoặc dữ liệu người dùng.

Client Linux và Server Linux dành cho hệ thống glibc x64 (ví dụ Ubuntu 22.04+
hoặc Debian 12+); không phải gói Alpine/musl. Client mở giao diện bằng trình
duyệt trên desktop Linux. Server chỉ phát hành gói Linux; không có bộ cài
Server Windows.

Client vẫn hỗ trợ cài thêm môi trường PyTorch trong trang **Môi trường**.
Chọn tự động để bộ cài đề xuất CUDA phù hợp khi phát hiện NVIDIA/driver, hoặc
PyTorch CPU khi không có GPU tương thích. Việc cài thêm cần mạng và dung lượng
riêng; ZIP nhỏ mặc định không chứa các thư viện này. Với mô hình PyTorch, để
thiết bị huấn luyện ở **Auto**: ứng dụng thử GPU CUDA và dùng CPU nếu bước kiểm
tra GPU không thành công. Lựa chọn môi trường được lưu qua lần khởi động sau.
Các mô hình scikit-learn vẫn chạy CPU. GPU Intel/AMD không được tự coi là CUDA;
hết VRAM khi đang train có thể yêu cầu giảm batch size hoặc chọn CPU.

## Demo riêng

- Client tự mở trình duyệt ở `http://127.0.0.1:8765/`.
- Server không tự mở trình duyệt, nghe `127.0.0.1:8766`.
- Khi demo cả hai trên cùng trình duyệt, mở Server bằng `http://localhost:8766/`
  để cookie không dùng chung hostname.
- Dữ liệu tách thành `NeuroStudio/client` và `NeuroStudio/server` dưới
  LOCALAPPDATA hoặc XDG_DATA_HOME (mặc định Linux: `~/.local/share`).
  `NEUROSTUDIO_DATA` thay thế thư mục cơ sở; `--data-dir PATH` chọn kho cụ thể.
  Kho cũ không được tự chuyển sang kho mới. Không dùng chung kho giữa hai bản.
- Ctrl+C ở terminal dừng ứng dụng và worker; đóng tab vẫn tiếp tục train.

Gói Server có README, tài liệu production, cấu hình systemd/Nginx và script
dựng Docker CPU worker. Demo subprocess chỉ dành cho người tham gia tin cậy.
Triển khai dịch vụ cần broker, HTTPS và SMTP theo tài liệu; bộ cài không tự đổi
tài khoản hệ thống, firewall, DNS hay mở cổng public. Người dùng ở máy khác có
thể dùng SSH tunnel theo README của Server.

## Dựng gói

Dùng Python 3.12 và uv theo [SETUP.md](SETUP.md). Giao diện đã dựng được theo
dõi trong Git và được CI kiểm tra; dựng lại trước nếu sửa giao diện.

```sh
uv sync --extra engine --extra dev --locked
uv build --wheel
uv run --no-sync python scripts/build_distributions.py client
uv run --no-sync python scripts/build_distributions.py server --wheel dist/neurostudio-0.0.1b1-py3-none-any.whl
```

Dựng Client trên hệ điều hành/kiến trúc đích. Server ZIP có thể dựng trên Windows
nhưng chỉ cài trên Linux x64. Để mang cả wheel phụ thuộc Linux, dựng trên Linux
x64/Python 3.12:

```sh
uv run --no-sync --with pip==25.1.1 python scripts/build_distributions.py server --wheel dist/neurostudio-0.0.1b1-py3-none-any.whl --wheelhouse
```

Kết quả nằm ở `dist/distributions/`. Mỗi ZIP có tệp `.zip.sha256` và manifest
ghi Build ID, loại gói, danh sách tệp. Server từ chối wheel không khớp nguồn.
Bộ dựng không ghi đè ZIP: chọn `--output-dir` mới để dựng lại cùng Build ID.
Không đóng gói workspace, database, phiên đăng nhập hoặc khóa bí mật.

Workflow **Client and Server packages** dựng Client riêng trên Windows/Linux
và Server trên Linux, kiểm thử và lưu ba ZIP/checksum thành
artifact để tải và đánh giá. Workflow không tạo GitHub Release, merge PR hoặc
triển khai lên máy chủ.

## Nâng cấp và kiểm thử

Giải nén bản mới vào thư mục mới; không chép môi trường `.venv`/`venv` đã khởi tạo
sang máy/thư mục khác. Sao lưu trước, kiểm thử bản sao và giữ cặp ứng dụng/kho cũ
để quay lui. Đọc [hướng dẫn production](PRODUCTION.md) khi nâng cấp Server.

Kiểm tra Client bằng `tests/ops/local_launch.py --bundle <zip> --sha256 <sha>`:
cài sạch, train Iris/CSV thực, khởi động lại ngoại tuyến và đối chiếu kết quả.
Kiểm tra Server sau cài bằng `tests/ops/server_distribution.py <thư-mục>`:
tài khoản, nhập CSV, train, test riêng, dự đoán và Build ID. Các bài này chỉ
nghe loopback và dùng dữ liệu giả trong thư mục tạm.
