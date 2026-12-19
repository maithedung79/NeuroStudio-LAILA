# Rà PR #202 và #203

PR #202 (Client/Server) đã merge tại `007e718`. PR GPU/CUDA hiện là #203; đã merge main này vào nhánh GPU, giữ nguyên lịch sử WIP, không tích hợp lại các nhánh lịch sử #157/#158.

## Lỗi đã sửa trong đợt rà

1. **Race giữa capability và ACK job**: API có thể vừa đọc GPU capability thì broker bị thay bằng CPU hoặc GPU backend khác. Header cũ không ràng buộc profile/backend, nên container sai loại có thể chạy trước khi manifest bị từ chối. Client mới gửi profile/backend mong đợi; broker kiểm ngay trước ACK và trả `WORKER_PROFILE_CHANGED`. Client giữ lý do và không gửi task/dữ liệu khi bị từ chối. Tabular client cũ không có profile vẫn hoạt động; Torch broker/API nên nâng cấp cùng nhau.
2. **Ghim thiết bị nhưng startup vẫn fallback CPU**: `auto` chỉ fallback khi selector cũng là `auto`; selector operator ghim mà không probe được phải lỗi rõ.
3. **Nhận diện GPU đa hãng**: Windows có AMD chưa hỗ trợ ROCm và Intel XPU trước đây bị khuyến nghị CPU. Nay chỉ xếp hạng backend được nền tảng hỗ trợ. `nvidia-smi` thành công nhưng không có GPU cũng không ngăn discovery DRM tiếp tục.
4. **CDI common render nodes**: lấy group quyền từ cả containerEdits chung lẫn từng thiết bị. Identity khóa vẫn theo node riêng, tránh gộp nhầm nhiều GPU chỉ vì cùng dùng một render/control node chung.
5. CI Torch CPU/UMAP bổ sung adapter, broker GPU, hardware inventory và quota tests; cài PyYAML để không bỏ qua tests YAML.

## Kiểm tra và phạm vi

- Nhóm mới hardware/CDI/protocol/đóng gói: 53 passed; Ruff và lock check đạt.
- Header mismatch được kiểm trước ACK và trước lời gọi tạo job; header khớp được kiểm với tabular, Torch CPU và GPU mô phỏng. Client rejection test xác nhận chưa gửi body.
- Fixture hardware/CDI và allocator không phải nghiệm thu GPU thật.
- Node: 103 passed, 1 skipped (thiếu PowerShell); TypeScript/Vite build đạt, không đổi static tracked.
- Các lượt full suite, image/container, wheel, Client/Server và CI trên commit kiểm tra được cập nhật trong mô tả [PR #203](https://github.com/maithedung79/NeuroStudio-LAILA/pull/203). Không dùng số liệu full suite cũ tại `7434192` thay cho head mới.

Không có GPU phần cứng trong Cloud này. Recipe image GPU/auto build và readiness GPU giữa các job vẫn là WIP ở bàn giao gốc. Không merge hoặc đóng mốc nghiệm thu phần cứng theo tests CPU/mô phỏng.
