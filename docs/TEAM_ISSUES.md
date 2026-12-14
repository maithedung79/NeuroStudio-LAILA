# Bàn giao công việc nhóm LAILA · 14/12/2026

Nhánh tích hợp `feat/38-codex-account-workspace`. Mốc bắt đầu đợt này là `e5350d3`. Đã đối chiếu 11 issue mở trên GitHub. Trạng thái mở khác với mức độ hoàn thành trên nhánh. Không đóng issue, không thay người phụ trách, không push nhánh cá nhân hoặc merge main.

## Tiếp nhận sau mốc `7731c5c`

Nhánh của PR #42 đã bao gồm #40. CI tại mốc bàn giao đạt. Đã đối chiếu 11 issue mở trước khi tạo các đầu việc #43–#46. Chạy lại 34 bài tập trung và 38 bài Node thành công. Các đầu việc bổ sung giữ nguyên phân công và các nhánh cá nhân.

| Issue | Hạng mục | Điểm kiểm tra |
|---|---|---|
| #43 | Tách dịch vụ Docker | `broker.py`, `broker_client.py`, `isolated.py`, `transport.py`, `tests/test_worker_broker.py`, [tài liệu](DOCKER_CPU.md) |
| #44 | Dung lượng và dọn dữ liệu | Đã có `quota.py`, `personal_data.py`, `StoragePanel.tsx`, 7 bài trong `tests/test_account_storage.py`. Dọn cần xác nhận đúng danh sách và không có tác vụ đang chạy. |
| #45 | Email, mật khẩu, đóng tài khoản | API và các kiểm thử SQLite ở `auth/lifecycle.py`, `auth/email_actions.py`, `auth/mailer.py` và `tests/test_account_lifecycle.py`. Đã nối giao diện trong `EmailFlow.tsx`, `SessionGate.tsx`, `SessionControls.tsx` và kiểm tra bằng `tests/browser/account_lifecycle.py` qua HTTPS. |
| #46 | Cài đặt và kiểm thử | Bổ sung vào [báo cáo](WEB_TEST_REPORT.md) |

## Đối chiếu từng người

| Issue | Người phụ trách trên GitHub | Phần có trên nhánh tích hợp | Commit bổ sung |
|---|---|---|---|
| [#3](https://github.com/maithedung79/NeuroStudio-LAILA/issues/3) | Võ Trần Phúc Lâm | Factory bốn endpoint, kiểm tra cookie/Bearer và CSRF bằng fake. `/me` từ chối tab có ID tài khoản khác phiên như `/logout`. PR #40 đã có trong lịch sử ở `d3691a6`. | `b19c11d` |
| [#24](https://github.com/maithedung79/NeuroStudio-LAILA/issues/24) | Trần Tuấn Khang | Form VI/EN, chặn gửi trùng, bỏ kết quả cũ khi đổi tab. | `b9b9d46` |
| [#25](https://github.com/maithedung79/NeuroStudio-LAILA/issues/25) | Trần Anh Minh | Migration DB mới, cũ và DB có cả dữ liệu NULL và có chủ. Kiểm tra khóa ngoại, chỉ mục, chạy lặp, rollback. [Sao lưu và khôi phục](WEB_ACCOUNTS.md). | `1b90794` |
| [#26](https://github.com/maithedung79/NeuroStudio-LAILA/issues/26) | Phạm Đình Trung Kiên | Dependency FastAPI nhận repository có cả `get_owner_id` và `exists`. Kiểm tra hai endpoint ví dụ bằng fake và tài khoản thật. | `1b90794` |
| [#27](https://github.com/maithedung79/NeuroStudio-LAILA/issues/27) | Lê Văn Phong | Hai TestClient, AuthService và SQLite thật. Cả hai đăng ký, đăng nhập lại, kiểm tra /me và logout độc lập. Có kiểm tra phiên qua khởi động lại. | `b19c11d` |
| [#28](https://github.com/maithedung79/NeuroStudio-LAILA/issues/28) | Võ Trần Phúc Lâm | Lọc danh sách theo phiên trước phân trang. Fake và SQLite thật với ID trùng giữa hai loại tài nguyên. Không thay hợp đồng danh sách hiện tại. | `3f5bcea` |
| [#29](https://github.com/maithedung79/NeuroStudio-LAILA/issues/29) | Bùi Chiến Thắng | Interface ProjectWriter, fake bộ nhớ và SQLite. SAVEPOINT bảo vệ cặp dự án và phiên bản đầu kể cả khi bên gọi bắt lỗi rồi tiếp tục giao dịch. | `1dc51b8` |
| [#30](https://github.com/maithedung79/NeuroStudio-LAILA/issues/30) | Mai Thế Dũng | Bootstrap cấp client và CSRF cho form, xác nhận đúng tài khoản, giữ chế độ local. | `b9b9d46` |

Các issue tích hợp #38, #39 và #41 đã có trên nhánh trước đợt này. Đọc [HANDOFF.md](HANDOFF.md) cho mốc code, việc còn lại trước khi mở Internet và [WEB_TEST_REPORT.md](WEB_TEST_REPORT.md) cho kịch bản chạy lại. Các thay đổi nằm chung nhánh Codex theo yêu cầu của chủ dự án. Chưa tạo PR riêng cho từng thành viên. Kiểm tra thay đổi mới của nhóm và thảo luận trước khi gộp để tránh đưa cùng chức năng vào hai lần.

### Ma trận HTTP #26 trong chế độ tài khoản

| Endpoint mẫu trong test | Đúng chủ | Thiếu phiên | Khác chủ | Chủ NULL | Không tồn tại |
|---|---|---|---|---|---|
| GET /api/v1/example/project/{id} | 200 | 401 | 403 | 403 | 404 |
| GET /api/v1/example/run/{id} | 200 | 401 | 403 | 403 | 404 |

Các endpoint mẫu chỉ nằm trong `tests/test_owner_guard.py`. Thiếu phiên luôn trả 401 trước khi tra tài nguyên. Dữ liệu NULL thuộc chế độ local.

### Ví dụ đọc và ghi cho tuần 5

```python
# user do get_current_user cung cấp. ordered_ids giữ thứ tự nguồn.
from neurostudio.auth.owned_lists import session_page
ids, total = session_page(repo, user, "run", ordered_ids, offset=0, limit=20)

# store là CurrentWorkspace do FastAPI cấp, body đã kiểm tra bằng project_body.
created = store.create(body)
duplicate = store.clone(created["id"], name="Bản thử")
```

Không nhận chủ sở hữu từ JSON hay query. API danh sách hiện lọc trực tiếp bằng SQL trước LIMIT. `session_page` dành cho trường hợp nguồn trả về danh sách ID có sẵn. Không phân trang hai lần. Khi cần ghép nhiều thao tác ghi, dùng `store.connect(write=True)` rồi truyền cùng kết nối vào `create_project` và `clone_project`.

### Kết quả tích hợp

- Nhánh sau `1dc51b8` có 135 bài Python đạt khi đặt `NEUROSTUDIO_TEST_WORKER_IMAGE=neurostudio-worker:cpu`. Có một cảnh báo deprecation của Starlette/AnyIO. Image CPU đã có sẵn từ phiên trước, mã worker không thay đổi trong đợt này.
- Chromium toàn luồng trên wheel tại `b9b9d46` đã qua đăng nhập, khôi phục phiên, hết hạn, local, huấn luyện Iris và tải ZIP trên desktop và mobile. Không có lỗi JavaScript chưa xử lý hoặc HTTP 5xx. Các thay đổi backend sau đó được kiểm tra riêng trên SQLite và wheel mới.
- Ruff, 38 bài Node và build TypeScript/Vite đạt. Wheel cuối khớp mã nguồn và đã qua `auth_handoff.py` cùng `queue_journey.py`. Đã kiểm tra các liên kết tệp nội bộ. Chưa chạy Windows và GPU.

### Kiểm thử tập trung

Chạy từ gốc repo sau khi cài theo [HANDOFF.md](HANDOFF.md). 34 bài dưới đây đã đạt.

```bash
uv run --no-sync pytest -q tests/test_auth_routes.py tests/test_owner_guard.py tests/test_week4_auth_integration.py tests/test_ownership_migration.py tests/test_owned_lists.py tests/test_project_writes.py
```

## Form và điểm khởi động

- [#24 · Tuấn Khang](https://github.com/maithedung79/NeuroStudio-LAILA/issues/24) và [#30 · Thế Dũng](https://github.com/maithedung79/NeuroStudio-LAILA/issues/30). Form nhận AuthClient từ bootstrap. Khi đổi tab trước khi nhận phản hồi, hủy fetch và bỏ kết quả cũ kể cả khi client bỏ qua tín hiệu. Sau khi máy chủ đã gửi cookie, giữ khóa đến khi xác nhận bằng /me. Hủy fetch không hoàn tác thao tác mà máy chủ đã ghi.
- `tests/browser/auth_handoff.py` mô phỏng riêng phản hồi đăng nhập chậm, sau đó đăng ký thật với SQLite và giữ lại bước /me để kiểm tra. Đã qua kiểm tra gửi hai lần, đổi tab, phản hồi đến muộn và xác nhận phiên. Xem [desktop](../assets/screenshots/accounts/login-desktop.png), [mobile](../assets/screenshots/accounts/register-mobile.png). Lỗi HTTP và mất mạng được kiểm tra trong `tests/browser/web_journey.py`.
- Chạy `npm test --prefix apps/web` và `npm run build --prefix apps/web`, cài lại wheel theo [WEB_TEST_REPORT.md](WEB_TEST_REPORT.md), sau đó chạy `python tests/browser/auth_handoff.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium`.

## Thứ tự tiếp nhận

1. Fetch origin, xác định HEAD và so sánh với main. Chạy kiểm thử tập trung ở trên. Xem diff từ `e5350d3` để phân biệt phần có sẵn và phần bổ sung.
2. Khi có PR của nhóm, đối chiếu từng tiêu chí với bảng trên và giữ ghi nhận tác giả. Không áp dụng lại nguyên nhánh nếu đã có cùng thay đổi. Chủ repo quyết định việc gộp hoặc đóng issue.
3. Khi các tiêu chí đã đủ, tiếp tục ưu tiên tách Docker khỏi web, hạn mức đĩa, xác minh email và khôi phục mật khẩu theo [kế hoạch bàn giao](HANDOFF.md#việc-ưu-tiên-trước-khi-mở-internet).

## Prompt tiếp tục

> Tiếp quản repo maithedung79/NeuroStudio-LAILA, nhánh feat/38-codex-account-workspace. Đọc docs/TEAM_ISSUES.md và docs/HANDOFF.md, fetch và kiểm tra git status trước khi sửa. Đối chiếu từng tiêu chí #3, #24–#30 với HEAD và các PR mới. Giữ phần đã tích hợp, bổ sung phần thiếu, kiểm tra lại #38, #39, #41. Không sửa nhánh cá nhân, không đóng issue hay merge main. Chạy test, cập nhật hai tài liệu bàn giao và commit, push lên đúng nhánh tích hợp.
