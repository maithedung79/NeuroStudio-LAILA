# Demo CPU chia sẻ qua Internet

Image này dành cho bản thử nhỏ trên hosting miễn phí. Một dịch vụ web chạy một
kho SQLite và một worker tuần tự; người xem tự đăng ký tài khoản LAILA.
Người xem không cần tài khoản Codex, GPU hay cài Python.

Phạm vi là dữ liệu bảng bằng scikit-learn: Iris/Diabetes/CSV nhỏ, train, dự đoán,
so sánh và xuất kết quả. Không cài Torch, UMAP hoặc NLP; không quảng cáo bản
512 MiB chạy các tác vụ PyTorch/ảnh/audio/NLP. Bản Local đầy đủ không thay đổi.

## Giới hạn demo

- Hosting cần gói **Free**, tối đa một replica. Không tự chuyển sang gói trả phí.
  Trên Railway, kiểm tra workspace đang ở Free và xác nhận dịch vụ ngủ khi rảnh
  trước khi deploy. Không dựa vào tên file để kết luận tài khoản đã ở gói Free.
- Dữ liệu trong filesystem tạm **có thể mất khi ngủ, restart hoặc deploy lại**,
  bao gồm tài khoản thử. Đây không phải nơi lưu dự án lâu dài; xuất thứ cần giữ.
- Tối đa 2 MiB mỗi request ngoài xác thực (xác thực vẫn 16 KiB), 32 MiB/1.000
  tệp mỗi tài khoản, 120 giây tính toán/tài khoản/ngày. Không phải hạn mức RAM
  riêng cho mỗi người. Không cam kết mọi dữ liệu hoặc cấu hình mô hình vừa RAM.
- Chế độ tài khoản tiếp tục chặn mã Python tùy chỉnh và đường dẫn trọng số tùy
  ý. Giữ kiểm tra Host/Origin/CSRF, cookie Secure/HttpOnly và quyền sở hữu.
- Worker của demo là tiến trình trong container dịch vụ, không phải broker
  Linux có cgroup/network-none riêng đã nghiệm thu. Không gọi đây là
  `--production` hoặc hoàn tất staging #110/#108/#126; không nới guard của cờ đó.
- Không cấu hình SMTP; tính năng khôi phục mật khẩu qua email không được bật.
  Dữ liệu dùng thử công khai chỉ nên là dữ liệu mẫu/tổng hợp.

## Build và cấu hình

`render.yaml` chỉ định rõ `plan: free`, Dockerfile và tắt auto deploy. Chọn
đúng branch/commit đã kiểm tra khi tạo dịch vụ, rồi xác nhận cấu hình thực tế
trên Render. Không thêm persistent disk. Tài khoản Railway của phiên này bị
báo trial expired và không có lựa chọn Free, nên chưa tạo project/dịch vụ ở đó;
`railway.json` chỉ là cấu hình cho tài khoản đủ điều kiện, không phải bằng
chứng đã triển khai.

Chạy từ gốc repo:

```sh
docker build -f packaging/public-demo/Dockerfile -t laila-public-demo:cpu .
```

Docker context chỉ gồm mã nguồn công khai, lock, giấy phép và entrypoint. Không
đưa `.venv`, `work`, dữ liệu demo, Git hoặc secret vào image. Phụ thuộc runtime
theo hash của core/engine lock có sẵn; wheel ứng dụng chứa Build ID. Chạy bằng
UID/GID 1000, không phải root. Không mount Docker socket hoặc cấp privileged.

`railway.json` chọn Dockerfile này và tối đa ba lần restart khi lỗi. Cấu hình
gói, giới hạn replica/RAM và ngủ khi rảnh phải được xác nhận qua nền tảng.

Entrypoint nhận `RAILWAY_PUBLIC_DOMAIN` (Railway) hoặc
`RENDER_EXTERNAL_HOSTNAME` (Render), tạo đúng origin HTTPS và dùng `PORT` của
dịch vụ. Có thể cấu hình `NEUROSTUDIO_TRUSTED_ORIGIN` bằng một origin HTTPS
chính xác. Thiếu origin, URL không hợp lệ hoặc cổng sai thì dừng; không fallback
sang HTTP công khai hay `--local`.

Kho mặc định `/app/data`; `LAILA_DEMO_DATA_DIR` phải là đường dẫn tuyệt đối.
Không gắn volume trả phí hoặc nâng tài nguyên nếu người dùng chưa đồng ý.
Chọn domain do hosting cấp, target port mặc định 8080, trước lần khởi động.

## Bàn giao triển khai

Chỉ gửi URL công khai sau khi nền tảng báo deploy thành công và đã kiểm tra
index, đăng ký, hai tài khoản tách biệt, Iris train/predict và các guard HTTP
trên URL đó. Kiểm tra container cục bộ không thay cho kiểm tra URL công khai.
Nếu chưa có quyền tài khoản hosting, ghi rõ **chưa deploy**, không đưa preview
Codex hoặc localhost làm link cho mọi người.

Workflow `Public CPU demo` dựng đúng Dockerfile sạch, chạy container không root
với 512 MiB/0.1 CPU/không swap, rootfs chỉ đọc và bỏ capabilities. Smoke chạy
HTTP thật với hai tài khoản, Iris train/predict, CSV tiếng Việt, quyền sở hữu,
Host/Origin/CSRF và trần 2 MiB. Workflow đọc cgroup thực và peak RAM sau smoke.
Chỉ ghi đạt sau khi job trên đúng SHA kết thúc thành công. Unit cấu hình
entrypoint chỉ áp dụng Linux; đây là image Linux, không phải launcher Windows.

Đối chiếu chính sách của nhà cung cấp tại thời điểm triển khai:
[Railway Free](https://docs.railway.com/pricing/free-plan),
[Railway config](https://docs.railway.com/reference/config-as-code),
[Render Free](https://render.com/docs/free).
