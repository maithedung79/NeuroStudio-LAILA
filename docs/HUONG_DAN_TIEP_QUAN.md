# Hướng dẫn tiếp quản LAILA Neuro Studio

## Bắt đầu trong một phút

1. Mở [nhánh token](https://github.com/maithedung79/NeuroStudio-LAILA/tree/token). Sao chép khối trong [NEXT_AGENT_PROMPT.md](NEXT_AGENT_PROMPT.md) vào phiên mới có kết nối GitHub.
2. Đọc [tiến độ gần nhất](HANDOFF.md) và [bảng đối chiếu công việc nhóm](TEAM_ISSUES.md). So sánh SHA của [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42) và hai nhánh. Một số issue vẫn mở để chủ dự án duyệt dù mã đã có trên nhánh.
3. Xem [kiểm thử](WEB_TEST_REPORT.md) để phân biệt phần đã chạy thực tế với phần cần máy chủ đích. Nếu phiên trước dừng giữa chừng, kiểm tra CI của SHA mới nhất trước khi tiếp tục.

## Lấy mã nguồn

Lần đầu trong thư mục mới, dùng Git đã kết nối với đúng tài khoản có quyền đọc kho.

```bash
git clone --branch feat/38-codex-account-workspace https://github.com/maithedung79/NeuroStudio-LAILA.git
cd NeuroStudio-LAILA
```

Nếu đã có thư mục dự án, kiểm tra trước khi đổi nhánh hoặc đồng bộ.

```bash
git status -sb
git worktree list
git fetch origin
git log -6 --oneline --decorate
git rev-list --left-right --count HEAD...origin/feat/38-codex-account-workspace
git rev-list --left-right --count origin/token...origin/feat/38-codex-account-workspace
git log --oneline origin/main..origin/feat/38-codex-account-workspace
```

Hai số của `rev-list` là số commit chỉ có ở bên trái và chỉ có ở bên phải. Khi thư mục sạch, đang ở nhánh tích hợp và chỉ thiếu commit mới, dùng `git merge --ff-only origin/feat/38-codex-account-workspace`. Khi hai phía đều có commit riêng, đọc diff, bảo toàn các thay đổi từng bên và kiểm tra lại sau khi tích hợp. Không dùng reset để bỏ công việc đang có. Nếu #42 đã được gộp, đối chiếu lịch sử trên main và PR mới trước khi chọn nhánh tiếp theo.

## Mở website trên máy cá nhân

Dùng Python 3.12, uv và Node.js 22 trở lên. Lệnh dưới dành cho bash trên Linux hoặc macOS. Trên Windows dùng lệnh tương đương trong PowerShell và thư mục dữ liệu mới của riêng bạn.

```bash
uv sync --locked --extra engine --extra dev
npm ci --prefix apps/web --no-audit --no-fund
npm run build --prefix apps/web
DATA=$(mktemp -d)
uv run --no-sync neurostudio --no-browser --data-dir "$DATA"
```

Mở địa chỉ in ra, mặc định `http://127.0.0.1:8765`. Đăng ký tài khoản thử, chọn mẫu Iris, mở **Huấn luyện**, chọn **Bắt đầu huấn luyện** rồi thử **Đánh giá** và **Xuất dự án**. Đổi ngôn ngữ ở biểu tượng địa cầu, mở hồ sơ từ chữ cái đầu tên. Dùng Ctrl+C để dừng. Mở lại đúng thư mục để kiểm tra dữ liệu còn nguyên. Khi cần xem dữ liệu cũ chưa có chủ, dừng máy chủ trước và thêm `--local`. Không bật `--local` cho người dùng từ xa.

Nếu chỉ cần trải nghiệm nhanh, mã nguồn đã có bản dựng web. Có thể chạy `bash start.sh` hoặc `Start Neuro Studio.cmd`. Xem [hướng dẫn sử dụng](WEB_ACCOUNTS.md) để cài thêm engine. Hãy sao lưu kho cũ trước khi nâng cấp.

## Chọn đúng điểm sửa

| Nhu cầu | Điểm vào | Kiểm tra đầu tiên |
|---|---|---|
| Đăng nhập, xác minh, phiên và đổi tài khoản | `apps/web/src/auth/`, `src/neurostudio/auth/` | `npm test --prefix apps/web`, `tests/test_account_lifecycle.py`, `tests/browser/auth_handoff.py` |
| Dự án, phiên bản, thùng rác và quyền sở hữu | `project_routes.py`, `storage.py`, `auth/permissions.py` | `tests/test_account_workspace.py`, `tests/test_ownership_migration.py` |
| Dữ liệu cá nhân, hạn mức và dọn tệp | `account_data.py`, `personal_data.py`, `quota.py` | `tests/test_account_storage.py` |
| Giao diện và hàng đợi trên điện thoại | `Workspace.tsx`, `WorkspaceNav.tsx`, `supervisor.py` | `tests/browser/web_journey.py`, `tests/browser/queue_journey.py` |
| Dịch vụ CPU và container | `broker.py`, `broker_client.py`, `worker_limits.py`, `isolated.py` | `tests/test_worker_broker.py`, `tests/test_broker_recovery.py` trên Docker thử |
| HTTPS, sự cố và phục hồi | `operations.py`, `maintenance.py`, `backup.py`, `docs/deploy/` | `tests/test_production.py`, `tests/test_maintenance.py`, `tests/browser/production_check.py` |

Tệp Python ứng dụng nằm dưới `src/neurostudio/`. Frontend nằm dưới `apps/web/src/`. Đọc [API](API.md), [kiến trúc](ARCHITECTURE.md) và [phạm vi dự án](MASTERPLAN.md) khi sửa nhiều lớp.

## Kiểm tra trước khi bàn giao

```bash
uv run --no-sync ruff check src tests
uv run --no-sync pytest -q
npm test --prefix apps/web
npm run build --prefix apps/web
uv build --wheel
git diff --check
git status -sb
```

Bộ thử mặc định có thể bỏ qua bài cần Docker. Xem [lệnh đầy đủ](WEB_TEST_REPORT.md) để chạy hai chế độ Docker, cài wheel vào thư mục mới, kiểm tra Chromium, Firefox, WebKit, HTTPS, thư thử, nâng cấp và phục hồi. Máy dùng Docker cần [broker thử nghiệm riêng](DOCKER_CPU.md). Chạy các kịch bản sử dụng cùng broker lần lượt. Ghi số bài đạt, bị bỏ qua và lý do. Không lấy kết quả của commit cũ gán cho commit mới.

## Khi sắp hết ngữ cảnh hoặc hoàn thành một mốc

1. Ghi vào đầu [HANDOFF.md](HANDOFF.md) mục tiêu hiện tại, thay đổi, commit mã nguồn, lệnh đã chạy, kết quả, lỗi còn lại và bước cụ thể đầu tiên cho người tiếp nhận. Nếu chưa thử xong, ghi rõ bài nào đang chạy hoặc cần chạy lại. Cập nhật [TEAM_ISSUES.md](TEAM_ISSUES.md), [WEB_TEST_REPORT.md](WEB_TEST_REPORT.md) và [NEXT_AGENT_PROMPT.md](NEXT_AGENT_PROMPT.md) theo kết quả.
2. Dùng `git add -- <đường-dẫn>` cho từng tệp đã kiểm tra, gồm tệp tạo hoặc xóa trong `src/neurostudio/static/` khi đổi giao diện. Bỏ qua DB, khóa, mật khẩu, tệp người dùng, môi trường ảo và log. Kiểm tra `git diff --cached --stat` và `git diff --cached --check`. Commit theo từng nhóm có liên quan.
3. Khi vẫn đang phát triển trên PR #42 và hai nhánh từ xa đều là tổ tiên của HEAD, dùng các lệnh dưới để lưu đồng thời. Chuỗi lệnh dừng nếu có công việc mới ngoài lịch sử hiện tại.

```bash
git fetch origin &&
git merge-base --is-ancestor origin/feat/38-codex-account-workspace HEAD &&
git merge-base --is-ancestor origin/token HEAD &&
git push --atomic origin HEAD:refs/heads/feat/38-codex-account-workspace HEAD:refs/heads/token
git rev-parse HEAD
git ls-remote --heads origin feat/38-codex-account-workspace token
git status -sb
```

4. Xác minh hai SHA từ xa khớp HEAD. Nếu có nhánh tiến trước, đọc thay đổi rồi tích hợp và thử lại. Theo dõi GitHub Actions trên PR #42. Không tự gộp main, đóng issue, thay người phụ trách hoặc ghi đè nhánh cá nhân.
5. Trả lời bằng tiếng Việt, gửi SHA, link PR, link ghi chú trên nhánh token, kết quả thực tế, điểm cần xác nhận và prompt sao chép. Nếu chưa thể push, nêu rõ nhánh nào còn thiếu mốc và cách tiếp tục từ bản đã lưu.

## Điều kiện cần máy chủ thật

Đọc [PRODUCTION.md](PRODUCTION.md) trước khi triển khai. Ưu tiên kiểm tra hai UID dịch vụ, giới hạn cgroup v2, TLS và SMTP, lưu trữ, giám sát và khôi phục trên máy được phép. Mẫu hiện dùng loopback. Giữ nguyên môi trường đang phục vụ và dữ liệu thật nếu chưa được giao đúng đích triển khai.
