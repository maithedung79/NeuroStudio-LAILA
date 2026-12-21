LAILA - KIỂM THỬ NVIDIA TRÊN LINUX x86_64

1. Giải nén TOÀN BỘ ZIP vào một thư mục trên ổ Linux ghi/chạy được.
2. Mở Terminal tại thư mục có Run-NVIDIA-Test.sh, chạy:

     bash Run-NVIDIA-Test.sh

3. Chờ kết quả rồi gửi lại ZIP trong Reports, kể cả FAILED hoặc NOT_TESTED.
   Trong ZIP có report.html, report.json và log. Không cần gửi thư mục thư viện.
   Không tự gửi báo cáo lên mạng. Log có thể chứa đường dẫn tên tài khoản Linux.

YÊU CẦU
- Linux x86_64, glibc >= 2.28. Ưu tiên Ubuntu 22.04/24.04; Debian 11/12 cũng phù hợp.
  Không dành cho Alpine/musl, ARM/Jetson, macOS hoặc các vendor AMD/Intel.
- Driver NVIDIA hoạt động (nvidia-smi chạy được), quyền dùng card; Internet lần đầu.
- Tối thiểu 30 GiB trống trên ổ làm việc để tải/cài/cache các thư viện CUDA lớn.
- Có sẵn Python portable và uv, không cần Python/Git/Node, CUDA Toolkit, Docker/WSL.
- Thư viện Python/Torch/CUDA tự cài bằng locks có SHA256 trong môi trường riêng.
  Không chạy sudo/apt/dnf, không sửa PATH, driver hay Python hệ thống, không tự reboot.
  Nếu máy tối giản thiếu glibc/libstdc++/libgcc, cần quản trị viên cài gói hệ thống
  bằng trình quản lý của distro; đây là thư viện nền của hệ điều hành, không phải CUDA Toolkit.

MẶC ĐỊNH
Thư viện/cache ở ${XDG_DATA_HOME:-$HOME/.local/share}/laila/nvidia-test.
Thư mục Reports cạnh file SH; nếu không ghi được sẽ dùng thư mục làm việc hoặc TMPDIR.
Không có giao diện đồ họa vẫn chạy và xuất ZIP bình thường. Không cần chmod thủ công;
lệnh bash khôi phục quyền chạy chỉ cho các binary đã kiểm checksum trong gói.

TÙY CHỌN
  bash Run-NVIDIA-Test.sh --work-dir /mnt/data/laila-gpu
  bash Run-NVIDIA-Test.sh --device-index 1
  bash Run-NVIDIA-Test.sh --profile cuda-legacy

Đường dẫn có dấu/khoảng trắng được hỗ trợ; đặt trong dấu nháy nếu dùng --work-dir.
Driver tối thiểu 520.61.05 cho CUDA 11.8; CUDA 12.8 cần >=570.26 và SM>=7.5.
Tự chọn runtime; card Blackwell cần CUDA 12.8. Không tự tải GPU libraries nếu thiếu driver.
Mỗi lần chỉ kiểm một GPU theo CUDA ordinal/thứ tự PCI bus (mặc định 0).
Nếu môi trường có CUDA_VISIBLE_DEVICES, giữ nguyên mask/thứ tự được cấp; --device-index
chỉ tính trong các GPU được thấy. Không đổi lựa chọn của scheduler/operator. Vì nvidia-smi
có thể liệt kê cả card ngoài mask, metadata CUDA trong bài kernel mới xác nhận card đã test;
với GPU cũ trong mask có thể cần --profile cuda-legacy nếu auto chưa khớp kiến trúc.
Chạy lại --device-index N để kiểm card khác; không chứng nhận các card chưa chạy.
Launcher loại LD_PRELOAD/LD_LIBRARY_PATH thừa kế để tránh xung đột Conda/CUDA cũ;
driver cần được cài theo cách chuẩn của distro và tìm thấy qua hệ thống loader.

KẾT QUẢ
PASSED: đủ các bài GPU native bắt buộc đạt trên card được chọn.
FAILED: một hoặc nhiều bài GPU lỗi; gửi ZIP để kiểm tra chi tiết.
NOT_TESTED: chưa chạy được GPU do driver/setup/dung lượng/quyền. Vẫn gửi ZIP/log.
--setup-check-only chỉ kiểm bootstrap, LUÔN NOT_TESTED, không chứng minh GPU hoạt động.

Bài test dùng cùng runner với Windows: CUDA FP32 forward/backward đối chiếu CPU,
MLP/chuỗi 1D, AMP nếu SM>=7.0, inference/holdout/export độc lập, cancel/timeout worker,
allocator cap 256 MiB và thử OOM (cấp tối đa 384 MiB), CUDA sau các ca lỗi.
Mỗi ca có timeout, chạy riêng tiến trình; tiến trình GPU con bị dừng nếu supervisor mất.
Không ép xung/reset GPU, không chứng nhận hard VRAM partition, broker/Docker nhiều account,
Task Studio ảnh/audio/NLP hoặc mọi model/driver. Không chạy cạnh workload GPU quan trọng.

NẾU LỖI
- Thiếu driver/quyền GPU: kiểm nvidia-smi, nhờ quản trị viên cài driver/phân quyền chuẩn.
- Thiếu dung lượng: dùng --work-dir trên ổ đủ trống. Mạng lỗi: chạy lại để dùng cache cũ.
- Lần đầu import Torch chờ tối đa 600 giây, có dấu mốc/stack trace trong báo cáo;
  có thể tăng bằng --import-timeout-seconds 1200. Không tính import là GPU pass.
  Môi trường thư viện được dùng lại qua các bản app và khóa để tránh hai bộ test
  cùng sửa thư viện; dùng --work-dir khác nếu cần chạy song song.
- noexec/Permission denied: giải nén trên ổ Linux cho phép chạy binary; không tự remount.
- Thiếu file/checksum sai: giải nén lại toàn bộ ZIP gốc, không chỉ tải riêng file SH.
- Python chưa chạy được: xem Reports/launcher-error.txt; có thể chỉ có JSON/HTML/TXT
  nếu máy không có công cụ zip. Không tắt bảo vệ máy hay đổi quyền thiết bị để chữa lỗi.

GỠ BỎ
Đóng bộ test, xóa thư mục giải nén và thư mục làm việc riêng đã chọn. Không ảnh hưởng
driver hay các Python/môi trường khác. Giữ ZIP báo cáo nếu còn cần gửi cho người hỗ trợ.
