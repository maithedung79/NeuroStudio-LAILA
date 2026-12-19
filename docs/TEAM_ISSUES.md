# Bàn giao công việc nhóm LAILA · 17/12/2026

> Mốc mới nhất 19/12: #198 đã merge tại `5dc1c58`, gồm cả #200/#199; 18 issue lỗi đã đóng. [PR #201 và bằng chứng #133/#134/#142–#144](ACCEPTANCE_133_144_20261219.md) là đợt tiếp theo. Giữ các mốc cần máy thật/người mới/staging mở theo báo cáo; các trạng thái phía dưới là lịch sử.

> Cập nhật 19/12/2026: bản tích hợp #198 đã nhận #200 và giữ các sửa engine/nâng cấp. Xem [trạng thái hiện tại và đối chiếu 34 issue](INTEGRATION_STATUS_20261219.md) trước các mốc lịch sử bên dưới.

**#199:** bản sửa và kiểm thử nằm trên `fix/199-codex-restore-shell-path`, xem [báo cáo](RESTORE_SHELL_ARGUMENTS_199.md). Chưa merge/đóng issue; không đổi phân công.

Xem [bàn giao](HANDOFF.md) và [hướng dẫn tiếp quản](HUONG_DAN_TIEP_QUAN.md). Đã gộp các thay đổi Local và Web của #76, #92 cùng #105–#107. Đối chiếu các mục cần nghiệm thu thực tế của #49 và #108 trước khi đóng. Các mục tiếp theo ghi lại lịch sử công việc.

## Review PR #47

Đã sửa đường nhân bản bỏ qua bước lưu ở `c5604d1`. Bài thử trình duyệt kiểm tra cả lần lưu tiếp tục thất bại và lần nhân bản thành công sau khi có kết nối. Xem [bàn giao](HANDOFF.md).

## Cài đặt Windows và khôi phục bản nháp

Bổ sung hộp thoại khôi phục riêng cho bản cá nhân. Các tab không tự ghi đè bản sửa của nhau. Không đọc bản nháp khi mở tài khoản.

## Khởi động bản cá nhân · 15/12/2026

GitHub đã đóng #30 và bảy issue chung. Không còn issue mở khi bắt đầu đợt này. Thêm bài thử cài mới CPU cho cả hai hệ điều hành trong CI.

## Bàn giao trước khi gộp PR #42 · 15/12/2026

Đã xóa vĩnh viễn #3, #24, #25, #26, #27, #28 và #29 theo xác nhận của chủ dự án sau khi kiểm thử đạt. GitHub không còn các số này trong danh sách tất cả trạng thái. Tại thời điểm trước khi gộp, còn tám issue mở gồm #30, #38, #39, #41 và #43–#46. Bảng bên dưới lưu ghi nhận đóng góp và vị trí mã. Số lượng issue ở các mốc cũ là lịch sử.

## Tích hợp công việc nhóm sau `bb16102` · 15/12/2026

- #3 kiểm tra factory trong tiến trình Python mới khi không có triển khai repository và service. Các bài dùng fake kiểm tra bốn endpoint.
- #24 kiểm tra trên wheel với Chromium, form đổi tab, chặn gửi trùng và chờ xác nhận phiên qua /me. Mốc này không sửa giao diện.
- #25 bổ sung hai trường hợp giao dịch bị ngắt, có hoặc chưa có bảng users. Với bảng có sẵn, đối chiếu toàn bộ SQL dump trước và sau lỗi rồi nâng cấp lại.
- #26–#29 dùng chung một kịch bản FastAPI/SQLite ở `test_session_ownership_across_clone_pagination_and_logout`. Hai tài khoản tạo và nhân bản dự án, kiểm tra quyền trên dự án và lượt chạy trùng ID, lọc trước khi phân trang, kiểm tra dữ liệu NULL và phiên còn lại sau đăng xuất. Router mẫu chỉ có trong bài thử.

## Diễn tập cô lập · 15/12/2026

Đầu mã `3074371` đã qua CI Ubuntu và Windows. #38, #39, #41 đã thử hai tab, xung đột 409, nhập lại ZIP và tách tài khoản. #43 đã thử mất broker, hủy và phục hồi với Docker. #44 đã thử 413 và dọn tệp có xác nhận. #45 đạt với cả STARTTLS và TLS trực tiếp cục bộ. #46 đã có kịch bản ENOSPC lặp lại được ở [tests/ops/disk_full.py](../tests/ops/disk_full.py), nâng cấp và phục hồi bằng wheel. Còn thiếu bằng chứng triển khai trên máy đích như [báo cáo](WEB_TEST_REPORT.md).

## Kiểm tra bản cài và CI sau `905cf46`

#3, #25–#29 đạt 34 bài tập trung. #24, #30 và #39 đạt 42 bài Node trên cả Node 22 và 24. Kiểm thử form trên Chromium đã qua gửi trùng, chuyển tab và xác nhận phiên. #46 có thêm bước kiểm tra tự động trong CI.

## Sao lưu ngoại tuyến sau `17495e1` · #46

Rà lại 15 issue mở trong các bảng dưới. PR #42 mở, chưa có review hoặc luồng nhận xét review. [CI đầu phiên](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49441634027) đạt. #46 bổ sung kiểm thử lỗi quyền khi duyệt dữ liệu và thử lại sau khi cấp quyền đọc. Chưa có máy đích được ủy quyền.

## Kiểm tra lại ngày 15/12/2026

Cả 15 issue trong bảng vẫn mở để chờ duyệt. Mốc `e11db86` đã có kiểm thử cho trường hợp hủy khi đang khởi động và chặn phục hồi vào thư mục vừa được ứng dụng khác mở. Đã chạy 186 bài Python trên Linux có Docker và broker thật. [Hướng dẫn bàn giao](HUONG_DAN_TIEP_QUAN.md) và [prompt sao chép](NEXT_AGENT_PROMPT.md) dùng cùng nhánh với PR #42.

## Kiểm tra ngày 14/12/2026

Đã kiểm tra 15 issue mở, PR #40 và #42. [Bản kiểm tra CI tại `f3347bb`](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/49323276214) đạt trên Ubuntu và Windows. Chạy lại 34 bài Python tập trung cho phần việc của nhóm, 42 bài Node và Vite. Chromium, Firefox và WebKit đã qua `auth_handoff.py`, `queue_journey.py`, `web_journey.py` và `account_lifecycle.py --production`. Xem [báo cáo](WEB_TEST_REPORT.md). Các bài cần Docker được chạy riêng trên Linux.

| Issue | Điểm kiểm tra tích hợp |
|---|---|
| #38 | `api.py`, `storage.py`, `supervisor.py`, `tests/test_account_workspace.py`. Hai chủ sở hữu và kho NULL riêng. |
| #39 | `SessionGate.tsx`, `AccountSettings.tsx`, `WorkspaceNav.tsx`. Giao diện hai ngôn ngữ, bàn phím, ba chiều rộng, đổi phiên và hết hạn. |
| #41 | `project_routes.py`, `account_data.py`. Tìm kiếm, clone, xem và khôi phục lịch sử, 409 giữa hai cửa sổ, tải và nhập lại ZIP. |

### Nhóm vận hành mở rộng

Nhánh của PR #42 đã bao gồm #40. CI tại mốc bàn giao đạt. Đã đối chiếu 11 issue mở trước khi tạo các đầu việc #43–#46. Chạy lại 34 bài tập trung và 38 bài Node thành công. Các đầu việc bổ sung giữ nguyên phân công và các nhánh cá nhân.

| Issue | Hạng mục | Điểm kiểm tra |
|---|---|---|
| #43 | Tách dịch vụ Docker | `broker.py`, `broker_client.py`, `isolated.py`, `transport.py`, `tests/test_worker_broker.py`, [tài liệu](DOCKER_CPU.md) |
| #44 | Dung lượng và dọn dữ liệu | Đã có `quota.py`, `personal_data.py`, `StoragePanel.tsx`, 7 bài trong `tests/test_account_storage.py`. Dọn cần xác nhận đúng danh sách và không có tác vụ đang chạy. |
| #45 | Email, mật khẩu, đóng tài khoản | API và các kiểm thử SQLite ở `auth/lifecycle.py`, `auth/email_actions.py`, `auth/mailer.py` và `tests/test_account_lifecycle.py`. Đã nối giao diện trong `EmailFlow.tsx`, `SessionGate.tsx`, `SessionControls.tsx` và kiểm tra bằng `tests/browser/account_lifecycle.py` qua HTTPS. |
| #46 | Cài đặt và kiểm thử | [Cấu hình triển khai](PRODUCTION.md), `operations.py`, `worker_limits.py`, `tests/test_production.py`, [báo cáo](WEB_TEST_REPORT.md) |

## Đối chiếu từng người

| Issue | Người phụ trách trên GitHub | Phần có trên nhánh tích hợp | Commit bổ sung |
|---|---|---|---|
| #3 | Võ Trần Phúc Lâm | Factory bốn endpoint, kiểm tra cookie/Bearer và CSRF bằng fake. `/me` từ chối tab có ID tài khoản khác phiên như `/logout`. PR #40 đã có trong lịch sử ở `d3691a6`. | `b19c11d` |
| #24 | Trần Tuấn Khang | Form VI/EN, chặn gửi trùng, bỏ kết quả cũ khi đổi tab. | `b9b9d46` |
| #25 | Trần Anh Minh | Migration DB mới, cũ và DB có cả dữ liệu NULL và có chủ. Kiểm tra khóa ngoại, chỉ mục, chạy lặp, rollback. [Sao lưu và khôi phục](WEB_ACCOUNTS.md). | `1b90794` |
| #26 | Phạm Đình Trung Kiên | Dependency FastAPI nhận repository có cả `get_owner_id` và `exists`. Kiểm tra hai endpoint ví dụ bằng fake và tài khoản thật. | `1b90794` |
| #27 | Lê Văn Phong | Hai TestClient, AuthService và SQLite thật. Cả hai đăng ký, đăng nhập lại, kiểm tra /me và logout độc lập. Có kiểm tra phiên qua khởi động lại. | `b19c11d` |
| #28 | Võ Trần Phúc Lâm | Lọc danh sách theo phiên trước phân trang. Fake và SQLite thật với ID trùng giữa hai loại tài nguyên. Không thay hợp đồng danh sách hiện tại. | `3f5bcea` |
| #29 | Bùi Chiến Thắng | Interface ProjectWriter, fake bộ nhớ và SQLite. SAVEPOINT bảo vệ cặp dự án và phiên bản đầu kể cả khi bên gọi bắt lỗi rồi tiếp tục giao dịch. | `1dc51b8` |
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

Chạy từ gốc repo sau khi cài theo [HANDOFF.md](HANDOFF.md). 42 bài dưới đây đã đạt.

```bash
uv run --no-sync pytest -q tests/test_auth_routes.py tests/test_auth_repository.py tests/test_owner_guard.py tests/test_week4_auth_integration.py tests/test_ownership_migration.py tests/test_owned_lists.py tests/test_project_writes.py
```

## Form và điểm khởi động

- #24 · Tuấn Khang và [#30 · Thế Dũng](https://github.com/maithedung79/NeuroStudio-LAILA/issues/30). Form nhận AuthClient từ bootstrap. Khi đổi tab trước khi nhận phản hồi, hủy fetch và bỏ kết quả cũ kể cả khi client bỏ qua tín hiệu. Sau khi máy chủ đã gửi cookie, giữ khóa đến khi xác nhận bằng /me. Hủy fetch không hoàn tác thao tác mà máy chủ đã ghi.
- `tests/browser/auth_handoff.py` mô phỏng riêng phản hồi đăng nhập chậm, sau đó đăng ký thật với SQLite và giữ lại bước /me để kiểm tra. Đã qua kiểm tra gửi hai lần, đổi tab, phản hồi đến muộn và xác nhận phiên. Xem [desktop](../assets/screenshots/accounts/login-desktop.png), [mobile](../assets/screenshots/accounts/register-mobile.png). Lỗi HTTP và mất mạng được kiểm tra trong `tests/browser/web_journey.py`.
- Chạy `npm test --prefix apps/web` và `npm run build --prefix apps/web`, cài lại wheel theo [WEB_TEST_REPORT.md](WEB_TEST_REPORT.md), sau đó chạy `python tests/browser/auth_handoff.py --python .venv-wheel/bin/python --chromium /usr/bin/chromium`.

## Thứ tự tiếp nhận

1. Fetch origin, xác định HEAD và so sánh với main. Chạy kiểm thử tập trung ở trên. Xem diff từ `e5350d3` để phân biệt phần có sẵn và phần bổ sung.
2. Khi có PR của nhóm, đối chiếu từng tiêu chí với bảng trên và giữ ghi nhận tác giả. Không áp dụng lại nguyên nhánh nếu đã có cùng thay đổi. Chủ repo quyết định việc gộp hoặc đóng issue.
3. Đối chiếu các mốc #43–#46 ở đầu tài liệu và ưu tiên việc còn thiếu trong [bàn giao hiện tại](HANDOFF.md). Các mục lịch sử ghi tình trạng tại thời điểm của từng commit.

## Prompt tiếp tục

Mở [NEXT_AGENT_PROMPT.md](NEXT_AGENT_PROMPT.md) và sao chép khối văn bản. Prompt yêu cầu lấy đầu nhánh mới nhất trước khi sửa.
