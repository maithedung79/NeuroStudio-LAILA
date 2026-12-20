# Nghiệm thu native NVIDIA trên Windows · 20/12/2026

**Kết quả: PASSED, 8/8 bài, không skip.** Đây là báo cáo từ máy người thử có GPU
thật. Phạm vi đã đạt là native CUDA legacy và ModelGraph MLP/chuỗi 1D trên cấu hình
dưới đây; chưa phải nghiệm thu toàn bộ GPU production hoặc mọi vendor/OS.

## Cấu hình và định danh

| Mục | Giá trị |
| --- | --- |
| Mã được chạy | `4ceb0d57d8e8d54edd17feea1878f1b26305bce8` |
| Build ID Windows | `0.0.1b1+71ded8aae942` |
| Content SHA256 | `71ded8aae942e1cea8388d604f575cd29f2bf9f6c6a0089efadc2b28f576d4bd` |
| Hệ điều hành được báo cáo | Windows 11, build `10.0.26300` |
| GPU | NVIDIA GeForce RTX 3050 Laptop GPU, 4 GiB, SM 8.6 |
| Driver | `552.27` |
| Runtime | Python `3.12.10`, Torch `2.7.1+cu118`, torchvision `0.22.1+cu118`, CUDA `11.8` |
| Profile / thiết bị | `cuda-legacy` / `cuda:0` |
| Thời gian import Torch/vision | 8,64 giây, COMPLETED |
| Tổng thời gian tám ca | 262,70 giây, gồm khởi động process và kiểm export/inference |

Môi trường CUDA cũ được nhận diện và dùng lại. Kiểm tra locks/pip và import đều đạt;
không phải tải/copy lại một môi trường Torch riêng theo app build. Lượt này còn
14,54 GiB trống trên ổ làm việc và vượt qua guard dành cho runtime đã có.

## Đối chiếu từng ca

| Ca | Kết quả | Thời gian (giây) | Bằng chứng được đối chiếu |
| --- | --- | --- | --- |
| Kernel | PASSED | 4,53 | CUDA FP32 matmul/forward/backward khớp CPU; tên card/SM/runtime khớp inventory |
| MLP | PASSED | 62,33 | Manifest completed, `cuda:0`, backend CUDA, FP32; inference, holdout và export độc lập đạt |
| Chuỗi 1D | PASSED | 29,59 | Manifest completed, `cuda:0`, backend CUDA, FP32; inference, holdout và export độc lập đạt |
| AMP | PASSED | 28,08 | Manifest completed, `cuda:0`, backend CUDA, `amp-fp16`; export/inference đạt |
| Hủy worker | PASSED | 23,98 | Có device event CUDA trước trạng thái CANCELLED; worker đã thoát |
| Timeout worker | PASSED | 100,00 | Có device event CUDA trước FAILED với TIMEOUT dự kiến; worker đã thoát |
| Allocator budget / OOM | PASSED | 6,83 | Cap 256 MiB, peak reserved 246 MiB; OOM dự kiến được bắt |
| CUDA sau các ca lỗi | PASSED | 7,36 | Process mới chạy lại CUDA FP32 forward/backward khớp CPU |

Đã đối chiếu `report.json` với cả tám `case.json`; trạng thái và details khớp.
Ba manifest huấn luyện đều xác nhận CUDA và precision tương ứng, không có CPU fallback.
Events của cancel/timeout xác nhận GPU đã được dùng trước trạng thái kết thúc.
`timeout/error.log` là traceback của TIMEOUT chủ động, đúng kỳ vọng của ca đó;
không phải một bài test thất bại. Không thấy warning/traceback ngoài dự kiến trong log.

`runtime_probe.gpu_tests_run=false` chỉ mô tả probe import riêng. Tám ca trong
`report.cases` sau đó đã thực sự chạy; cả `setup_check_only` và `runtime_check_only`
đều false. Không diễn giải cờ của probe thành kết quả của toàn bộ suite.

## Nguồn bằng chứng và giới hạn

Nguồn là ZIP do người thử gửi; SHA256 của archive đã đọc:
`5c3eed7732138d76b8f567fb6ecf16764e5909bada4523cc51951685a04be0a7`.
Đã đối chiếu commit/build trong báo cáo với manifest của
[gói Windows được giao](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50592899931/artifacts/17352317942);
chúng khớp, gồm `git_clean=true`. Không đưa ZIP/log thô, đường dẫn tài khoản,
PID hay thông tin bộ nhớ phiên làm việc vào repo.

Lượt trước trên cùng cấu hình dừng ở guard import 120 giây, trạng thái NOT_TESTED.
Lượt mới sau sửa bootstrap hoàn tất import trong 8,64 giây và đạt tám bài GPU.
Chưa đủ dữ liệu để quy nguyên nhân chậm của lượt trước cho driver, antivirus,
paging hoặc một DLL cụ thể.

Đây là smoke chức năng với dữ liệu nhỏ, không phải benchmark tốc độ hoặc chứng nhận
chất lượng mô hình. Allocator cap không phải phân vùng VRAM cứng; process exit không
thay cho kiểm chứng NVML/orphan context trong broker/container. Linux/CUDA 12.8,
Docker/CDI/cgroup, nhiều tài khoản/quota/restart broker, ROCm/XPU/MPS và Task Studio
ảnh/audio/NLP vẫn cần bằng chứng riêng. Giữ phạm vi còn lại của PR #203 ở WIP;
không tự merge/Approve hoặc đóng các mốc production từ kết quả này.

Hướng dẫn chạy lại và các giới hạn chung: [GPU_ACCEPTANCE.md](GPU_ACCEPTANCE.md).
