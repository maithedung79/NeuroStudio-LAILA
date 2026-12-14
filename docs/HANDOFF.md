# Bàn giao Neuro Studio · 14/12/2026

**[Prompt sao chép cho agent tiếp theo](NEXT_AGENT_PROMPT.md)** · [Bảng đối chiếu issue](TEAM_ISSUES.md) · [Kiểm thử](WEB_TEST_REPORT.md). Luôn lấy đầu nhánh hiện tại. Phần “Ghi chú bàn giao trước đây” bên dưới chỉ là lịch sử.

**Tiếp tục ở nhánh [`feat/38-codex-account-workspace`](https://github.com/maithedung79/NeuroStudio-LAILA/tree/feat/38-codex-account-workspace).** Nhánh tích hợp dựa trên `d3691a6` của [PR #40](https://github.com/maithedung79/NeuroStudio-LAILA/pull/40), có cùng lịch sử với `main` tại `a4f4b05`. Mã của PR #40 đã có trong lịch sử nhánh. Không cần chép lại hoặc sửa nhánh của người khác.

## Mốc tiếp nối từ `cbe0ed0` · PR #42

[Nhánh `token`](https://github.com/maithedung79/NeuroStudio-LAILA/tree/token) giữ bản bàn giao theo yêu cầu chủ dự án. Đọc ghi chú ở đó khi đổi phiên. Phát triển trên đầu nhánh tích hợp mới nhất của [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42), kiểm tra lại cả hai SHA trước khi làm. Chỉ cập nhật `token` bằng fast-forward từ các mốc đã lưu nếu nhánh chưa phân kỳ.

- Đã rà đủ 15 issue mở, gồm phần của các thành viên khác. Mã #3, #24–#30, #38, #39, #41, #43–#45 đã có trên nhánh. Đầu đợt kiểm tra lại đạt 158 bài Python với Docker và broker thật, 42 bài Node và build Vite. Xem [bảng đối chiếu](TEAM_ISSUES.md).
- **#43 và #46** đã có chế độ web `--production`, hai probe, broker kiểm tra image, từ chối tác vụ mới khi mất dịch vụ và giữ hàng chờ. Xem [mẫu triển khai](PRODUCTION.md), kiểm thử `tests/test_production.py` và `tests/browser/account_lifecycle.py --production`. Web cài từ wheel cơ sở không có thư viện engine, không thấy CLI hay socket Docker. Đã kiểm tra Nginx, SMTP STARTTLS cục bộ, đóng tài khoản và huấn luyện Iris bằng Docker.
- **Giới hạn máy thử** Docker dùng cgroup v2 với driver `none`. Trong container đo được 4 CPU, 16 GiB RAM và PID `max`. Cờ `--require-limits` đã chặn broker trên máy này. Chỉ dùng chế độ thử trên dữ liệu giả. Chưa khởi chạy systemd trên máy chủ, chưa có tên miền hoặc hộp thư thật được xác nhận.
- **Mốc `93d8adb`** đạt 176 bài Python khi bật hai cách dùng Docker. [CI Ubuntu và Windows](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49321644224) đã đạt. `8170c46` thêm `neurostudio-maintenance` cho bản sao ngoại tuyến. Lệnh dùng chung khóa với launcher, kiểm tra SQLite và từng tệp, không ghi đè, vô hiệu hóa phiên và liên kết email cũ sau khôi phục.
- **Mốc `95666cb`** thêm cảnh báo mất kết nối CPU Việt/Anh, khóa các nút chạy khi dịch vụ dừng và tự mở lại. Kiểm tra trên trình duyệt với SMTP TLS trực tiếp và hai chiều rộng 320, 390 px.
- **Diễn tập #46** đạt trên bản cài từ wheel. Dùng main `a4f4b05` tạo dữ liệu cũ, thử quay lại trước nâng cấp, sau đó lên bản mới, bốn phiên HTTPS, 256 yêu cầu, mất broker, vượt hạn mức, train, tải và khôi phục ZIP sang thư mục mới. Đã mở lại lịch sử, bài học, chạy lại CSV và kiểm tra dữ liệu NULL qua `--local`. Xem [báo cáo và lệnh](WEB_TEST_REPORT.md) cùng [điều kiện máy đích](PRODUCTION.md#trước-khi-mở-dịch-vụ).

## Đợt sau mốc `7731c5c` (lịch sử)

Tiếp tục trên cùng nhánh tích hợp của PR #42, không gộp main. Đã xác nhận 11 issue trước đó trên GitHub, chạy lại 34 bài tập trung và 38 bài Node. Đợt mở rộng có bốn issue #43–#46. Đọc trạng thái mới nhất tại đây trước các ghi chú cũ.

- **#43** Đã thêm dịch vụ `neurostudio-broker`, giao thức truyền tệp có giới hạn, image CPU dùng tmpfs và `--worker-socket` cho tiến trình web. Chạy lại từ [hướng dẫn Docker](DOCKER_CPU.md). Đã chạy thật bảy tác vụ từ nhập CSV đến kiểm tra chéo và xuất ZIP trên Docker Linux VFS. Chế độ `--worker-image` cũ chỉ dùng nội bộ.
- **#44** Sau `2a2e0fe`, hạn mức mặc định 5 GiB và 20.000 tệp mỗi tài khoản. Bảng Dung lượng trên trang Tài khoản hiển thị mức dùng và dọn theo nhóm. Xem [cấu hình và phạm vi](WEB_ACCOUNTS.md#dung-lượng-tài-khoản). Đạt 150 bài Python với Docker và broker, 38 bài Node, build Vite.
- **#45** API xác minh, đặt lại mật khẩu, đổi email, kết thúc mọi phiên và đóng tài khoản đã có sau `476d65b`. Xem [vận hành email](WEB_ACCOUNTS.md#email-và-khôi-phục). Kiểm tra `tests/test_account_lifecycle.py`. API ở `600b1cd`. Đã nối giao diện Việt/Anh, dùng lại ảnh Iris của phiên trước và kiểm tra trình duyệt với Nginx, SMTP TLS nội bộ, Docker thật. Lệnh tại [báo cáo](WEB_TEST_REPORT.md).
- **#46** Tại `7715948`, Chromium đã chạy hết vòng đời tài khoản qua HTTPS với SMTP nội bộ, train thật và dọn dữ liệu. Tiếp theo kiểm tra chế độ production, web không có kết nối Docker, tải, sao lưu và phục hồi. Không tự mở Internet hoặc gửi thư thật khi chưa có cấu hình vận hành.

## Ghi chú bàn giao trước đây

Lần này bắt đầu từ `9bb16f2`. Đã kiểm tra `origin/main` ở `a4f4b05` và PR #40 ở `d3691a6`. Cả hai đã có trong lịch sử nhánh. Không merge vào main, không phát hành lên Internet. Bản thử nghiệm dành cho nhóm tin cậy. Không có dữ liệu tài khoản thật trong repo.

| Commit | Thay đổi | Vị trí kiểm tra |
|---|---|---|
| `fe26093` | Tối đa 3 tác vụ chưa kết thúc cho mỗi tài khoản. SQLite kiểm tra khi ghi và giữ yêu cầu gửi lại cùng khóa. Worker luân phiên tài khoản. Quản lý tác vụ hiện số chỗ. | `storage.py`, `supervisor.py`, `ProductPages.tsx`, `tests/test_account_workspace.py` |
| `6232e80` | Giới hạn đăng ký, đăng nhập và đổi mật khẩu. HTTP 429 có Retry-After và thông báo VI/EN. | `auth/throttle.py`, `tests/test_auth_throttle.py` |
| `252d503` | Tùy chọn Docker CPU trên Linux, một container mỗi tác vụ dữ liệu bảng. Giới hạn tài nguyên, tắt mạng ngoài, dọn tác vụ bị ngắt. | [Hướng dẫn Docker CPU](DOCKER_CPU.md), `docker_worker.py`, `packaging/worker/`, `tests/test_docker_worker.py` |
| `610b1ff` | Xác thực trước khi đọc multipart, giới hạn kích thước cả khi truyền theo từng phần. | `body_limit.py`, `tests/test_body_limit.py`, [API](API.md) |
| `016ae97` | Ước tính đĩa khi gửi và chạy lượt xuất ZIP, dọn bản sao tạm sau khi xuất Docker. Thêm cấu hình Nginx riêng. | `supervisor.py`, [Nginx](nginx-private.conf), [vận hành](WEB_ACCOUNTS.md) |
| `cae24f7` | Kiểm tra gửi đồng thời từ bốn tài khoản và thứ tự lấy lượt. | `tests/test_account_workspace.py` |
| `fed75cf` | Tách Quản lý tác vụ thành thành phần riêng, đổi bố cục điện thoại và bổ sung trạng thái trống theo bộ lọc. | `apps/web/src/TaskManager.tsx`, `tests/browser/queue_journey.py` |

Mốc trước đợt issue nhóm có 128 bài Python. Đợt #3 và #24–#30 đạt 135 bài Python khi bật Docker, 38 bài Node và kiểm tra Chromium trên wheel. Không có lỗi trong các lượt kiểm tra lại. Xem [báo cáo và lệnh tái hiện](WEB_TEST_REPORT.md) trước khi sửa. Kiểm tra riêng Quản lý tác vụ bằng `tests/browser/queue_journey.py`. Nếu thay đổi giao diện, chờ hoàn tất kịch bản đang chạy trước khi build lại vì mỗi lần khởi động đều đối chiếu index và tệp JS/CSS.

Kiểm tra lại cả đĩa chứa dữ liệu và Docker trước khi chạy. Trong môi trường thử 7,9 GB với Docker VFS, nhiều bản dựng tạm kết hợp với các container chạy đồng thời từng làm đầy đĩa. Đã dọn cache build và image thử cũ, sau đó chạy tuần tự. Không dọn image của người khác. Nếu mật độ dữ liệu cao, đặt thư mục Docker và dữ liệu trên các phân vùng có dung lượng phù hợp.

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

## Việc ưu tiên trước khi mở Internet

1. Tách tiến trình web khỏi quyền điều khiển Docker. Dùng dịch vụ worker riêng, cho phép đúng loại tác vụ, kiểm tra kết quả và đường dẫn trước khi máy chủ đọc. Thử với nhiều tài khoản trên máy staging. Cần môi trường cô lập mạnh nếu về sau cho phép mã tùy chỉnh.
2. Giới hạn dung lượng và số tệp từng tài khoản, đặt chính sách lưu trữ, hỗ trợ dọn dữ liệu theo quyền sở hữu. Xác minh xóa dữ liệu không ảnh hưởng tài khoản khác, bản sao và lịch sử có tham chiếu. Kiểm tra khôi phục từ bản sao lưu ngoại tuyến.
3. Xác minh email và bổ sung khôi phục mật khẩu bằng liên kết dùng một lần khi có nhà cung cấp thư. Chuẩn bị quy trình đóng tài khoản và xóa dữ liệu. Các bước này chưa có trong phiên bản hiện tại.
4. Kiểm thử tải và theo dõi độ dài hàng đợi, dung lượng và lỗi worker. Giới hạn xác thực hiện nằm trong một tiến trình. Cấu hình giới hạn tại proxy nếu mở rộng. Chỉ chuyển sang dịch vụ công khai sau khi kiểm tra phân quyền, TLS, bảo mật worker và khôi phục dữ liệu trên hạ tầng đích.

## Nội dung có thể gửi cho phiên tiếp theo

> Tiếp tục dự án maithedung79/NeuroStudio-LAILA từ HEAD của nhánh `feat/38-codex-account-workspace`. Đọc `docs/HANDOFF.md`, `docs/DOCKER_CPU.md` và `docs/WEB_TEST_REPORT.md`. Kiểm tra trạng thái nhánh và CI mới nhất. Ưu tiên tách quyền Docker khỏi máy chủ web và hạn mức đĩa từng tài khoản. Giữ dữ liệu cũ, chạy lại kiểm thử, cập nhật bàn giao và commit trên nhánh. Không tự hợp nhất vào main.
