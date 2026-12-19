# Neuro Studio — Đặc tả API Xác thực & Hợp đồng Giao diện Module

Profile dữ liệu bảng: mỗi mục `columns` bổ sung `nonfinite` (số ô +inf/-inf trên toàn cột, không bao gồm ô thiếu). Thư viện dùng trường này để chặn nhãn hồi quy vô hạn. CSV preflight trả lỗi `REGRESSION_VALIDATION_SAMPLES` tại `field=split` khi validation dưới hai dòng; `REGRESSION_TEST_SAMPLES` là cảnh báo tập test dưới hai dòng, không thực hiện đánh giá test trong preflight.

> Luồng đang chạy, các API hồ sơ, lịch sử dự án và tệp ZIP được mô tả ở mục 6. Xem [cách chạy và chuyển dữ liệu](WEB_ACCOUNTS.md).
>
> Tài liệu này là **hợp đồng chung (contract)** cho các nhóm phát triển song song từ **Tuần 2 đến Tuần 5**.  
> Mọi module (`auth_routes`, `user_repository`, `auth_service`, `ownership`, `read_routes`, `write_routes`, Frontend) phải tuân thủ chính xác chữ ký hàm, trường dữ liệu và mã lỗi dưới đây để có thể kiểm thử độc lập bằng `mock/fake` và ghép nối trơn tru khi tích hợp.

---

## 1. Quy ước chung

- **Base path:** `/api/v1`
- **Content-Type:** `application/json; charset=utf-8`
- **Cơ chế phiên (Session / Token):**
  - Cookie phiên `HttpOnly; SameSite=Strict; Path=/` lưu token phiên đã ký (hoặc session ID ngẫu nhiên lưu DB/HMAC token) kết hợp header `Authorization: Bearer <token>` (tùy chọn cho kiểm thử HTTP client) và header chống CSRF `X-NeuroStudio` khi dùng cookie trên trình duyệt.
  - Thời hạn phiên mặc định: **24 giờ** (`86400` giây), có thể cấu hình qua biến môi trường hoặc tham số khởi tạo `AuthService`.
- **Định dạng lỗi thống nhất:**
  ```json
  {
    "code": "ERROR_CODE",
    "detail": "Mô tả lỗi ngắn gọn, rõ ràng cho người dùng."
  }
  ```
- **Bảo mật bắt buộc:**
  - Không bao giờ lưu mật khẩu dạng văn bản thường; không trả `password_hash` trong bất kỳ response nào; không ghi mật khẩu vào log.
  - Chuẩn hóa `username` (trim khoảng trắng, kiểm tra định dạng) và `email` (trim + lowercase) trước khi lưu hoặc truy vấn.

---

## 2. Đặc tả HTTP API Xác thực (`/api/v1/auth/*`)

### 2.1. Đăng ký tài khoản — `POST /api/v1/auth/register`

**Request Body:**
```json
{
  "username": "nguyen_van_a",
  "email": "a@example.com",
  "password": "StrongPassword123!",
  "display_name": "Nguyễn Văn A"
}
```

**Quy tắc kiểm tra đầu vào:**
- `username`: chuỗi `3–32` ký tự, khớp `^[a-zA-Z0-9_.-]+$`, duy nhất (không phân biệt hoa/thường khi so trùng).
- `email`: định dạng email hợp lệ, tối đa `254` ký tự, duy nhất sau khi lowercase.
- `password`: tối thiểu `8` ký tự, tối đa `128` ký tự, không chỉ gồm khoảng trắng.
- `display_name`: tùy chọn (mặc định bằng `username`), tối đa `80` ký tự.

**Response thành công — `201 Created`:**
```json
{
  "user": {
    "id": "usr_01J...",
    "username": "nguyen_van_a",
    "email": "a@example.com",
    "display_name": "Nguyễn Văn A",
    "created_at": 1764200000.0
  },
  "access_token": "<opaque-or-signed-token>",
  "token_type": "bearer",
  "expires_at": 1764286400.0
}
```
*(Kèm `Set-Cookie` nếu thiết lập đăng nhập ngay sau khi đăng ký, hoặc trả thông tin user + token để client lưu phiên nhất quán.)*

**Mã lỗi:**
| HTTP | `code` | Khi nào xảy ra |
|---|---|---|
| `400` / `422` | `VALIDATION_ERROR` | Thiếu trường, mật khẩu quá ngắn, `username`/`email` sai định dạng. |
| `409` | `USER_ALREADY_EXISTS` | `username` hoặc `email` đã tồn tại trong hệ thống. |

---

### 2.2. Đăng nhập — `POST /api/v1/auth/login`

**Request Body:**
```json
{
  "identifier": "nguyen_van_a",
  "password": "StrongPassword123!"
}
```
*(Trường `identifier` chấp nhận `username` hoặc `email`.)*

**Response thành công — `200 OK`:**
```json
{
  "user": {
    "id": "usr_01J...",
    "username": "nguyen_van_a",
    "email": "a@example.com",
    "display_name": "Nguyễn Văn A",
    "created_at": 1764200000.0
  },
  "access_token": "<opaque-or-signed-token>",
  "token_type": "bearer",
  "expires_at": 1764286400.0
}
```
*(Đồng thời set cookie phiên `HttpOnly; SameSite=Strict`.)*

**Mã lỗi:**
| HTTP | `code` | Khi nào xảy ra |
|---|---|---|
| `400` / `422` | `VALIDATION_ERROR` | Thiếu `identifier` hoặc `password`. |
| `401` | `INVALID_CREDENTIALS` | Không tìm thấy tài khoản hoặc sai mật khẩu (trả cùng một thông báo để tránh lộ tài khoản tồn tại). |

---

### 2.3. Lấy thông tin người dùng hiện tại — `GET /api/v1/auth/me`

**Yêu cầu:** Có phiên hợp lệ (cookie phiên hoặc header `Authorization: Bearer <token>`).

**Response thành công — `200 OK`:**
```json
{
  "user": {
    "id": "usr_01J...",
    "username": "nguyen_van_a",
    "email": "a@example.com",
    "display_name": "Nguyễn Văn A",
    "created_at": 1764200000.0
  },
  "expires_at": 1764286400.0
}
```

**Mã lỗi:**
| HTTP | `code` | Khi nào xảy ra |
|---|---|---|
| `401` | `AUTH_REQUIRED` | Không gửi thông tin xác thực. |
| `401` | `TOKEN_INVALID` | Token sai chữ ký hoặc không hợp lệ. |
| `401` | `TOKEN_EXPIRED` | Phiên/token đã hết hạn hoặc đã đăng xuất. |

---

### 2.4. Đăng xuất — `POST /api/v1/auth/logout`

**Yêu cầu:** Có phiên hợp lệ (và header CSRF khi dùng cookie).

**Response thành công — `200 OK`:**
```json
{
  "logged_out": true
}
```
*(Xóa cookie phiên trên trình duyệt và thu hồi token/phiên hiện tại nếu có bảng phiên.)*

---

## 3. Quy ước phân quyền tài nguyên (Áp dụng ở T4–T5)

| Tình huống | HTTP | `code` |
|---|---|---|
| Chưa đăng nhập truy cập tài nguyên bảo vệ | `401` | `AUTH_REQUIRED` |
| Đã đăng nhập nhưng truy cập/sửa/xóa tài nguyên của người khác | `403` | `FORBIDDEN_RESOURCE` |
| Tài nguyên không tồn tại | `404` | `NOT_FOUND` |
| Tài nguyên cũ có `owner_id = NULL` trong chế độ tài khoản | `403` | `FORBIDDEN_RESOURCE` |

**Danh sách API ưu tiên áp dụng phân quyền (T5):**
- **Nhóm đọc (`read_routes`):**
  - `GET /api/v1/projects` (chỉ liệt kê dự án thuộc `current_user.id`)
  - `GET /api/v1/projects/{id}`
  - `GET /api/v1/projects/{id}/versions`
  - `GET /api/v1/projects/{id}/backup`
  - `GET /api/v1/project-trash`
  - `GET /api/v1/runs`, `GET /api/v1/runs/{id}` (lọc theo quyền sở hữu)
- **Nhóm ghi (`write_routes`):**
  - `POST /api/v1/projects?import_job={id}` liên kết dự án đầu tiên với tác vụ nhập hoàn tất của người dùng. Mã bộ dữ liệu phải khớp tác vụ, kể cả khi nhập các tập đã chia sẵn. Gửi lại cùng mã tác vụ trả về dự án hiện có và giữ các thay đổi đã lưu. Tác vụ chưa hoàn tất hoặc sai bộ dữ liệu trả 409. Tác vụ thuộc tài khoản khác trả 403.
    Khi mất phản hồi, đọc `project_id` của `GET /api/v1/runs/{id}` để xác định dự án. Nhiều dự án có thể dùng chung một CSV. Bỏ tham số `import_job` khi chủ động tạo dự án độc lập.
  - `POST /api/v1/projects` (tự gán `owner_id = current_user.id`, bỏ qua mọi `owner_id` từ client)
  - `PUT /api/v1/projects/{id}`
  - `DELETE /api/v1/projects/{id}`
  - `POST /api/v1/projects/{id}/clone`
  - `POST /api/v1/project-trash/{id}/restore`
  - `POST /api/v1/runs` (chỉ chạy trên dự án thuộc `current_user.id`)

---

## 4. Hợp đồng giao diện Python nội bộ (Cho nhóm T2–T5 làm song song)

Các nhóm ở T2 và T4 bám theo giao diện dưới đây (có thể đặt tại `src/neurostudio/auth/contracts.py` hoặc dùng `Protocol` tương đương khi mock):

```python
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class UserRecord:
    id: str
    username: str
    email: str
    display_name: str
    password_hash: str
    created_at: float


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    username: str
    email: str
    display_name: str
    expires_at: float


class DuplicateUserError(Exception):
    """Ném ra khi username hoặc email đã tồn tại."""


class AuthError(Exception):
    """Lỗi xác thực có kèm mã lỗi chuẩn (AUTH_REQUIRED, TOKEN_INVALID, TOKEN_EXPIRED, INVALID_CREDENTIALS)."""
    def __init__(self, code: str, detail: str, status_code: int = 401):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status_code = status_code


class UserRepository(Protocol):
    def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        display_name: str,
    ) -> UserRecord: ...

    def get_by_id(self, user_id: str) -> UserRecord | None: ...

    def get_by_username(self, username: str) -> UserRecord | None: ...

    def get_by_email(self, email: str) -> UserRecord | None: ...

    def get_by_identifier(self, identifier: str) -> UserRecord | None: ...


class AuthService(Protocol):
    def hash_password(self, plain_password: str) -> str: ...

    def verify_password(self, plain_password: str, password_hash: str) -> bool: ...

    def issue_token(self, user: UserRecord) -> tuple[str, float]: ...

    def verify_token(self, token: str) -> AuthenticatedUser: ...

    def revoke_token(self, token: str) -> None: ...


class OwnershipRepository(Protocol):
    def get_owner_id(self, resource_type: str, resource_id: str) -> str | None: ...

    def list_owned_ids(self, resource_type: str, owner_id: str) -> list[str]: ...

    def assign_owner(self, resource_type: str, resource_id: str, owner_id: str) -> None: ...
```

### Lưu ý khi viết Mock/Fake cho Unit Test
- **Router đăng ký/đăng nhập (T2):** nhận `user_repo: UserRepository` và `auth_service: AuthService` qua FastAPI dependency injection (`Depends`) để test dễ dàng thay bằng `InMemoryUserRepository` và `FakeAuthService`.
- **CSDL tài khoản (T2):** triển khai `SQLiteUserRepository` chạy trên `tmp_path / "studio.db"` độc lập, không cần khởi tạo FastAPI app.
- **Dịch vụ xác thực (T2):** dùng thuật toán băm mật khẩu mạnh có salt (ví dụ `hashlib.scrypt` có sẵn trong thư viện chuẩn Python 3.12 — không cần thêm dependency ngoài làm lệch `uv.lock`!) và ký token bằng HMAC-SHA256 kèm `exp` + `jti` (hoặc bảng session trong SQLite).
- **Phân quyền sở hữu (T4):** cung cấp FastAPI dependency `require_resource_owner(resource_type)` kiểm tra `current_user.id == owner_id`, trả `401` nếu chưa đăng nhập, `404` nếu không tìm thấy, `403 FORBIDDEN_RESOURCE` nếu khác chủ sở hữu.

## 5. Quyết định phối hợp Tuần 2 (T2 Coordination)

- **Chữ ký khởi tạo router:** `create_auth_router(user_repo: UserRepository, auth_service: AuthService)` để tách biệt tầng HTTP với tầng lưu trữ và nghiệp vụ xác thực, giúp test độc lập bằng fake/in-memory.
- **Phân ranh giới module Backend:**
  - HTTP routes, HTTP dependencies, cookie và kiểm tra CSRF thuộc **Issue #3** (Phúc Lâm).
  - Bảng `users` SQLite và migration thuộc **Issue #4** (Anh Minh).
  - Dịch vụ xác thực thuần (`scrypt`, token, bảng phiên và thu hồi phiên) thuộc **Issue #5** (Trung Kiên).
  - Hợp đồng giao diện và contract test dùng chung thuộc **Issue #6** (Văn Phong).
- **Cookie & CSRF:** Sử dụng cookie `neuro_auth` tách biệt hoàn toàn với `neuro_session`; các request thay đổi trạng thái dùng cookie trên trình duyệt phải đi kèm cơ chế kiểm tra CSRF (header `X-NeuroStudio`).
- **Hợp đồng phía Frontend:** Kiểu dữ liệu `AuthClient`, chuẩn hóa lỗi và CSRF callback phía Web được quy định và đồng bộ tại **Issue #16** (Thế Dũng).

## 6. Luồng web đã tích hợp

Các đường dẫn trong bảng dưới đây dùng tiền tố `/api/v1`. Xem [hướng dẫn vận hành](WEB_ACCOUNTS.md) để chọn chế độ chạy và nguồn HTTPS.

### Khởi động và xác nhận phiên

1. `GET /session` đặt cookie `neuro_session` và trả `{token, version, accounts, has_account_cookie, email_enabled}`. Giá trị `token` dùng cho CSRF, không xác định chủ tài khoản. `has_account_cookie` chỉ giúp trình duyệt biết khi nào cần gọi `GET /auth/me` để xác thực lại.
2. Với trình duyệt, gửi cookie cùng nguồn và header `X-NeuroStudio` mang giá trị CSRF cho các yêu cầu ghi, kể cả đăng nhập và đăng ký. Sau đăng nhập hoặc đăng ký, xác nhận `GET /auth/me` trùng với người vừa đăng nhập trước khi tải dữ liệu. Giao diện không lưu `access_token` trong bộ nhớ trình duyệt lâu dài.
3. Các yêu cầu trong workspace gửi thêm `X-Neuro-Account` chứa ID đã xác nhận để phát hiện tab cũ. Máy chủ luôn lấy quyền từ phiên. ID khác với phiên hiện tại trả `401 ACCOUNT_CHANGED`. Không tự phát lại thao tác ghi dưới tài khoản khác.
4. Client HTTP độc lập có thể dùng `Authorization: Bearer <token>` trên các API tài khoản sau khi xác thực. Đăng nhập và đăng ký theo luồng bootstrap ở trên. Khi gửi cả cookie, yêu cầu ghi vẫn cần CSRF.

| Thao tác | Dữ liệu gửi | Kết quả |
|---|---|---|
| `PATCH /auth/me` | `{"display_name":"Mai Anh"}` | Thông tin người dùng và `expires_at` như `GET /auth/me` |
| `POST /auth/password` | `current_password`, `new_password` | `{"logged_out":true}`. Tăng phiên bản đăng nhập của tài khoản để kết thúc mọi phiên cũ |
| `GET /projects/{id}/versions` | — | Danh sách `revision`, `name`, `created` theo thứ tự mới nhất trước |
| `GET /projects/{id}/versions/{n}` | — | Bản ghi có cấu hình `project` tại phiên bản `n` |
| `POST /projects/{id}/versions/{n}/restore` | `{"revision":4}` nếu bản hiện tại là 4 | Tạo phiên bản 5 từ bản `n`. Trả 409 nếu bản hiện tại đã thay đổi |
| `POST /projects/{id}/clone` | Có thể gửi `{"name":"Bản thử"}` | Dự án mới thuộc phiên hiện tại, bắt đầu từ phiên bản 1 |
| `GET /account/export` | — | ZIP gồm cấu hình mới nhất của các dự án đang dùng và tiến độ học của người gọi |
| `POST /account/import` | Multipart với trường `file` chứa ZIP đã xuất | `created` là số dự án mới, `reconnect` là số dự án cần chọn lại dữ liệu. Chỉ ghi khi toàn bộ tệp hợp lệ |

Các tuyến tài khoản chỉ được cài khi bật `accounts`. Chế độ `--local` giữ cookie phiên trình duyệt và kiểm tra CSRF, dùng các bản ghi `owner_id IS NULL`. Cả hai chế độ đều có API dự án và phiên bản.

### Kết quả cần xử lý trên giao diện

| HTTP | Mã | Phản hồi phía client |
|---|---|---|
| 401 | `SESSION_REQUIRED` | Khởi tạo lại phiên trình duyệt sau khi máy chủ khởi động lại |
| 401 | `AUTH_REQUIRED`, `TOKEN_EXPIRED`, `TOKEN_INVALID` | Dỡ workspace cũ và yêu cầu đăng nhập |
| 401 | `INVALID_CREDENTIALS` | Báo lỗi đăng nhập chung |
| 403 | `CSRF_REJECTED`, `ORIGIN_REJECTED`, `HOST_REJECTED` | Kiểm tra phiên và URL của ứng dụng |
| 403 | `FORBIDDEN_RESOURCE`, `LOCAL_ONLY` | Tài nguyên thuộc người khác hoặc thao tác dành cho người vận hành máy |
| 403 | `EMAIL_VERIFICATION_REQUIRED` | Giữ phiên để xác minh, gửi lại thư hoặc sửa địa chỉ email |
| 413 | `STORAGE_LIMIT` | Mở Tài khoản để xem số byte và số tệp, chọn nhóm muốn dọn |
| 429 | `JOB_LIMIT_REACHED` | Xem hàng đợi, chờ hoặc hủy tác vụ của mình |
| 503 | `WORKER_UNAVAILABLE` | Giữ dự án, kiểm tra trạng thái và gửi lại sau khi dịch vụ CPU sẵn sàng |
| 404 | `NOT_FOUND` | Không tìm thấy bản ghi hoặc phiên bản đã chọn |
| 409 | `REVISION_CONFLICT` | Tải lại bản mới hoặc lưu bản nháp thành bản sao |
| 409 | `USER_ALREADY_EXISTS` | Hiển thị lỗi ở trường `username` hoặc `email` nếu phản hồi có `field` |
| 422 | `VALIDATION_ERROR`, `INCORRECT_PASSWORD`, `PASSWORD_UNCHANGED` | Yêu cầu sửa dữ liệu nhập, ưu tiên trường được chỉ định |

Máy chủ lọc dự án và lượt chạy trong SQLite trước khi xếp thứ tự và giới hạn. `GET /runs` trả tối đa 200 lượt gần nhất của người gọi. Danh sách này bỏ qua `spec`. Riêng tác vụ `offline_bundle` có trường `profile` (`tabular`, `analysis` hoặc `cpu`) ghi nhận lựa chọn lúc tạo bộ cài. Bản ghi chi tiết, sự kiện SSE, CSV, tệp tải xuống, thao tác hủy, tiếp tục, đánh giá và xuất đều yêu cầu quyền của chủ lượt chạy. Dữ liệu học dùng khóa theo tài khoản và bài học.

### Hạn mức tác vụ

`GET /api/v1/system/status` trả thêm `queue` với dạng `{"active": 1, "limit": 3}` cho tài khoản hiện tại hoặc `null` khi chạy cục bộ. Số tác vụ tính cả yêu cầu hủy và dừng chưa kết thúc. Khi hết chỗ, yêu cầu tạo tác vụ trả HTTP 429 với `code=JOB_LIMIT_REACHED` và `detail`. Gửi lại cùng yêu cầu với cùng khóa idempotency hợp lệ vẫn trả về lượt chạy cũ. Chờ tác vụ kết thúc hoặc hủy trước khi gửi yêu cầu mới.

### Giới hạn xác thực

Chế độ tài khoản giới hạn trong cửa sổ trượt 60 giây theo địa chỉ máy khách mà ASGI nhận được. Mỗi địa chỉ có 5 lần đăng ký, 10 lần đăng nhập và 5 lần đổi mật khẩu. Tổng cộng tối đa 120 yêu cầu thuộc ba nhóm này cho mỗi tiến trình trong 60 giây. Tính cả yêu cầu hợp lệ và lỗi kiểm tra biểu mẫu. Khi bị giới hạn, máy chủ trả HTTP 429, `code=AUTH_RATE_LIMITED` và `Retry-After` theo giây. Trạng thái ở bộ nhớ, đặt lại khi khởi động.

### Kích thước yêu cầu

Với thao tác ghi, máy chủ kiểm tra `Content-Length` nếu có và đếm byte thực nhận trong khi xử lý. Giới hạn cho `/api/v1/auth/` là 16 KiB. Các yêu cầu ghi khác có giới hạn tổng 110 MiB, gồm cả thông tin phân tách và các trường của multipart. Các giới hạn riêng theo loại tệp vẫn áp dụng. Vượt giới hạn tổng trả HTTP 413 với `code=REQUEST_TOO_LARGE`. Chế độ tài khoản yêu cầu phiên hợp lệ trước khi đọc nội dung multipart.

`GET /api/v1/system/status` có thêm `worker_mode` với giá trị `process` hoặc `docker-cpu`. Xem [hướng dẫn Docker CPU](DOCKER_CPU.md) về tác vụ và dữ liệu được hỗ trợ.

### Email, tài khoản và dung lượng

Khi `email_enabled` là true, đăng ký bắt đầu bước xác minh. Dùng `GET /auth/me` để đọc `user.email_verified`. Chỉ mở workspace khi đã xác minh. Các tuyến gửi lại, đổi địa chỉ, xác minh và đặt lại mật khẩu dùng liên kết một lần. Xem [payload, thời hạn và luồng xử lý](WEB_ACCOUNTS.md#email-và-khôi-phục). `POST /auth/sign-out-all` và `POST /auth/close-account` cũng có trong chế độ tài khoản khi không cấu hình SMTP.

- `GET /account/storage` trả `bytes`, `files`, `limit_bytes`, `limit_files`, `reserved_bytes`, `reserved_files`, `categories`, `busy`, `pending` và `actions`. Mỗi nhóm dọn có `count` và `confirmation`.
- `POST /account/cleanup` nhận `target` là `trash`, `runs` hoặc `unused` và `confirmation` từ báo cáo mới nhất của chính người dùng. Trả 409 khi tài khoản còn tác vụ hoặc danh sách cần dọn đã đổi. Sau khi thành công trả lại báo cáo mới. Luôn xác nhận với người dùng trước khi xóa.

### Tình trạng vận hành

`GET /api/v1/system/status` trả `worker_service=true` khi dùng broker riêng. `engine_ready` trong chế độ này phản ánh khả năng nhận tác vụ. Khi web `--production` mất broker, yêu cầu tính toán mới nhận HTTP 503 và `Retry-After: 10`. Vẫn có thể xem và lưu dự án.

Hai probe nằm **ngoài** tiền tố `/api/v1`, dùng Host đã cấu hình, không tạo phiên. Mẫu Nginx chỉ cho phép gọi từ loopback. `GET /health/live` trả 200 nếu tiến trình phản hồi. `GET /health/ready` kiểm tra các phụ thuộc theo [tài liệu vận hành](PRODUCTION.md) và trả 200 `{"status":"ok"}` hoặc 503 `{"status":"unavailable"}`. Cả hai đặt `Cache-Control: no-store`.

### Tra cứu khôi phục local

`POST /api/v1/system/restore-file` trả thêm `operation_id` ngẫu nhiên, tách khỏi token tải tệp. Client lưu mã và hạn dùng theo kho trước khi xác nhận. Gửi `POST /api/v1/system/restore-file/{token}/confirm?operation_id=...` dùng cùng mã để nhận cùng tác vụ khi gửi lặp. Mã khác token hoặc kho bị từ chối.

`GET /api/v1/system/restore-file/operations/{operation_id}` chỉ đọc, trả `id`, `state`, tên thư mục `folder` và cờ `restored`. Liên kết nằm trong giao dịch tạo job, tồn tại qua khởi động lại. Mã tra cứu không cho phép xác nhận hay hủy. Khi không đọc được trạng thái, trình duyệt giữ mã và cho thử tra cứu lại. Không tải lại ZIP hoặc tự xác nhận. Giao diện cũ vẫn có thể gửi confirm không có query và đọc lịch sử tác vụ.

### Trạng thái cài đặt local

`GET /api/v1/system/status` giữ `queue` cho hạn mức tài khoản. Trong local, `queue` có thể là null; `local_active_jobs` đếm tất cả job chưa kết thúc trong phạm vi kho/owner, không bị giới hạn 200 mục lịch sử. Tài khoản trả null cho trường local này.

`installation_profile` là tabular/analysis/cpu đọc từ OFFLINE_MANIFEST.json của **chính package đang chạy**, khi nền tảng và Build ID/content hash khớp; không đọc manifest từ thư mục hiện hành hay engine.json của kho. Thiếu/không khớp thì null. `engine_profile` vẫn mô tả môi trường huấn luyện đang chọn và có thể thay đổi riêng. UI đối chiếu receipt với installation_profile, không với engine_profile. Trường khớp không thay thế kiểm tra chữ ký phát hành; tài khoản không nhận profile máy local.

### Kế hoạch AutoML local

`POST /api/v1/local/automl/plan` nhận `source_run`, `families`, `metric`, `folds`, `candidates` và `budget_seconds`. Nguồn phải là lượt train scikit-learn hoàn tất, có manifest và hash dữ liệu cùng hash split. Chỉ hỗ trợ CSV, Iris và Diabetes. Xem trước không tạo job.

Phân loại hỗ trợ LogisticRegression, DecisionTree, RandomForest và metric accuracy_mean hoặc macro_f1_mean. Hồi quy hỗ trợ Ridge, DecisionTreeRegressor, RandomForestRegressor và metric r2_mean hoặc neg_rmse_mean. Cả bốn chọn giá trị lớn hơn. Số fold từ 2–5, ngân sách 10–600 giây, 2–12 ứng viên với ít nhất một ứng viên mỗi họ.

Kết quả schema 1 chứa danh sách ứng viên qua registry, thứ tự cố định theo seed, số lần fit tối đa và plan_hash. Thay ngân sách, cấu hình nguồn hoặc bản dựng làm mất hiệu lực hash. Worker sẽ kiểm tra nội dung CSV, split đã lưu và các nhóm trùng trước khi fit. Các mã từ chối gồm AUTOML_SOURCE, AUTOML_MANIFEST, AUTOML_TASK, AUTOML_FAMILIES và lỗi schema đầu vào.

[Ví dụ JSON schema 1](reports/automl-contract-v1.json) chứa yêu cầu xem trước, phản hồi, yêu cầu gửi chạy và báo cáo thật trên CSV tổng hợp cho phân loại và hồi quy với ba tập chia sẵn. ID chỉ thuộc kho thử đã hủy; muốn gọi API phải thay bằng lượt nguồn của kho hiện tại và lấy `plan_hash` mới. Ví dụ còn có báo cáo hết giờ, hủy, gián đoạn và phiên kết thúc nhưng toàn bộ ứng viên thất bại (`best=null`).

| HTTP | `code` / `detail` | Cách xử lý |
|---|---|---|
| 422 | Lỗi schema với vị trí trường trong `detail` | Sửa kiểu, biên, metric, họ mô hình hoặc bỏ trường lạ; không có job mới. |
| 422 | `INVALID_INPUT` / `AUTOML_SOURCE`, `AUTOML_MANIFEST`, `AUTOML_TASK`, `AUTOML_FAMILIES` | Chọn lượt train bảng hoàn tất có manifest hợp lệ và các họ/metric phù hợp. |
| 404 | `NOT_FOUND` | Lượt nguồn không thuộc kho đang dùng hoặc không tồn tại. |
| 403 | `LOCAL_ONLY` | AutoML này chỉ dùng trong kho local; không chuyển sang worker tài khoản. |
| 409 | `REVISION_CONFLICT` / `AUTOML_PLAN_CHANGED` | Lấy và xác nhận kế hoạch mới; không gửi lại hash cũ. |
| 409 | `REVISION_CONFLICT` / `AUTOML_PARTIAL_CONFIRMATION` | Đọc cảnh báo và xác nhận dùng báo cáo một phần. |
| 422 | `INVALID_INPUT` / `AUTOML_REPORT_SCHEMA`, `AUTOML_CANDIDATE_INCOMPLETE` | Đọc lại báo cáo; không sao chép ứng viên thiếu fold hoặc sai schema. |

Lỗi lặp họ xuất hiện trong lỗi schema của `PlanInput`. Xem trước chỉ kiểm metadata và cấu hình; việc đọc toàn bộ dữ liệu, kiểm dấu kiểm nội dung, độ phủ split, nhóm trùng và khả năng lập đủ fold diễn ra trong worker trước fit. Không coi xem trước thành công là bảo đảm đủ ngân sách để chạy mọi fit.

### Chạy AutoML và đọc báo cáo

`POST /api/v1/local/automl/jobs` nhận ý định xem trước, `plan_hash` và `idempotency_key`. Server tính lại kế hoạch. Cùng khóa và ý định trả cùng job, khác ý định trả 409. AutoML chỉ chạy local, không thuộc danh sách task cho phép của worker tài khoản.

Worker kiểm hash nội dung, hash và độ phủ split đã lưu. Fold chỉ dùng tập train gốc, nhóm đặc trưng trùng luôn đi cùng nhau. Mỗi fold tạo pipeline mới, chạy một luồng CPU. Báo cáo schema 1 ở result của job, được ghi nguyên tử trước fit và sau từng fold, chứa hash fold, số mẫu, điểm, thời gian và phiên bản thư viện. Không chứa chỉ số dòng hoặc dữ liệu gốc. Chỉ ứng viên đủ fold và điểm hữu hạn được xếp hạng. Hòa điểm giữ thứ tự kế hoạch. reason phân biệt COMPLETED, BUDGET_EXHAUSTED, CANCELLED, FAILED và INTERRUPTED. Sau khi thu hồi worker bị kẹt, supervisor chốt lý do kết thúc và đánh dấu ứng viên đang chạy là PARTIAL, giữ nguyên fold hoàn tất và best đủ điều kiện. Trạng thái job hết timeout vẫn là FAILED với lỗi TIMEOUT; lý do báo cáo là BUDGET_EXHAUSTED. Một phiên COMPLETED vẫn có thể có best=null nếu mọi ứng viên thất bại.

### Bản sao cấu hình AutoML

`POST /api/v1/local/automl/jobs/{id}/copy` nhận candidate_id, name, idempotency_key và allow_partial. Chỉ nhận ứng viên hoàn tất đủ fold, có điểm hữu hạn trong kế hoạch gốc của một job đã dừng. Báo cáo một phần cần allow_partial=true. Server kiểm lại nguồn, nội dung dữ liệu và tham số qua registry.

Dự án mới và biên nhận local_project_copies được tạo trong cùng giao dịch SQLite. Gửi lại cùng ý định trả cùng ID. Đổi tên hoặc ứng viên với cùng khóa trả 409. Không sao chép fitted pipeline, không tạo train hay đánh giá test. Bảng biên nhận được tạo khi dùng lần đầu. Kho cũ vẫn đọc được và bản cài cũ bỏ qua bảng bổ sung.
