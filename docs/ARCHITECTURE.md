# Neuro Studio — Kiến trúc hệ thống & Thiết kế Multi-user

> Bản mã nguồn đã tích hợp tài khoản và quyền sở hữu trên SQLite. Xem [cách chạy và nâng cấp](WEB_ACCOUNTS.md) cùng [bàn giao](HANDOFF.md). Các worker vẫn chạy dưới dạng subprocess.

---

## 1. Tổng quan kiến trúc hiện tại

Neuro Studio tách API quản lý dự án khỏi tiến trình thực thi học máy. Chế độ mặc định dùng subprocess. Chế độ dịch vụ Linux dùng broker CPU qua Unix socket. Web giữ dữ liệu và phiên, broker điều khiển Docker.

```mermaid
flowchart LR
    Browser["Trình duyệt (React + Vite SPA)\napps/web/src/ -> src/neurostudio/static/"]
    Launcher["Launcher (launcher.py)\nKhóa workspace.lock, bind 127.0.0.1:8765"]
    API["FastAPI Server (api.py)\nKHÔNG import torch/sklearn"]
    DB[("SQLite WAL\nstudio.db")]
    FS[("Workspace Files\ndatasets/, runs/, exports/, backups/")]
    Sup["Supervisor (supervisor.py)\nHàng đợi tuần tự + PID/create_time"]
    Worker["Worker Subprocess (worker.py)\nChạy bằng engine_python riêng"]
    Broker["neurostudio-broker"]
    Container["Docker CPU · một tác vụ trong tmpfs"]
    Engine["ML Engines\nportable.py / tasks.py / exploration.py"]

    Launcher --> API
    Browser <-->|"HTTP /api/v1/* + SSE events"| API
    API <--> DB
    API <--> FS
    API -->|"enqueue / cancel"| Sup
    Sup -->|"cục bộ"| Worker
    Sup <-->|"socket và dữ liệu đã chọn"| Broker
    Broker <-->|"stdin và stdout"| Container
    Worker --> Engine
    Worker -->|"events.jsonl, status.json, artifacts"| FS
```

### 1.1. Frontend (`apps/web/`)
- **Công nghệ:** React `19.1`, TypeScript `5.8`, Vite `6.3`, `@xyflow/react` (trình dựng graph kéo-thả), `recharts` (biểu đồ huấn luyện/đánh giá), `lucide-react`.
- `apps/web/src/main.tsx` khởi tạo `SessionGate`. Lớp này xác nhận phiên trước khi nạp `Workspace.tsx`, đồng bộ các tab và hủy yêu cầu còn chờ khi đổi tài khoản.
- Các trang trong `Workspace.tsx` dùng chung một hàm gọi API gắn với tài khoản hiện hành.
  - `account` quản lý hồ sơ, email, mật khẩu, các phiên, hạn mức, xóa dữ liệu, ZIP cá nhân và đóng tài khoản.
  - `home` có danh sách gần đây, tìm kiếm, nhân bản, lịch sử, thùng rác, mẫu, nhập CSV/ZIP/JSON và SplitImport.
  - `studio` (5 Labs): `Data Lab` → `Model Lab` (`GraphEditor.tsx`) → `Training Lab` (`TrainingSettings.tsx`, `StudyPanel.tsx`) → `Evaluation Lab` (`RegressionEvaluation.tsx`) → `Export Lab`.
  - `tasks`: `TaskStudio.tsx` (8 bài toán có giám sát).
  - `exploration`: `ExplorationStudio.tsx` (Clustering + PCA/t-SNE/UMAP).
  - `learn`: `LearningStudio.tsx` (12 bài học từ `curriculum.json`).
  - `setup`, `monitor`, `guide`, `about`: Cấu hình môi trường Python/GPU (`HardwarePanel.tsx`, `MaintenancePanel.tsx`), theo dõi tài nguyên & job (`ProductPages.tsx`).
- **Build & đóng gói:** `npm run build` trong `apps/web/` kiểm tra kiểu bằng `tsc --noEmit` và xuất static bundle trực tiếp vào `src/neurostudio/static/` để FastAPI phục vụ mà người dùng cuối không cần Node.js.

### 1.2. Backend & Storage (`src/neurostudio/`)
- **API (`api.py`):** Cung cấp REST API `/api/v1/*` và SSE stream `/api/v1/runs/{id}/events?stream=true`. Middleware hiện tại thực thi:
  - Mặc định chỉ chấp nhận loopback. Nếu cấu hình `--trusted-origin`, kiểm tra Host và Origin theo đúng nguồn HTTPS của proxy riêng.
  - Xác thực cookie `neuro_session` + header CSRF `X-NeuroStudio` cho mọi phương thức ghi.
  - Giới hạn kích thước request `110 MB` và gắn security headers (`CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`).
- **Lưu trữ (`storage.py` — SQLite WAL `studio.db`):**
  - `meta(key, value)` lưu phiên bản schema `2`. `users` lưu hồ sơ, mã băm mật khẩu và `session_version`. `revoked_tokens` lưu định danh phiên đã thu hồi và thời điểm hết hạn.
  - `account_emails` và `email_actions` theo dõi email đã xác minh và mã một lần khi có SMTP. `pending_removals` lưu những đường dẫn chờ dọn sau khi giao dịch đã hoàn thành.
  - `projects`, `archived_projects`, `jobs` và `datasets` có `owner_id` tham chiếu `users.id`. Giá trị NULL dành cho dữ liệu cục bộ.
  - `versions(project_id, revision, body, created)` kế thừa quyền từ dự án. Cập nhật dự án và thêm phiên bản diễn ra trong cùng giao dịch ghi. Khôi phục kiểm tra phiên bản hiện tại rồi tạo bản tiếp theo.
  - `progress(owner_id, id, body)` lưu tiến độ theo từng tài khoản và bài học. Một chỉ mục duy nhất riêng bảo đảm mỗi bài cục bộ cũng chỉ có một bản ghi.
- **Xác thực đồ thị & biên dịch (`core/`, `compiler.py`):**
  - `core/schema.py`, `core/registry.py`, `core/validation.py`: xác thực DAG không chu trình, kiểm tra `Split` trước tiền xử lý (chống data leakage), suy luận tensor shape và số lượng tham số mà không cần import `torch`.
  - `compiler.py`: sinh file `model.py`, `runtime.py`, `train.py`, `evaluate.py`, `inference.py` chạy giống hệt nhau trong ứng dụng và trong gói Python export độc lập.

### 1.3. Luồng huấn luyện cục bộ (`supervisor.py` → `worker.py` → `engine/`)
1. API lưu bản nháp project, gọi `compile_project()` ghi vào `<workspace>/runs/<run_id>/compiled-project/`, tạo file đánh dấu `ready`.
2. `Supervisor` claim job (`QUEUED` → `PREPARING`) và khởi chạy subprocess `python -m neurostudio.worker <run_dir>` bằng `engine_python` đã chọn trong `<workspace>/engine.json`.
3. Worker gắn tiến trình vào Windows Job Object (`winjob.py`) để tự dọn tiến trình con nếu dừng đột ngột, chạy huấn luyện trong `engine/portable.py` hoặc `engine/tasks.py`, ghi atomic JSON (`temp + fsync + os.replace`) vào `status.json`, `events.jsonl`, `manifest.json`, `evaluation.json`, và `model.safetensors` / `pipeline.joblib`.
4. Nếu kiểm tra GPU thất bại (`GPUPreflightError`), worker ghi `retry-device.json` và `Supervisor` tự xếp lại job sang CPU.

---

## 2. Thiết kế kiến trúc Tài khoản, Phân quyền & Cách ly dữ liệu (T2–T5)

### 2.1. Các điểm tích hợp

| Mô-đun | Trách nhiệm |
|---|---|
| `auth/bootstrap.py`, `auth/routes.py`, `auth/account.py` | Khởi tạo dịch vụ, đăng ký, đăng nhập, kiểm tra phiên, hồ sơ và mật khẩu |
| `auth/dependencies.py`, `auth/permissions.py` | Xác thực phiên, xác định workspace, kiểm tra chủ sở hữu và tách bảo trì toàn máy |
| `auth/ownership_migration.py`, `auth/ownership_repo.py` | Nâng cấp SQLite và tra quyền theo cặp loại tài nguyên và ID |
| `storage.py`, `auth/project_writes.py` | Lọc trước khi giới hạn danh sách, quản lý giao dịch tạo, nhân bản và lưu dự án |
| `project_routes.py`, `account_data.py` | API dự án, thùng rác, phiên bản, xuất ZIP và nhập dữ liệu cá nhân |
| `api.py`, `supervisor.py` | API dữ liệu và lượt chạy, sự kiện, hàng đợi, kết quả, tải tệp và điều phối worker |

### 2.2. Phạm vi dữ liệu

`current_workspace` tạo một `Workspace` bất biến cho yêu cầu. Mọi thao tác đọc/ghi dùng ID từ phiên hoặc NULL trong `--local`. Phần lưu trữ kiểm tra quyền trước khi đọc nội dung hay mở tệp. Việc tạo dự án, gán chủ và tạo phiên bản 1 dùng chung một giao dịch. Hàng đợi chọn công việc trên toàn máy, sau đó lấy lại workspace từ bản ghi của công việc để ghi trạng thái và dữ liệu đầu ra.

`migrate_ownership` kiểm tra cấu trúc bảng trước khi thêm cột và chỉ mục. Phần chuyển đổi quyền, khóa tiến độ và số phiên bản schema nằm trong một giao dịch. Bản ghi cũ giữ nguyên quyền cục bộ. Quy trình thử trên bản sao và quay lui có trong [hướng dẫn nâng cấp](WEB_ACCOUNTS.md).

### 2.3. Luồng xác thực & phân quyền End-to-End
```mermaid
sequenceDiagram
    participant UI as React Frontend
    participant MW as Security & Auth Middleware
    participant Auth as AuthService + UserRepo
    participant Perm as Ownership Guard
    participant Store as SQLite Store

    UI->>MW: GET /api/v1/session
    MW-->>UI: neuro_session, CSRF, accounts
    UI->>MW: POST /api/v1/auth/login (identifier, password, CSRF)
    MW->>Auth: verify_password() + issue_token()
    Auth-->>UI: 200 OK + Set-Cookie (HttpOnly) + access_token

    UI->>MW: GET /api/v1/auth/me
    MW-->>UI: user, expires_at
    UI->>MW: GET /api/v1/projects/{id} (Cookie / Bearer)
    MW->>Auth: verify_token() -> AuthenticatedUser
    MW->>Perm: require_owner("project", id, user.id)
    Perm->>Store: get_owner_id("project", id)
    alt owner_id == user.id
        Perm->>Store: project(id)
        Store-->>UI: 200 OK (project data)
    else owner_id != user.id
        Perm-->>UI: 403 FORBIDDEN_RESOURCE
    end
```

### 2.4. Chế độ chạy và vòng đời phiên

Launcher mặc định bật tài khoản. `create_app(..., accounts=False)` giữ hành vi cục bộ cho ứng dụng nhúng và các test cũ. Cờ `--local` buộc launcher dùng loopback. Cookie `neuro_session` phục vụ phiên trình duyệt và CSRF. Cookie `neuro_auth` mang phiên tài khoản. Sau khi đăng nhập, trình duyệt xác nhận danh tính qua `GET /api/v1/auth/me`. Trình duyệt gửi tín hiệu thay đổi giữa các tab mà không ghi token vào localStorage. API kiểm tra phiên với SQLite và từ chối ID tài khoản cũ. Xem [API mục 6](API.md).

### 2.5. Dịch vụ CPU cách ly

Trong chế độ `--worker-socket`, `supervisor.py` chọn tác vụ sẵn sàng theo lượt tài khoản. `broker_client.py` lấy dữ liệu đúng chủ. `transport.py` giới hạn cấu trúc, số byte, loại và tên tệp. Broker nhận lệnh CPU, tạo container với image cố định và chuyển dữ liệu qua stdin/stdout. Container không gắn thư mục lưu trữ. Web kiểm tra kết quả, hạn mức và yêu cầu hủy trước khi công bố. Khi mất broker, tác vụ đã đánh dấu cách ly không được chuyển sang chạy bằng tiến trình cục bộ.

Chế độ `--production` kiểm tra cấu hình web từ lúc khởi động và giữ các tác vụ đang xếp hàng khi dịch vụ CPU dừng. Mẫu systemd bật kiểm tra cgroup lúc khởi động broker và từng tác vụ. Xem [hợp đồng dịch vụ CPU](DOCKER_CPU.md), [triển khai HTTPS và phục hồi](PRODUCTION.md) và [đề xuất ban đầu](DOCKER_WORKER_RFC.md).
