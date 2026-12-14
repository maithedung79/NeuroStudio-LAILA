# Kết quả kiểm thử web · 14/12/2026

## Dịch vụ riêng sau mốc 7731c5c

Kiểm tra trên Linux với Docker 29.9.2, trình điều khiển VFS, Debian Python 3.12 và image dựng lại bằng `bash packaging/worker/build.sh`. Chạy broker như [hướng dẫn](DOCKER_CPU.md), sau đó chạy các lệnh dưới đây.

```bash
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu NEUROSTUDIO_TEST_BROKER=/run/laila/worker.sock uv run --no-sync pytest -q
```

Đạt 143 bài, không bỏ qua bài nào, 110,59 giây. Có một cảnh báo Starlette/AnyIO. Lượt kiểm tra chức năng riêng qua socket chạy xong nhập CSV, phân tích dữ liệu, huấn luyện Iris, đánh giá holdout, dự đoán, kiểm tra chéo và xuất ZIP. Mỗi lượt mất khoảng 4–12 giây trên máy thử này. Có kiểm tra mất kết nối, hủy, từ chối chuyển sang chạy trực tiếp và xác nhận tài khoản thứ hai không tải được ZIP.

## Dung lượng theo tài khoản (#44)

Đã chạy lại lệnh ở trên với cả hai chế độ Docker, 150 bài đạt trong 121,31 giây. Có 7 bài mới về giao dịch SQLite đồng thời, nhập ZIP, đặt chỗ, hủy, dữ liệu liên quan bản sao và phiên bản cũ, bảo toàn tài khoản khác, xóa tệp bị hoãn và giới hạn kết quả trước khi nhận từ broker. `npm test --prefix apps/web` đạt 38 bài. `npm run build --prefix apps/web` thành công.

## Xác minh, khôi phục và đóng tài khoản (#45)

API sau `476d65b` đạt 94 bài tập trung. Bản web có 42 bài Node đạt. Chạy thử API với Nginx 1.26.3 qua HTTPS, SMTP STARTTLS và TLS trực tiếp. Tất cả chứng chỉ thử nghiệm chỉ áp dụng cho 127.0.0.1. Hộp thư trong bộ nhớ chỉ nhận địa chỉ example.org và không gửi ra bên ngoài. Không ghi liên kết vào log.

Trên wheel mới, Chromium kiểm tra đăng ký, xác minh, quên mật khẩu, nhập sai xác nhận, đăng nhập bằng mật khẩu mới và cookie bảo mật. Tạo và chạy Iris qua broker, nhân bản dự án, hủy và xác nhận dọn thùng rác, xóa lịch sử nhưng giữ bản sao, đổi email sau khi mở thư, kết thúc mọi phiên và đóng tài khoản. Một lỗi giao diện giữ trạng thái đăng ký sau xác minh làm mất nút quên mật khẩu đã được sửa. Chạy lại trọn luồng đạt, không có lỗi JavaScript hay HTTP 5xx. Có kiểm tra độ rộng 320, 390 và 1440 px.

```bash
NEUROSTUDIO_TEST_BROKER=/run/laila/worker.sock python3 tests/browser/account_lifecycle.py \
    --python /path/to/wheel/bin/python --nginx /usr/sbin/nginx \
    --chromium /usr/bin/chromium --screenshots /tmp/laila-screens
```

Cần Python chạy Playwright riêng với Python đã cài wheel, OpenSSL và Nginx. Có thể dùng `--smtp ssl` để kiểm tra biến thể SMTP TLS trực tiếp. [Đăng nhập](../assets/screenshots/accounts/login-email-desktop.png) · [Xác minh](../assets/screenshots/accounts/verification-mobile.png) · [Khôi phục](../assets/screenshots/accounts/reset-desktop.png) · [Tài khoản](../assets/screenshots/accounts/account-desktop.png) · [Dung lượng](../assets/screenshots/accounts/storage-mobile.png).

## Kết quả các đợt trước

Kết quả mới hơn cho #3 và #24–#30 nằm ở [bàn giao nhóm](TEAM_ISSUES.md#kết-quả-tích-hợp). Bảng bên dưới ghi lại lần kiểm tra trước đó.

Kiểm tra trên Linux x86-64, Python 3.12.14, Node.js 24.22.3, Playwright 1.62.0 và Chromium 156.0.8078.79. Backend ở `016ae97`, giao diện ở `fed75cf`. Kịch bản Chromium toàn bộ với Docker chạy ở `016ae97`. Sau đó đã chỉnh bố cục Quản lý tác vụ và kiểm tra riêng trên wheel mới. Các bài thử dùng tài khoản và dữ liệu giả. Máy kiểm thử dùng Docker Engine 29.9.2, Nginx 1.26.3 và chứng chỉ HTTPS tự ký chỉ trên loopback. Chưa thử GPU, Windows hay máy chủ Internet.

| Kiểm tra | Kết quả |
|---|---|
| Ruff và CLI | Đạt |
| pytest với SQLite tạm, tài khoản độc lập và worker CPU | 127 đạt, bỏ qua 1 bài hủy Docker khi chưa đặt biến môi trường |
| pytest với `NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu` | 128 đạt, 0 bỏ qua, 0 lỗi |
| Node với AuthClient, biểu mẫu và khởi tạo phiên | 38 đạt, 0 lỗi |
| TypeScript, Vite và wheel | Đạt. `index.html` và cả 6 tệp JS/CSS của máy chủ đã cài trùng từng byte với bản build |
| Chromium trên wheel | Đạt. Không có lỗi JavaScript chưa xử lý hoặc phản hồi HTTP 5xx |
| Màn hình | Luồng chính chạy ở 1440×900 và 390×844. Có kiểm tra bổ sung ở chiều rộng 320 và 768 px |

## Quản lý tác vụ trên thiết bị nhỏ

Trên wheel mới, máy chủ dùng SQLite tạm với worker tạm dừng để giữ nguyên hàng đợi. Ba lượt đầu được nhận, lượt thứ tư bị từ chối. Kiểm tra giao diện VI/EN, không có thanh thông báo che hàng đợi và nút hủy nằm trong khung nhìn 320 và 390 px. Hủy lần lượt ba tác vụ, kiểm tra số chỗ tăng, danh sách trống và bộ lọc tất cả.

## Kết quả bổ sung về máy chủ

- Thử 4 tài khoản với 24 yêu cầu qua 8 luồng, hàng đợi nhận 12 và trả 429 cho 12. Bộ lập lịch lấy đúng 3 vòng, mỗi tài khoản một lượt mỗi vòng. Bài này kiểm tra xếp lịch trong SQLite, không đo tốc độ huấn luyện.
- Kiểm tra cửa sổ giới hạn đăng nhập, đăng ký, đổi mật khẩu, phản hồi Retry-After và hết thời gian chờ. Kiểm tra giới hạn thân yêu cầu trên JSON và multipart khi không có kích thước khai báo, khai báo sai hoặc quá lớn.
- Kiểm thử Docker thật đã nhập CSV, phân tích cột, huấn luyện Iris, đánh giá holdout và xuất ZIP. Tài khoản thứ hai không đọc được tệp. Một bài riêng hủy container đang chạy, kiểm tra container biến mất và chỗ trong hàng đợi được trả lại.
- Nginx đã qua `nginx -t` với hai đường dẫn chứng chỉ thay bằng đường dẫn thử nghiệm. Kiểm tra đăng ký, cookie Secure/HttpOnly/SameSite, từ chối Origin khác và thiếu CSRF, huấn luyện Iris, nhận SSE, nhập CSV và đăng xuất qua HTTPS.
- Khi chạy nhiều bản dựng trên ổ 7,9 GB dùng Docker VFS, máy thử từng hết dung lượng. Sau khi dọn image thử cũ và cache build, đã kiểm tra lại. Ứng dụng kiểm tra đĩa trước khi xếp hàng và khi thực hiện xuất ZIP. Chưa kiểm tra hạn mức đĩa ở cấp hệ thống tệp.

## Kịch bản đã chạy

- Thử mất kết nối khi khởi động và khi đăng nhập, thử lại thành công. Chuyển VI/EN, đổi sáng/tối/tương phản cao, tải lại trang và chuyển tab đăng ký bằng bàn phím. Lỗi nhập liệu và lỗi API đưa tiêu điểm về trường cần sửa. Đăng ký 201, đăng nhập 200, sai thông tin 401, trùng tài khoản 409, dữ liệu quá dài 422.
- Trên cả máy tính và khung nhìn điện thoại, tạo Iris, đổi tên, mở mô hình, huấn luyện scikit-learn bằng worker thật, đánh giá holdout và tải gói Python. Kiểm tra tính toàn vẹn tệp ZIP và sự hiện diện của `model.py`, `train.py`, `evaluate.py`. Trả lời câu hỏi và lưu tiến độ học. Tìm tên tiếng Việt không dấu, nhân bản, chuyển vào thùng rác và khôi phục.
- Tải JSON phiên bản 1. Tab khác vừa lưu phiên bản 3, yêu cầu khôi phục với phiên bản 2 bị từ chối 409. Tải lại lịch sử rồi khôi phục thành phiên bản 4. Giữ bản nháp xung đột dưới dạng bản sao.
- Đổi tên hiển thị đồng bộ giữa hai tab. Tải ZIP tài khoản chứa 3 dự án và 1 bài học, nhập lại thành 3 dự án mới. Kiểm tra mật khẩu hiện tại và kết thúc các phiên sau đổi mật khẩu. Chuyển tài khoản ở một tab, cả hai tab đều rời dữ liệu cũ.
- Tải lại trang, dừng và khởi động lại launcher với cùng thư mục, xác nhận dự án, kết quả holdout và tiến độ còn nguyên. Kiểm tra phiên ngắn 4 giây tự hết hạn. Mở lại bằng `--local` và kiểm tra danh sách cục bộ độc lập.
- Kiểm thử backend còn kiểm tra chuyển đổi SQLite lặp lại và hoàn tác khi lỗi, dữ liệu NULL, 401/403/404/409, quyền xuất tệp, cookie và CSRF, nguồn HTTPS chính xác cùng thao tác bảo trì.

## Chạy lại

Từ thư mục gốc của repository, chuẩn bị môi trường theo [SETUP.md](SETUP.md). Chạy các lệnh sau.

```bash
uv sync --extra engine --extra dev --locked
npm ci --prefix apps/web --no-audit --no-fund
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
uv run --no-sync neurostudio --help
npm test --prefix apps/web
npm run build --prefix apps/web
uv build --wheel
```

Dùng một môi trường Python riêng để cài wheel. Ví dụ Linux dưới đây giữ Playwright bên ngoài môi trường sản phẩm. Trên Windows, thay `.venv-wheel/bin/python` bằng `.venv-wheel\Scripts\python.exe`.

```bash
uv venv .venv-wheel --python 3.12
uv export --locked --extra engine --no-dev --no-emit-project --no-hashes -o .venv-wheel/requirements.txt
uv pip install --python .venv-wheel/bin/python -r .venv-wheel/requirements.txt dist/neurostudio-0.0.1b1-py3-none-any.whl
uv run --no-project --with playwright==1.62.0 python -m playwright install chromium
uv run --no-project --with playwright==1.62.0 python tests/browser/web_journey.py --python .venv-wheel/bin/python --screenshots .venv-wheel/screenshots
```

Lần chạy trên máy kiểm thử dùng Chromium có sẵn với tùy chọn `--chromium /usr/bin/chromium`. Nếu môi trường đã có Playwright, gọi trực tiếp `python3 tests/browser/web_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium`. Kịch bản tự tạo máy chủ trên loopback với cổng trống, dữ liệu tạm và hai tài khoản mẫu. Không cần dùng tài khoản thật hoặc dịch vụ đang chạy.

Có hai cảnh báo từ thư viện phụ thuộc. Starlette sử dụng alias AnyIO đang bị loại bỏ dần và Vite bỏ qua chỉ thị `use client` của XYFlow. Cả hai bước đều hoàn tất. Chưa kiểm thử trên điện thoại vật lý, Safari, GPU, dịch vụ công khai hay máy chủ proxy thực tế. Máy chủ vẫn dùng chung hàng đợi và môi trường thực thi. Xem [phạm vi dùng thử riêng](WEB_ACCOUNTS.md).

Kiểm tra riêng Quản lý tác vụ trên wheel đã cài với Chromium hệ thống.

```bash
python3 tests/browser/queue_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium --screenshots .venv-wheel/screenshots
```

## Chạy thêm chế độ Docker trên Linux

Dùng tài khoản không phải root với Docker cục bộ và Python 3.12 có pip. Làm theo [hướng dẫn worker](DOCKER_CPU.md). Để tránh chồng các bản dựng trên máy ít đĩa, chạy lần lượt.

```bash
bash packaging/worker/build.sh
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu uv run --no-sync pytest -q
NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu python3 tests/browser/web_journey.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium
```

## Ảnh từ bản wheel

| Máy tính | Điện thoại |
|---|---|
| [Hàng đợi VI](../assets/screenshots/accounts/queue-desktop.png) | [Hàng đợi EN](../assets/screenshots/accounts/queue-mobile.png) |
| [Đăng nhập](../assets/screenshots/accounts/login-desktop.png) | [Đăng ký](../assets/screenshots/accounts/register-mobile.png) |
| [Dự án gần đây](../assets/screenshots/accounts/projects-desktop.png) | [Tài khoản](../assets/screenshots/accounts/account-mobile.png) |
| [Lịch sử phiên bản](../assets/screenshots/accounts/versions-desktop.png) | [Huấn luyện](../assets/screenshots/accounts/training-mobile.png) |
| [Đánh giá](../assets/screenshots/accounts/evaluation-desktop.png) | [Bài học](../assets/screenshots/accounts/learning-mobile.png) |

![Đăng nhập trên máy tính](../assets/screenshots/accounts/login-desktop.png)
