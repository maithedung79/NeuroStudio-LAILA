# Quyết định nghiệm thu ngoại lệ của chủ dự án · 21/12/2026

Chủ dự án yêu cầu trong phiên làm việc: “duyệt issue, và merge luôn … dùng
quyền ngoại lệ”, đồng thời yêu cầu bản CPU dùng thử riêng trên Cloud.
Quyết định này thay các hướng dẫn trước đó về giữ draft/chờ nghiệm thu thủ công
đối với phạm vi Local hiện tại. Không thay đổi kết quả của báo cáo gốc.

## Đã tích hợp và đóng

- [PR #203](https://github.com/maithedung79/NeuroStudio-LAILA/pull/203) đã merge
  bằng quyền admin vào `main` tại `9fc43e69e7e88fc42d6b5139388a9b21dbacfa73`.
  HEAD PR là `f9bf9d1f6155d08eea7515f7e67fd570230ea4bb`. Không sửa branch
  protection hoặc tạo review tự duyệt. Yêu cầu review/check đang chờ được bỏ qua
  theo chỉ thị của chủ dự án; không gọi chúng là kết quả đã đạt.
- Đã đóng #56, #66, #67, #68, #49, #140, #141 và kế hoạch #129. Mỗi issue có
  nhận xét ghi bằng chứng và ngoại lệ. Các issue con khác của #129 đã đóng.
- Chấp nhận bằng chứng tự động [21/21 job tại mã chức năng `fd5d3b7`](LOCAL_FINAL_ACCEPTANCE_20261220.md),
  gồm Windows, Ubuntu 22.04/24.04 và [báo cáo Ubuntu người dùng 11/11 nhóm](LOCAL_UBUNTU_RETEST_20261221.md).
  Các commit sau `fd5d3b7` đến HEAD PR chỉ cập nhật tài liệu.
- Miễn phần rà thủ công còn thiếu, người mới T1–T7/cài lạnh/clean retest và quan
  sát ngắt mạng vật lý trong đợt nghiệm thu này. Đặc biệt, đóng #67 là quyết
  định chấp nhận ngoại lệ, **không phải đã thực hiện nghiên cứu với người mới**.
  Giữ `manual=null`, `NEEDS_MANUAL_REVIEW` và trạng thái mạng của raw report.

## Phần tiếp tục hoãn

#110, #108 và phần Web staging của #126 vẫn mở theo yêu cầu hoãn VPS, tên miền
và SMTP. Không yêu cầu người dùng chuẩn bị hạ tầng đó cho đợt Local này.
Chưa công bố phát hành production hoặc hoàn tất toàn bộ Beta 2.

Merge không mở rộng kết luận GPU. Báo cáo phần cứng Windows/NVIDIA tại
`4ceb0d5` chỉ chứng minh cấu hình ghi trong [báo cáo native](GPU_NATIVE_ACCEPTANCE_20261220.md).
GPU Linux/container/CDI/cgroup, nhiều account/quota/recovery/orphan,
CUDA 12.8 và ROCm/XPU/MPS vẫn chưa có nghiệm thu phần cứng tương ứng.
Giữ nguyên WIP GPU và các giới hạn trong [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md).

## Bản CPU dùng thử cá nhân trên Cloud

Đã chạy nguồn merge `9fc43e6` bằng môi trường có PyTorch `2.8.0+cpu`, không có
CUDA, trên HTTP preview được Cloud xác thực cho chủ môi trường. Dùng chế độ
tài khoản/nhóm tin cậy với đúng HTTPS trusted origin, cookie Secure/HttpOnly;
không cấu hình SMTP. Người dùng tự đăng ký trong ứng dụng. Dữ liệu nằm trong
kho riêng của preview, không dùng kho người dùng hoặc kho nghiệm thu cũ.
Worker là tiến trình CPU của cấu hình dùng thử nhóm tin cậy, không phải broker
staging đã chứng minh giới hạn cgroup. Không đưa chế độ `--local` qua proxy.

Kiểm tra trên địa chỉ mạng không phải loopback của máy Cloud, giữ Host/Origin
đã cấu hình: index/API trả 200; đăng ký; tạo dự án Iris; worker thật train và
dự đoán đều COMPLETED; từ chối truy cập workspace chưa đăng nhập, sai Host,
sai Origin và thiếu CSRF. Tài khoản cùng dữ liệu smoke được xóa qua API đóng
tài khoản; kiểm tra còn 0 tài khoản trước khi bàn giao.

Gateway preview trả 401 khi gọi từ HTTP client không có xác thực chủ Cloud,
đúng với đường dẫn cá nhân. Công cụ trình duyệt Cloud gặp lỗi sandbox nên chưa
quan sát trang qua gateway trong trình duyệt của chủ môi trường; không dùng
kiểm tra trực tiếp service để khẳng định đã xác minh bước này.

Preview được cấu hình tự chạy lại khi môi trường Cloud thức dậy. Đây là môi
trường dùng thử cá nhân, không cam kết chạy liên tục hoặc thay thế triển khai
staging/production. Đường dẫn riêng được gửi trong chat, không đưa vào repo.
