# Khôi phục: giữ nguyên đường dẫn khi dán vào shell · #199

Nhánh `fix/199-codex-restore-shell-path`, dựa trên main `3d8d591`. Mã sản phẩm ở `39d466e`; commit sau chỉ chỉnh phát hiện shell trong test và tài liệu. Chưa merge hay đóng issue.

Trước đây giao diện đưa `--data-dir "/path/Kho $$"`, nên Bash thay `$$` bằng PID. Sau sửa, giao diện hiển thị riêng đường dẫn nguyên văn, tham số Bash và tham số PowerShell cho cả kho đã khôi phục lẫn kho cũ. Bash dùng chuỗi literal với cách ghép dấu nháy đơn; PowerShell nhân đôi cả dấu nháy đơn thẳng và cong. Không dùng tham số PowerShell cho Command Prompt.

## Kiểm tra đã chạy

Linux x86-64, Python 3.12.14, Chromium 156.0.8078.79, Bash và PowerShell 7.5.4 trên Linux. Dùng kho tạm và dữ liệu giả.

- `npm test`: **96 đạt, không skip**, gồm hai shell thật nhận đúng hai đối số `--data-dir` và đường dẫn. Các tên có `$$`, `$&`, khoảng trắng, tiếng Việt, nháy đơn/thẳng/cong, nháy kép, xuống dòng, cú pháp mở rộng biến/lệnh và đường dẫn Windows. Cùng bộ thử từ chối formatter dấu nháy kép cũ. Ca PowerShell đã bắt lỗi với nháy cong trước khi bổ sung escaping.
- TypeScript/Vite, Ruff toàn bộ, `git diff --check`: đạt. Static đã dựng lại và wheel chứa đúng từng byte của static mới.
- Backend liên quan restore/backup: **36 đạt**, một cảnh báo thư viện, không skip.
- `local_review_reports.py --section restore`: **4/4 hành trình Chromium đạt** với `Kho $&`, `Kho $$`, `Kho tiếng Việt`, `Kho 'cũ'`. Cả bốn giữ ca mất phản hồi xác nhận rồi reload, một job restore, đúng đường dẫn, đủ revision/lượt chạy/bài học và huấn luyện lại. Bài thử lấy chính chuỗi trên giao diện rồi cho Bash và PowerShell thật phân tích. Lượt trước cũng đã kiểm tra trang không reload với `$&` và tiếng Việt.
- Layout ở 1440 và 320 px: không tràn ngang, không lỗi JavaScript. Ảnh dưới dùng trạng thái hoàn tất mô phỏng với đường dẫn mẫu để kiểm tra bố cục; bằng chứng restore thật là bốn hành trình trên.

![Tham số Bash và PowerShell trên desktop](../assets/screenshots/restore/shell-arguments-desktop.png)

![Tham số Bash và PowerShell ở 320 px](../assets/screenshots/restore/shell-arguments-mobile.png)

## Chạy lại

```bash
npm test --prefix apps/web
npm run build --prefix apps/web
uv run --no-sync pytest -q tests/test_restore_files.py tests/test_restore_operations.py tests/test_backup_prune.py tests/test_local3_install_and_backup.py
python tests/browser/local_review_reports.py --python /absolute/path/to/app/python --section restore --chromium /path/to/chromium
```

Python chạy script browser cần Playwright. Thêm thư mục PowerShell 7 vào PATH nếu muốn chạy cả hai shell trên Linux. Test bắt buộc Bash trên Linux và PowerShell trên Windows; shell thứ hai được bỏ qua nếu không cài. Đợt local này đã cài cả hai, không có skip trong 96 test Node. Chưa dùng kết quả Linux để nghiệm thu Windows hoặc thiết bị thật. Giữ các điều kiện nghiệm thu #56/#66/#67/#68/#110 riêng.
