# Kết quả kiểm thử web · 14/12/2026

Kiểm tra trên Linux x86-64, Python 3.12.14, Node.js 24.22.3, Playwright 1.62.0 và Chromium 156.0.8078.79. Mã ứng dụng và giao diện đóng gói ở `61cbd9d`. Bài kiểm tra quyền sử dụng router thử nghiệm riêng đã được sửa ở `dfedcf1` để nhận đúng dependency giả lập. Sau đó toàn bộ bộ kiểm thử được chạy lại.

| Kiểm tra | Kết quả |
|---|---|
| Ruff và CLI | Đạt |
| pytest với SQLite tạm, tài khoản độc lập và worker CPU | 97 đạt, 0 lỗi |
| Node với AuthClient, biểu mẫu và khởi tạo phiên | 38 đạt, 0 lỗi |
| TypeScript, Vite và wheel | Đạt. `index.html` và cả 6 tệp JS/CSS của máy chủ đã cài trùng từng byte với bản build |
| Chromium trên wheel | Đạt. Không có lỗi JavaScript chưa xử lý hoặc phản hồi HTTP 5xx |
| Màn hình | Luồng chính chạy ở 1440×900 và 390×844. Có kiểm tra bổ sung ở chiều rộng 320 và 768 px |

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

## Ảnh từ bản wheel

| Máy tính | Điện thoại |
|---|---|
| [Đăng nhập](../assets/screenshots/accounts/login-desktop.png) | [Đăng ký](../assets/screenshots/accounts/register-mobile.png) |
| [Dự án gần đây](../assets/screenshots/accounts/projects-desktop.png) | [Tài khoản](../assets/screenshots/accounts/account-mobile.png) |
| [Lịch sử phiên bản](../assets/screenshots/accounts/versions-desktop.png) | [Huấn luyện](../assets/screenshots/accounts/training-mobile.png) |
| [Đánh giá](../assets/screenshots/accounts/evaluation-desktop.png) | [Bài học](../assets/screenshots/accounts/learning-mobile.png) |

![Đăng nhập trên máy tính](../assets/screenshots/accounts/login-desktop.png)
