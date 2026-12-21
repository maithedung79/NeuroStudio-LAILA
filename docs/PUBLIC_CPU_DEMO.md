# LAILA CPU · Demo công khai trên Render Free

**URL:** <https://laila-cpu-demo.onrender.com>

Mở trực tiếp bằng tab trình duyệt, chọn **Đăng ký** trong LAILA. Người xem
không cần tài khoản Codex/Render hoặc cài phần mềm trên máy. Không nhúng qua
iframe; ứng dụng tiếp tục giữ chính sách chống nhúng và các guard HTTP.

## Phạm vi và dữ liệu

Đây là bản dùng thử dữ liệu bảng bằng scikit-learn: Iris/Diabetes/CSV nhỏ,
huấn luyện, dự đoán, so sánh và xuất kết quả. Không cài PyTorch, UMAP hoặc NLP
trên gói RAM nhỏ. Bản Local đầy đủ và WIP GPU vẫn giữ nguyên.

- Render **Free**, một instance tại Singapore, không disk trả phí, auto deploy
  **off**. CPU/RAM theo gói miễn phí; có thể ngủ khi ít dùng và chờ lúc mở lại.
- Dữ liệu/tài khoản lưu trên filesystem tạm, **có thể mất sau khi máy chủ ngủ,
  restart hoặc deploy lại**. Xuất dữ liệu/kết quả muốn giữ; dùng dữ liệu mẫu.
- Tối đa 2 MiB/request ngoài auth, 32 MiB/1.000 tệp/tài khoản và 120 giây tính
  toán/tài khoản/ngày. Đây không phải giới hạn RAM riêng cho từng người.
- Không SMTP nên không bật khôi phục mật khẩu qua email. Giữ tài khoản,
  quyền sở hữu, cookie Secure/HttpOnly và Host/Origin/CSRF. Không công khai
  `--local` hoặc nới các điều kiện của `--production`.
- Đây là demo, không thay nghiệm thu staging #110/#108/#126 hoặc nghiệm thu
  GPU. Worker là tiến trình trong container dịch vụ, không phải broker với
  network-none/cgroup riêng cho từng job.

## Bản đã chạy · 21/12/2026

- Nguồn: `34d98dacf81aaaf1d432e705cbc7d9edf46d413a`, nhánh
  `feat/public-cpu-demo`, [PR #205](https://github.com/maithedung79/NeuroStudio-LAILA/pull/205).
- Render service `srv-dckjhtvlot8c73diu98g`, deploy
  `dep-dckjhunlot8c73diub5g` báo **live** lúc `2026-12-21T14:35:41Z`.
- Image cài core/engine theo lock và hash; UID/GID 1000. Không chứa dữ liệu,
  môi trường phát triển, khóa, `work/` hoặc secret từ Cloud.
- Unit cấu hình startup và body-limit: **20 passed** trên Linux; Ruff và
  `git diff --check` đạt. Unit entrypoint chỉ áp dụng Linux Docker.

### CI giới hạn tài nguyên

[Run 50823415076](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50823415076),
job `156851604540`, đúng SHA trên: **đạt**. Dựng Dockerfile sạch và chạy thật
với 512 MiB RAM, 0,1 CPU, không swap, PID 128, rootfs chỉ đọc, cap-drop và
no-new-privileges. Đã kiểm tra cgroup thực:

```text
memory.max 536870912
memory.peak 164372480
cpu.max 10000 100000
memory.swap.max 0
OOMKilled false
```

Đạt index/assets, hai lượt đăng ký/cookie/anonymous denial, tách workspace,
Iris train/validation/predict, CSV tiếng Việt import/train, Host/Origin/CSRF,
trần request 2 MiB và đóng/xóa đúng hai tài khoản thử. Báo cáo tại
[artifact 17447376346](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50823415076/artifacts/17447376346).

Lượt CI trước `50823058095` thất bại vì fixture đặt ổ dữ liệu tmpfs 128 MiB,
nhỏ hơn guard 250 MiB trống khi train. Đã sửa fixture thành 512 MiB; không nới
giới hạn RAM hoặc guard ứng dụng. Giữ kết quả thất bại trước đó làm lịch sử.
Cloud đã dựng được image với CA proxy qua secret mount tạm, nhưng Docker VFS
không đủ đĩa để tạo container; không tính đó là runtime pass. Cache/image do
lượt build quản lý đã được gỡ; không xóa WIP hoặc dữ liệu người dùng.

### Kiểm tra trên Internet

Sau khi Render báo live, chạy cùng smoke bằng **HTTPS URL công khai thật**, có
xác minh TLS, không ánh xạ sang localhost. Cả chín nhóm trên đều đạt. Hai tài
khoản/dữ liệu tổng hợp của smoke được đóng/xóa qua API của chính chúng; không
dọn tài khoản khác. Không cần đăng nhập chủ cổng Cloud để gọi ứng dụng này.

Metrics Render trong khoảng 14:36–14:37 UTC: mẫu RAM cao nhất thu được
`182239230` byte, giới hạn RAM `536870900` byte; CPU limit báo `0.15`. Đây là
mẫu metrics theo thời gian, không phải cam kết peak cho mọi đầu vào. Peak
cgroup ở CI thuộc đúng bài tải nhỏ kể trên.

## Vận hành

Không tự deploy theo push. Khi đổi bản, kiểm tra đúng SHA, chạy lại workflow
`Public CPU demo`, deploy thủ công đúng dịch vụ rồi smoke qua URL công khai.
Hướng dẫn image/config: [packaging/public-demo/README.md](../packaging/public-demo/README.md).

Không nâng plan, thêm volume hoặc database trả phí nếu chủ dự án chưa yêu cầu.
Railway đã kết nối nhưng API từ chối tạo project vì trial hết hạn; chủ tài
khoản không thấy Free để chọn. **Không có project/dịch vụ Railway được tạo**.
Hugging Face Docker Space hiện yêu cầu paid plan theo tài liệu đã đối chiếu,
nên không dùng cho yêu cầu miễn phí này.
