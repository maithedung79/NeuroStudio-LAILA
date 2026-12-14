# Bàn giao Neuro Studio · 14/12/2026

**Tiếp tục ở nhánh [`feat/38-codex-account-workspace`](https://github.com/maithedung79/NeuroStudio-LAILA/tree/feat/38-codex-account-workspace).** Nhánh tích hợp dựa trên `d3691a6` của [PR #40](https://github.com/maithedung79/NeuroStudio-LAILA/pull/40), có cùng lịch sử với `main` tại `a4f4b05`. Mã của PR #40 đã có trong lịch sử nhánh. Không cần chép lại hoặc sửa nhánh của người khác.

## Cập nhật sau 9bb16f2

Đã thêm 3 chỗ cho mỗi tài khoản, kiểm tra nguyên tử trong SQLite, luân phiên lượt giữa tài khoản và hiển thị số chỗ trong Quản lý tác vụ. Xem [hướng dẫn](WEB_ACCOUNTS.md#quản-lý-tác-vụ) và `tests/test_account_workspace.py`. Không thay đổi dữ liệu cũ. Tác vụ vượt hạn mức từ phiên trước vẫn chạy đến hết. Đây là giới hạn hàng đợi, chưa phải giới hạn thời gian CPU hay dung lượng ổ đĩa.

Đã giới hạn đăng ký, đăng nhập, đổi mật khẩu và thêm phản hồi 429 song ngữ. Kiểm tra IP proxy theo WEB_ACCOUNTS.md. Chạy `uv run --no-sync pytest -q tests/test_auth_throttle.py` để kiểm tra.

Worker CPU Docker tùy chọn cho tài khoản trên Linux. Xem [cách dựng và chạy](DOCKER_CPU.md). Mã chính ở `docker_worker.py`, `supervisor.py`, `worker.py` và `packaging/worker/`. Thử nghiệm với dữ liệu bảng và tài khoản giả. Chưa có môi trường public. Không mở trực tiếp cổng dịch vụ cho Internet.

Bộ lọc `body_limit.py` giới hạn kích thước theo luồng, kể cả khi không có Content-Length. Kiểm thử ở `tests/test_body_limit.py`. Xác thực trước khi phân tích multipart. Xem [giới hạn yêu cầu](API.md#kích-thước-yêu-cầu).

## Nhận việc trong phiên mới

Với thư mục mới, chạy các lệnh sau.

```bash
git clone --branch feat/38-codex-account-workspace https://github.com/maithedung79/NeuroStudio-LAILA.git
cd NeuroStudio-LAILA
git log -5 --oneline
uv sync --locked --extra engine --extra dev
npm ci --prefix apps/web --no-audit --no-fund
uv run --no-sync neurostudio --data-dir ./.tmp-workspace
```

Nếu đã có repository, kiểm tra `git status` trước, chạy `git fetch origin`, chuyển sang nhánh tích hợp và dùng `git pull --ff-only` khi cây làm việc sạch. Không ghi đè thay đổi của phiên trước. Khi máy chủ chạy, mở URL launcher in ra, đăng ký tài khoản thử nghiệm và chọn mẫu Iris. Dừng launcher bằng Ctrl+C.

## Đã hoàn thành trên nhánh

| Mốc có thể kiểm tra | Nội dung | Điểm vào mã nguồn |
|---|---|---|
| `25ef50b` · [#38](https://github.com/maithedung79/NeuroStudio-LAILA/issues/38) | SQLite, phân quyền theo chủ sở hữu, khởi động tài khoản, tương thích dữ liệu cũ, hàng đợi và tệp kết quả | `src/neurostudio/launcher.py`, `api.py`, `storage.py`, `supervisor.py`, `auth/`, `project_routes.py`, `account_data.py` |
| `a06470e` · [#39](https://github.com/maithedung79/NeuroStudio-LAILA/issues/39) và [#41](https://github.com/maithedung79/NeuroStudio-LAILA/issues/41) | Đăng nhập, hồ sơ, đổi mật khẩu, đồng bộ tab, VI/EN, giao diện di động, tìm kiếm, bản sao, lịch sử, khôi phục, ZIP | `apps/web/src/main.tsx` → `auth/bootstrap/SessionGate.tsx` → `Workspace.tsx`. Xem thêm `WorkspaceNav.tsx`, `auth/AccountSettings.tsx` và `projects/ProjectLibrary.tsx` |
| `61cbd9d` | Bản web đóng gói và quy trình Chromium từ đăng ký tới huấn luyện, tải tệp và khởi động lại | `src/neurostudio/static/`, `tests/browser/web_journey.py` |

Các mốc trên là commit đầu tiên cho từng phần. Luôn lấy HEAD của nhánh để nhận các cập nhật mới nhất. Chi tiết có trong [hướng dẫn sử dụng và nâng cấp](WEB_ACCOUNTS.md), [API](API.md) và [báo cáo kiểm thử](WEB_TEST_REPORT.md).

## Việc cần làm khi tiếp nhận

1. Xem trạng thái pull request, CI trên Ubuntu và Windows cùng góp ý review. Kiểm tra thay đổi mới trên `main` và PR #40 trước khi đồng bộ. Chủ repository quyết định việc hợp nhất theo [CONTRIBUTING.md](CONTRIBUTING.md).
2. Nếu sửa giao diện, chạy `npm test --prefix apps/web` và `npm run build --prefix apps/web`. Kiểm tra thay đổi trong `src/neurostudio/static/` vì wheel phục vụ trực tiếp các tệp này. Nếu sửa API, chạy `uv run --no-sync ruff check src tests` và `uv run --no-sync pytest -q`. Chạy lại kịch bản Chromium trên wheel mới trước khi phát hành.
3. Dùng dữ liệu thử nghiệm. Trước khi nâng cấp thư mục thật, sao lưu toàn bộ khi đã dừng launcher. Chế độ tài khoản là mặc định. Dữ liệu cũ có `owner_id = NULL` chỉ mở bằng `--local`. Không gán dữ liệu cũ cho người đăng ký đầu tiên.
4. Phạm vi được kiểm tra là CPU và nhóm dùng thử riêng. Nếu cần triển khai công khai, xem [kế hoạch](MASTERPLAN.md) và [đề xuất cách ly worker](DOCKER_WORKER_RFC.md) trước. Không bật mã Python tùy chỉnh hoặc bảo trì máy cho tài khoản web.

## Nội dung có thể gửi cho phiên tiếp theo

> Tiếp tục dự án maithedung79/NeuroStudio-LAILA từ HEAD của nhánh `feat/38-codex-account-workspace`. Đọc `docs/HANDOFF.md` và `docs/WEB_TEST_REPORT.md`, kiểm tra PR và CI mới nhất, xử lý việc còn lại của #38, #39, #41. Giữ dữ liệu cũ và các thay đổi đã có. Không tự hợp nhất vào main.
