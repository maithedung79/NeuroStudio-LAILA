# Hướng dẫn tiếp quản LAILA Neuro Studio

## Bắt đầu trong một phút

1. Mở [PR #91](https://github.com/maithedung79/NeuroStudio-LAILA/pull/91) và xác nhận nhánh nguồn là [`fix/local-issues`](https://github.com/maithedung79/NeuroStudio-LAILA/tree/fix/local-issues). Có thể sao chép khối trong [NEXT_AGENT_PROMPT.md](NEXT_AGENT_PROMPT.md) vào phiên mới có kết nối GitHub.
2. Đọc [bàn giao](HANDOFF.md), [việc nhóm](TEAM_ISSUES.md) và [kế hoạch](MASTERPLAN.md). Đối chiếu [#75](https://github.com/maithedung79/NeuroStudio-LAILA/pull/75), [#91](https://github.com/maithedung79/NeuroStudio-LAILA/pull/91) và `main`. Khi tiếp tục review #91, giữ các commit đã có trên `fix/local-issues`.
3. Kiểm tra CI của đúng SHA đầu nhánh và [báo cáo kiểm thử](WEB_TEST_REPORT.md). Nếu #91 đã đóng hoặc gộp, đối chiếu mã trên `main` và phạm vi việc được giao trước khi chọn nhánh làm tiếp.

## Lấy mã nguồn

Lần đầu trong thư mục mới, dùng Git đã kết nối với đúng tài khoản có quyền đọc kho.

```bash
git clone --branch fix/local-issues https://github.com/maithedung79/NeuroStudio-LAILA.git
cd NeuroStudio-LAILA
```

Nếu đã có thư mục dự án, kiểm tra trước khi đổi nhánh hoặc đồng bộ.

```bash
git status -sb
git worktree list
git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main refs/heads/fix/local-issues:refs/remotes/origin/fix/local-issues
git log -6 --oneline --decorate
git rev-list --left-right --count HEAD...origin/fix/local-issues
git log --oneline origin/main..origin/fix/local-issues
```

Hai số của `rev-list` cho biết số commit riêng của HEAD và của nhánh từ xa. Nếu đang ở nhánh khác, giữ nguyên mọi thay đổi dở dang và chọn đúng thư mục làm việc của `fix/local-issues`. Khi thư mục sạch, đang ở `fix/local-issues` và chỉ thiếu commit mới, dùng `git merge --ff-only origin/fix/local-issues`. Khi hai phía đều có commit riêng, đọc diff, bảo toàn thay đổi từng bên và kiểm tra lại sau khi tích hợp.

## Mở website trên máy cá nhân

Dùng Python 3.12, uv và Node.js 22 trở lên. Lệnh dưới dành cho bash trên Linux hoặc macOS. Trên Windows dùng lệnh tương đương trong PowerShell và thư mục dữ liệu mới của riêng bạn.

```bash
uv sync --locked --extra engine --extra dev
npm ci --prefix apps/web --no-audit --no-fund
npm run build --prefix apps/web
DATA=$(mktemp -d)
uv run --no-sync neurostudio --local --no-browser --data-dir "$DATA"
```

Mở địa chỉ in ra, mặc định `http://127.0.0.1:8765`. Mở mẫu Iris, huấn luyện rồi xem đánh giá. Dừng bằng Ctrl+C. Mở lại cùng thư mục để kiểm tra dữ liệu. Xem [hướng dẫn cá nhân](LOCAL.md). Bỏ `--local` khi kiểm tra các chức năng riêng của tài khoản.


Để mở nhanh [bản cá nhân](LOCAL.md), chạy `bash start-local.sh` hoặc `Start LAILA Local.cmd`. Hai lệnh `bash start.sh` và `Start Neuro Studio.cmd` mở [chế độ tài khoản](WEB_ACCOUNTS.md). Hãy sao lưu kho cũ trước khi nâng cấp.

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
uv run --no-sync ruff check src tests scripts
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
3. Với công việc của PR #91, commit và push từng phần đã hoàn tất. Chuỗi lệnh dưới kiểm tra nhánh và lịch sử từ xa trước khi đẩy.

```bash
test "$(git branch --show-current)" = "fix/local-issues" &&
git fetch --no-tags origin refs/heads/fix/local-issues:refs/remotes/origin/fix/local-issues &&
git merge-base --is-ancestor origin/fix/local-issues HEAD &&
git push origin HEAD:refs/heads/fix/local-issues
git rev-parse HEAD
git ls-remote --heads origin refs/heads/fix/local-issues
git status -sb
```

4. Xác minh SHA từ xa khớp HEAD. Nếu nhánh trên GitHub tiến trước, đọc thay đổi rồi tích hợp và thử lại. Theo dõi GitHub Actions trên PR bản cá nhân. Không tự gộp main, đóng issue, thay người phụ trách hoặc ghi đè nhánh cá nhân.
5. Trả lời bằng tiếng Việt, gửi SHA, link PR, link ghi chú trên nhánh Codex, kết quả thực tế, điểm cần xác nhận và prompt sao chép. Nếu chưa thể push, nêu rõ commit nào còn ở máy và cách tiếp tục từ bản đã lưu.

## Điều kiện cần máy chủ thật

Đọc [PRODUCTION.md](PRODUCTION.md) trước khi triển khai. Ưu tiên kiểm tra hai UID dịch vụ, giới hạn cgroup v2, TLS và SMTP, lưu trữ, giám sát và khôi phục trên máy được phép. Mẫu hiện dùng loopback. Giữ nguyên môi trường đang phục vụ và dữ liệu thật nếu chưa được giao đúng đích triển khai.
