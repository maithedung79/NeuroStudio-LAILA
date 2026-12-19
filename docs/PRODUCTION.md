# Vận hành LAILA trên một máy Linux


Cập nhật GPU: xem [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md) cho build targets, readiness nền, máy thuê, bộ nghiệm thu opt-in và phạm vi bằng chứng. Phần số liệu/lộ trình lịch sử bên dưới không thay thế nghiệm thu GPU thật.
Đây là cấu hình tham chiếu cho [#46](https://github.com/maithedung79/NeuroStudio-LAILA/issues/46). Các phép thử dùng dữ liệu giả, Nginx trên loopback và SMTP thử. Chưa phát hành lên Internet. Đọc [kết quả thực tế](WEB_TEST_REPORT.md), [hướng dẫn tài khoản](WEB_ACCOUNTS.md) và [dịch vụ CPU](DOCKER_CPU.md).

## Kiến trúc

```text
Trình duyệt ── HTTPS ── Nginx ── 127.0.0.1:8765 ── neurostudio --production
                                                         ├── SQLite + tệp riêng
                                                         ├── SMTP TLS
                                                         └── /run/laila-worker/worker.sock
                                                                      │
                                                            neurostudio-broker
                                                                      │
                                                           Docker CPU không mạng
```

Một tiến trình web quản lý một kho và một hàng đợi. Một broker phục vụ một web. Giữ SQLite trên ổ cục bộ có khóa tệp. Không tăng số worker Uvicorn hay ghép nhiều máy vào cùng thư mục. Cấu hình này chỉ hỗ trợ tác vụ bảng đã duyệt. Ảnh, âm thanh, NLP, mã tùy biến và GPU cần môi trường phù hợp khác. Giữ `neurostudio --local` trên loopback cho dữ liệu cũ chưa có chủ.

## Chuẩn bị bản cài

Trên máy dựng dùng Python 3.12, uv và Node theo CI. Chạy từ đầu nhánh tích hợp đã duyệt. Tạo môi trường mới cho từng phiên bản vì các wheel hiện có thể cùng số phiên bản. Kiểm tra SHA-256 của wheel và ghi lại ID image để quay lại đúng cặp đã kiểm thử.

```sh
npm ci --prefix apps/web --no-audit --no-fund
npm run build --prefix apps/web
uv build --wheel
uv export --locked --no-dev --no-emit-project -o web-requirements.txt
sha256sum dist/neurostudio-*.whl
bash packaging/worker/build.sh
docker image inspect --format='{{.Id}}' neurostudio-worker:cpu
```

Trên máy được phép thử, đặt wheel, tệp phụ thuộc và image đã kiểm tra vào nơi dành cho bản phát hành. Các ví dụ systemd dùng `/opt/laila/venv`. Nên liên kết đường dẫn này tới môi trường đã kiểm tra của phiên bản cụ thể trong lúc dừng dịch vụ.

```sh
uv venv --python 3.12 /opt/laila/venv
uv pip install --python /opt/laila/venv/bin/python --require-hashes -r web-requirements.txt
uv pip install --python /opt/laila/venv/bin/python --no-deps dist/neurostudio-*.whl
uv pip check --python /opt/laila/venv/bin/python
```

Web chỉ cần các phụ thuộc cơ sở. Image riêng mang theo thư viện học máy. Dùng tài khoản dựng được ủy quyền để tạo image. Tránh cấp quyền Docker cho tài khoản web.

## Danh tính và cấu hình dịch vụ

| Thành phần | Quyền cần có | Mẫu |
|---|---|---|
| Nginx | Đọc chứng chỉ và khóa máy chủ. Chuyển tiếp tới web loopback | [nginx-private.conf](nginx-private.conf) |
| `laila-web` | Nhóm chính `laila-web`, nhóm phụ `laila-workers`. Sở hữu `/var/lib/neurostudio` chế độ 0700. Không thuộc nhóm docker | [neurostudio-web.service](deploy/neurostudio-web.service) |
| `laila-broker` | Nhóm chính `laila-workers`, có quyền Docker. Tạo `/run/laila-worker` chế độ 0750, socket 0660. Không cần dữ liệu hoặc thư SMTP | [neurostudio-broker.service](deploy/neurostudio-broker.service) |

- Tạo hai người dùng hệ thống riêng, không đăng nhập tương tác. Tệp chương trình và các unit do quản trị viên sở hữu. Kiểm soát quyền nhóm Docker như quyền quản trị máy. Kiểm tra đường dẫn Docker, nhóm và socket trên máy đích.
- Mẫu dùng systemd có `LoadCredential` và Docker cgroup v2. Chép [web.conf.example](deploy/web.conf.example) thành `/etc/neurostudio/web.conf`, thay tên miền, cổng và nhà cung cấp thư. Dùng đường dẫn tệp mật khẩu `/etc/neurostudio/smtp-password` chỉ quản trị viên đọc, chế độ 0600. systemd cấp bản riêng lúc chạy. Với relay tin cậy không có mật khẩu, bỏ cả `NEUROSTUDIO_SMTP_USER`, `LoadCredential` và dòng `Environment` cấp tệp. TLS luôn bắt buộc. Xem [cấu hình email](WEB_ACCOUNTS.md#email-và-khôi-phục).
- Dùng đúng nguồn HTTPS gồm tên miền và cổng ngoài nếu khác 443. Không thêm đường dẫn. Đặt cấu hình Nginx trong `http {}`, thay tên miền, chứng chỉ và đường dẫn khóa. Mặc định chỉ nghe `127.0.0.1:8443`. Giữ web ở `127.0.0.1:8765`. Chỉ đổi địa chỉ lắng nghe Nginx khi đã xác nhận máy, quyền triển khai, tường lửa và DNS. Nginx thay tiêu đề chuyển tiếp, tắt ghi URL và giới hạn tải lên. Tách log vận hành với quyền hạn chế.
- Kiểm tra `nginx -t` và `systemd-analyze verify /etc/systemd/system/neurostudio-{web,broker}.service` trước khi chạy dịch vụ trên máy đích. Khởi động broker trước, sau đó web và proxy. Dừng theo thứ tự ngược lại để bảo trì. Đừng hạ mức bảo vệ nếu có lỗi.
- `--production` yêu cầu Linux, người dùng thường, loopback, nguồn HTTPS, SMTP và socket broker tuyệt đối ngoài kho dữ liệu. Chế độ này từ chối quyền Docker trực tiếp thường gặp. Kiểm tra quyền ở hệ điều hành vẫn bắt buộc.
- `--require-limits` trong unit broker chạy một container trống để kiểm tra cgroup v2, sau đó mỗi container tự xác nhận trước khi đọc dữ liệu. Yêu cầu tối đa 2 CPU, 2 GiB RAM, 128 tiến trình và không swap. Nếu kiểm tra thất bại, cấu hình bộ điều khiển cgroup v2, kiểm tra image rồi chạy lại. Docker chỉ nhận cờ chưa đủ để chứng minh giới hạn. Không bỏ cờ này trên máy phục vụ người dùng.

## Theo dõi và xử lý

Gọi từ cùng máy qua HTTPS với tên và chứng chỉ khớp. Không đưa thông tin đăng nhập vào probe.

```sh
curl --fail --silent --show-error --max-time 5 https://studio.example.org:8443/health/live
curl --fail --silent --show-error --max-time 5 https://studio.example.org:8443/health/ready
```

- `live` phản ánh khả năng trả lời HTTP của web. `ready` kiểm tra luồng điều phối, giao diện đã đóng gói, phiên bản SQLite, quyền ghi, đĩa trống ít nhất 250 MiB và broker. Broker kiểm tra image bằng Docker tối đa mỗi 5 giây. Đáp ứng 200 hoặc 503, không lộ người dùng hay đường dẫn. Proxy giới hạn probe trên loopback. Kiểm tra riêng việc gửi/nhận thư bằng hộp thư thử đã được phép.
- Nếu broker mất, người dùng vẫn có thể xem và lưu dự án. Yêu cầu tính toán mới nhận 503 `WORKER_UNAVAILABLE` với `Retry-After: 10`. Tác vụ đang xếp hàng chờ kết nối lại. Kiểm tra trạng thái tác vụ đang chạy trước khi gửi lại. Không tự chuyển sang chạy trên web. Tránh khởi động lại web liên tục chỉ vì lỗi dịch vụ phụ thuộc.
- Theo dõi thời gian chờ hàng đợi, lỗi 5xx, 413, 429, dung lượng đĩa, inode, RAM, CPU, số lần dừng do thiếu tài nguyên và tuổi bản sao lưu. Chừa đĩa cho SQLite WAL, tải tạm, kết quả, ZIP và phục hồi. Hạn mức từng tài khoản không thay cho giới hạn tổng của ổ đĩa.

## Sao lưu, nâng cấp và phục hồi

1. Dùng kho riêng cho mỗi lần diễn tập. Trước lần chuyển đổi thật, thông báo lịch bảo trì, dừng nhận việc, chờ hàng đợi rỗng, dừng web, sau đó dừng broker. Bảo đảm không còn ứng dụng mở kho. Chạy công cụ dưới danh tính có quyền đọc dữ liệu và ghi vào nơi sao lưu riêng. Tài khoản web qua HTTP không có API sao lưu máy.
2. Kiểm tra dung lượng ổ đĩa và inode cho tệp tạm, kho nén và bản giải nén. Dùng đĩa cục bộ có hỗ trợ hard link để công bố bản sao hoàn tất mà không ghi đè. Dùng tên mới cho mỗi lần. Ví dụ trong bash sau khi đã dừng dịch vụ.

```sh
umask 077
TOOL=/opt/laila/venv/bin/neurostudio-maintenance
ARCHIVE=/mnt/laila-backups/$(date -u +%Y%m%dT%H%M%SZ).zip
"$TOOL" backup --data-dir /var/lib/neurostudio --output "$ARCHIVE"
```

3. Ghi **SHA-256 từ kết quả lúc tạo** vào nơi tin cậy riêng. Bảo vệ, mã hóa và chuyển bản sao đến kho hạn chế truy cập, theo chính sách lưu giữ và xóa của tổ chức. ZIP chứa cơ sở dữ liệu, hàm băm mật khẩu, email và tệp của mọi tài khoản. Không gửi cho người dùng. Bản sao gồm `studio.db`, `datasets/`, `runs/`, `exports/`, `uploads/` và `settings.json` nếu có. Không chứa `.auth-key`, mật khẩu SMTP bên ngoài, chứng chỉ, môi trường Python, cache hay các bản sao lưu lồng nhau.
4. Dùng cùng wheel hoặc wheel mới tương thích để phục hồi vào thư mục chưa tồn tại. Thay `SHA256_DA_LUU` bằng giá trị đã lưu bên ngoài. Không tạo lại giá trị tin cậy từ một tệp vừa nhận.

```sh
"$TOOL" restore --archive "$ARCHIVE" --sha256 "$SHA256_DA_LUU" \
  --destination /var/lib/neurostudio-restored
```

5. Kiểm tra nhật ký lệnh, số tài khoản, dự án, lịch sử, dữ liệu và quyền của ít nhất hai tài khoản thử. File được kiểm tra SHA-256, SQLite chạy `quick_check` và `foreign_key_check`. Đường dẫn dữ liệu và kết quả được ánh xạ sang thư mục mới. Công việc chưa hoàn thành chuyển sang `INTERRUPTED`. Bản phục hồi vô hiệu hóa các phiên và liên kết email đang chờ. Người dùng đăng nhập lại, yêu cầu liên kết mới khi cần. Tôn trọng yêu cầu xóa tài khoản đã phát sinh sau thời điểm tạo bản sao trước khi cho phép truy cập lại.
6. Khởi động thử bằng kho đã phục hồi và đúng cặp wheel/image ở địa chỉ riêng. Chỉ chuyển cấu hình dịch vụ sang thư mục mới sau khi đối chiếu kết quả. Cập nhật cả `StateDirectory`, `--data-dir`, quyền sở hữu và các đường dẫn cấm ở broker. Giữ bản gốc nguyên vẹn trong thời hạn cho phép để quay lui.
   - **Đối chiếu Build ID giữa wheel, gói offline và phản hồi HTTP:** Mỗi bản dựng gắn một **Build ID** xác định tính theo nội dung gói (`build.build_id = <version>+<content_sha256[:12]>`), không cần mạng hoặc Git lúc chạy; chỉ gắn `git_sha` nếu dựng từ commit sạch. Kiểm tra qua `/api/v1/system/status`, `/api/v1/account/diagnostics`, hoặc trang **Về LAILA** trước và sau khi nâng cấp/quay lui để khẳng định bản cài thực sự thay đổi dù trùng `0.0.1b1`.
7. Khi cần quay về bản cũ, dùng đúng bản sao **trước nâng cấp** và wheel cũ. Bản trước có schema 1 sẽ từ chối schema 2. Các dự án cũ có chủ sở hữu NULL tiếp tục dùng trong `--local` trên loopback. Tệp ZIP cá nhân khác với bản sao hệ thống. Xem [phạm vi tệp cá nhân](WEB_ACCOUNTS.md#chọn-loại-tệp-cần-tải).

Công cụ ngoại tuyến giữ cùng khóa với launcher. Lệnh thất bại nếu web còn mở thư mục, đích đã tồn tại, sai SHA-256 hoặc SQLite không hợp lệ. Khi sao lưu cần dùng thư mục đích ngoài kho dữ liệu. Không dùng lệnh cho dữ liệu đang phục vụ. Bài diễn tập lặp lại được từ [báo cáo web](WEB_TEST_REPORT.md).

## Diễn tập hết chỗ khi sao lưu và phục hồi

Trên máy thử Linux có bubblewrap, chạy từ gốc kho. Đặt `NEW` là đường dẫn tuyệt đối tới Python 3.12 đã cài wheel. Lệnh tạo hai ổ RAM tạm chỉ thấy trong tiến trình thử. Đặt mã và wheel ngoài `/mnt` và `/run`.

```bash
bwrap --unshare-user --ro-bind / / --tmpfs /run --dev /dev --proc /proc \
  --size 16777216 --tmpfs /mnt --size 1048576 --tmpfs /mnt/small \
  "$NEW" -I tests/ops/disk_full.py
```

Kịch bản dùng kho giả trên ổ 16 MiB và tệp ngẫu nhiên 2 MiB. Cả hai lần ghi sang ổ 1 MiB phải báo `ENOSPC`. Kiểm tra đích sạch, nguồn và ZIP còn nguyên, sau đó thử lại trên ổ lớn hơn và đối chiếu SHA-256 tệp khôi phục. Mong đợi ba dòng `PASS`. Không làm đầy ổ thật để mô phỏng.

Nếu sao lưu báo lỗi đọc thư mục, kiểm tra quyền của tài khoản chạy lệnh với từng thư mục cha. Sửa quyền hoặc khôi phục khả năng đọc trước khi thử lại. Với ZIP tạo trước `905cf46`, so sánh danh sách dữ liệu với nguồn cùng thời điểm vì bản cũ có thể bỏ qua thư mục không đọc được mà vẫn báo thành công.

## Diễn tập tải đa tài khoản và sự cố tự động

Bổ sung cho bài `bwrap` ở trên, bộ [tests/ops/load_rehearsal.py](../tests/ops/load_rehearsal.py) và [tests/test_web2_rehearsal.py](../tests/test_web2_rehearsal.py) chạy lặp lại được trên kho tạm với dữ liệu giả, hộp thư bộ nhớ và loopback (không mở cổng công cộng, không gửi thư thật, không cấp quyền Docker cho web):

| Bài diễn tập | Lệnh chạy lại | Điều kiện xác nhận |
|---|---|---|
| Tải đa tài khoản đồng thời (tạo/lưu dự án, nhập CSV, train, SSE, xuất ZIP) | `uv run --no-sync python tests/ops/load_rehearsal.py --accounts 4 --iterations 3` | Xuất độ trễ lưu `p50`/`p95`, thời gian chờ hàng đợi `p50`/`p95`, `http_5xx == 0` |
| Mất `neurostudio-broker` giữa chừng & phục hồi | `uv run --no-sync python tests/ops/load_rehearsal.py --skip-load --skip-disk-rollback` | Đọc/lưu dự án giữ `200`, tác vụ mới trả `503 WORKER_UNAVAILABLE`, `0` lần fallback `subprocess.Popen` trên web, tự phục hồi về `200` |
| Giả lập đầy đĩa `ENOSPC` & nâng cấp/quay lui kho tạm | `uv run --no-sync pytest -q tests/test_web2_rehearsal.py tests/test_production.py tests/test_maintenance.py` | Đích lỗi sạch, giữ nguyên nguồn và SHA-256 ZIP, quay lui phiên bản dự án/tiến độ học và vô hiệu hóa cookie cũ |

Để kiểm tra quay lui giữa hai wheel, cài mỗi wheel cùng `httpx==0.28.1` cho `TestClient` trong một môi trường riêng. Đặt `NEW` và `OLD` trỏ tới hai tệp thực thi Python tương ứng rồi chạy trên kho tạm.

```bash
"$NEW" tests/ops/load_rehearsal.py --skip-load --skip-outage --legacy-python "$OLD"
```

`external_python_used` ghi nhận việc dùng tiến trình Python cho bước tạo và đọc lại kho cũ. `cross_build_verified` yêu cầu nội dung gói ứng dụng có SHA-256 khác nhau. `cross_wheel_verified` còn yêu cầu cả hai môi trường thực sự chạy mã đã cài từ wheel. Truyền cùng bản cài, kể cả qua hai đường dẫn khác nhau, vẫn kiểm tra khôi phục từng phiên bản dự án.

## Chỉ số vận hành, ngưỡng cảnh báo, mục tiêu RTO/RPO và sổ tay Game-day

Lệnh `neurostudio-maintenance check` chạy **chỉ đọc hoàn toàn** (dùng SQLite `?mode=ro`, không khóa ghi, không sửa `studio.db`, không mở qua HTTP và không xuất dữ liệu cá nhân/tên dự án/email). Khi bất kỳ ngưỡng nào vượt giới hạn, lệnh in JSON chi tiết ra stdout và trả mã thoát `2` để tích hợp `systemd` timer nội bộ:

```sh
/opt/laila/venv/bin/neurostudio-maintenance check \
  --data-dir /var/lib/neurostudio \
  --backup-dir /mnt/laila-backups \
  --worker-socket /run/laila-worker/worker.sock
```

Ví dụ unit & timer mẫu đi kèm tại [docs/deploy/](deploy/):
- Kiểm tra sức khỏe chỉ đọc mỗi 15 phút: [neurostudio-ops-check.service](deploy/neurostudio-ops-check.service) + [neurostudio-ops-check.timer](deploy/neurostudio-ops-check.timer)
- Sao lưu định kỳ & xoay vòng bản lưu giữ: [neurostudio-backup.service](deploy/neurostudio-backup.service) + [neurostudio-backup.timer](deploy/neurostudio-backup.timer)
- Dọn bản sao lưu hết hạn an toàn (luôn giữ bản hợp lệ mới nhất và tối thiểu `--min-keep`, bỏ qua bản hỏng khi đếm ngưỡng giữ):
```sh
/opt/laila/venv/bin/neurostudio-maintenance prune-backups \
  --backup-dir /var/backups/neurostudio --keep-days 14 --min-keep 3 --dry-run
```
### Diễn tập staging Linux (#110)

Chạy từ thư mục mã nguồn trên máy staging với tài khoản có quyền đọc kho, backup, thông tin tiến trình và truy cập socket broker. Cần systemd, bubblewrap, hai timer đã bật, Nginx và môi trường Python thử có LAILA, engine và httpx cùng phiên bản với triển khai. Đặt mã nguồn và Python ngoài `/mnt` và `/run`.

```bash
NEUROSTUDIO_STAGING_URL=https://studio.example.org:8443 \
NEUROSTUDIO_STAGING_PYTHON="$PWD/.venv/bin/python" \
bash scripts/staging_rehearsal.sh
```

Thay địa chỉ bằng tên miền trên chứng chỉ. Script kiểm tra PID và UID thực, cờ khởi động, quyền socket, dịch vụ, timer và hai phản hồi HTTPS. Broker chỉ mở socket sau khi kiểm tra giới hạn trong container. Phần ENOSPC dùng tmpfs riêng. Phép đo tải cuối chạy trên loopback với hộp thư giả.

Để kiểm tra SMTP thật qua Nginx, dùng tài khoản thử và hộp thư do nhóm vận hành kiểm soát. Yêu cầu đặt lại mật khẩu, đo thời gian đến khi nhận thư, kiểm tra đúng nguồn HTTPS và dùng liên kết một lần. Xác nhận lần dùng lại bị từ chối. Ghi SHA, phiên bản, thời gian, trạng thái và lỗi đã ẩn danh vào WEB_TEST_REPORT.md. Loại địa chỉ thư, token và URL khôi phục khỏi báo cáo.

```ini
# /etc/systemd/system/neurostudio-ops-check.timer
[Unit]
Description=Run LAILA read-only ops health check every 15 minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=15min
AccuracySec=1min

[Install]
WantedBy=timers.target
```

### Bảng ngưỡng cảnh báo mặc định

Khi chọn ZIP mới nhất, lệnh `check` bỏ qua mốc giờ không thể đổi sang UTC (`BACKUP_TIMESTAMP_INVALID`) hoặc đi trước đồng hồ kiểm tra quá 300 giây (`BACKUP_TIMESTAMP_FUTURE`). Điều chỉnh giới hạn bằng `--max-backup-clock-skew-seconds` hoặc `NEUROSTUDIO_OPS_MAX_BACKUP_CLOCK_SKEW_SECONDS`. Kiểm tra đồng bộ giờ trên máy tạo bản sao. Cảnh báo quá hạn vẫn dựa trên bản có thời gian hợp lệ gần nhất. Nếu mọi mốc giờ đều bị loại, `age_hours` là `null`.

| Chỉ số | Cờ CLI / Biến môi trường (`NEUROSTUDIO_OPS_*`) | Ngưỡng mặc định | Mã cảnh báo | Xử lý khuyến nghị |
|---|---|---|---|---|
| Toàn vẹn SQLite (`quick_check`, schema `2`) | Tự động (`--data-dir`) | `"ok"`, schema `"1"`/`"2"` | `DATABASE_MISSING`, `DATABASE_UNHEALTHY`, `DATABASE_SHM_PERMISSION`, `DATABASE_SNAPSHOT_UNAVAILABLE` | Khi chỉ có DB và WAL, lệnh đọc cả hai trên bản sao tạm riêng (`ro_wal_snapshot`). Nếu không tạo được bản sao ổn định, kiểm tra dung lượng thư mục tạm, chờ kho ổn định rồi thử lại. Giữ nguyên WAL để tránh bỏ sót tác vụ. |
| Độ sâu hàng đợi (`QUEUED`) | `--max-queue-depth` / `MAX_QUEUE_DEPTH` | `20` | `QUEUE_DEPTH_HIGH` | Kiểm tra tác vụ dài bất thường hoặc trạng thái broker |
| Thời gian chờ `p95` (giây) | `--max-wait-p95-seconds` / `MAX_WAIT_P95_SECONDS` | `300` | `QUEUE_WAIT_P95_HIGH` | Rà soát tải người dùng, `NEUROSTUDIO_CPU_SECONDS_DAILY` |
| Tỷ lệ tác vụ lỗi (cửa sổ 24h) | `--max-failure-rate` / `MAX_FAILURE_RATE` (+ `MIN_FAILURE_SAMPLES=5`) | `0.25` | `JOB_FAILURE_RATE_HIGH` | Kiểm tra log `neurostudio-broker` và container OOM/timeout |
| Tồn đọng `pending_removals` | `--max-pending-removals` / `MAX_PENDING_REMOVALS` | `10` | `PENDING_REMOVALS_HIGH` | Kiểm tra quyền tệp dưới `--data-dir` và dọn sau khởi động lại |
| Dung lượng đĩa trống (`MiB`) | `--min-free-mib` / `MIN_FREE_MIB` | `1024` | `DISK_SPACE_LOW` | Xóa image/log cũ ngoài kho, nhắc tài khoản dọn dữ liệu |
| Tỷ lệ inode trống (POSIX `%`) | `--min-free-inodes-percent` / `MIN_FREE_INODES_PERCENT` | `10` | `DISK_INODES_LOW` | Dọn tệp nhỏ tích tụ, kiểm tra thư mục tạm/log ngoài kho |
| Socket broker sẵn sàng | `--worker-socket` | `true` | `BROKER_UNAVAILABLE` | Khởi động lại `neurostudio-broker`, kiểm tra Docker & cgroup |
| Tuổi bản sao lưu & SHA-256 | `--max-backup-age-hours` / `MAX_BACKUP_AGE_HOURS` (`--backup-dir`) | `26` giờ (`manifest.created_at` UTC) + khớp manifest & `.sha256` | `BACKUP_MISSING`, `BACKUP_STALE`, `BACKUP_CHECKSUM_MISMATCH`, `BACKUP_SIDECAR_MISMATCH` | Dùng `created_at` UTC trong `BACKUP_MANIFEST.json` (không bị che bởi `mtime` khi sao chép); ZIP cũ ghi rõ `timestamp_source=file_mtime_estimated` |

### Mục tiêu RTO / RPO cho triển khai một máy Linux

| Tình huống sự cố | RPO mục tiêu | RTO mục tiêu | Cơ chế bảo đảm |
|---|---|---|---|
| Dừng bất ngờ `neurostudio-web` hoặc mất `neurostudio-broker` | `0` dữ liệu đã lưu (SQLite WAL) | `<= 5 phút` | `Restart=on-failure`, tái đồng bộ container mồ côi khi broker khởi động, nút chạy giữ nguyên tác vụ |
| Cạn dung lượng đĩa (`ENOSPC`) | `0` hỏng dữ liệu nguồn | `<= 15 phút` | Ghi tạm kiểm tra dung lượng trước xuất/nhập, `backup`/`restore` công bố nguyên tử không ghi đè |
| Hỏng máy chủ / mất ổ đĩa cần dựng máy mới | `<= 24 giờ` (sao lưu ngày; `<= 1 giờ` nếu xoay vòng theo giờ) | `<= 30 phút` | `neurostudio-maintenance restore` kiểm tra SHA-256 từng tệp + `quick_check` + `foreign_key_check` |

### Quy trình diễn tập Game-day

1. **Đầy đĩa / `DISK_SPACE_LOW`:** xác nhận web vẫn giữ dữ liệu hiện có, giải phóng bộ nhớ ngoài `--data-dir` (container/log), chạy lại `neurostudio-maintenance check --min-free-mib 1024` tới khi `ok: true`.
2. **Mất `neurostudio-broker`:** tạm dừng `neurostudio-broker.service`, xác nhận `/health/ready` trả `503`, lưu dự án giữ `200`, gửi tác vụ nhận `503 WORKER_UNAVAILABLE`; bật lại broker và xác nhận `check` + `/health/ready` hồi phục.
3. **Khôi phục sang máy mới:** lấy ZIP sao lưu + SHA-256 lưu ngoài, chạy `neurostudio-maintenance restore --archive ... --sha256 ... --destination ...`, khởi động `--data-dir` tới thư mục mới trên loopback và đối chiếu hai tài khoản mẫu cùng yêu cầu `close-account` gần nhất.
4. **Nâng cấp & quay lui:** chạy `neurostudio-maintenance backup`, đổi wheel/image khi dịch vụ dừng; nếu kiểm tra sau nâng cấp không đạt, dừng dịch vụ, khôi phục bản sao **trước nâng cấp** và wheel cũ tương ứng.

## Trước khi mở dịch vụ

- Xác nhận người phụ trách, máy đích, tên miền, chứng chỉ, cơ chế gia hạn và máy chủ thư thật. Thử gửi đến hộp thư kiểm soát được, kiểm tra cả khả năng nhận thư, giới hạn, SPF, DKIM và DMARC. Chỉ nhận HTTPS sau khi xác nhận origin và cookie.
- Kiểm tra hai UID riêng, quyền socket, Docker cgroup v2, hạn mức ổ đĩa và kết quả `--require-limits` trên máy thật. Kiểm tra journal, probe và khởi động lại sau reboot. Máy web không được có đường điều khiển Docker ngoài giao thức broker.
- Đặt ngưỡng cảnh báo, thời hạn lưu dữ liệu, thời gian có thể gián đoạn và lượng dữ liệu có thể mất. Đo tải với kích thước tệp, số người dùng và phần cứng thực tế trong môi trường thử được phép. Diễn tập sự cố broker, thiếu đĩa, quay lui, phục hồi và kiểm tra quyền. Kết quả với Iris trên loopback không dự báo năng lực máy chủ thật.
- Kiểm tra giao diện trên thiết bị thật, trình duyệt mục tiêu và đường mạng dự kiến. Hoàn tất rà soát vận hành và quyền riêng tư trước khi tiếp nhận dữ liệu thực.

Khi xoay vòng, chỉ ZIP đã kiểm tra với `created_at` có múi giờ và không vượt quá giờ kiểm tra 5 phút mới được tính vào `min_keep`. ZIP thiếu ngày, sai ngày hoặc vượt ngưỡng được giữ nguyên cùng tệp SHA-256. Kiểm tra vận hành áp dụng cùng ngưỡng, chỉ ước tính từ mtime của ZIP cũ thiếu ngày khi không có ngày manifest dùng được.

### Lỗi khi dọn ZIP và checksum

`prune-backups` khóa thư mục khi dọn. Tác vụ tạo snapshot dùng cùng khóa khi công bố tệp. Chỉ cho phép các tiến trình bảo trì đã cấu hình ghi vào thư mục, vì khóa không ngăn được chương trình khác tự thay tệp. Trên Windows giữ nguyên tệp khóa `.laila-backup.lock`. Khi bận hoặc gặp `BACKUP_CHANGED`, dừng các tác vụ ghi khác và chạy lại với `--dry-run`.

Nếu xóa ZIP bị từ chối, giữ nguyên cả ZIP và SHA-256, sửa quyền rồi thử lại. Nếu CLI thoát 2 với `BACKUP_CHECKSUM_LEFT`, ZIP đã được xóa. Dừng lịch sao lưu, xác minh trong thư mục không có ZIP mới cùng tên và đối chiếu cả hai dạng `ten.zip.sha256`, `ten.sha256`. Chỉ dọn thủ công đúng tệp còn sót sau khi xác minh. Nếu ZIP đã xuất hiện lại, kiểm tra hash và giữ nguyên cho đến khi xác định đúng cặp tệp. Chạy lại dry-run trước khi bật lịch.
