# Báo cáo Local Windows do người dùng gửi · 20/12/2026

**Bốn nhóm tự động đều đạt trên Windows 11; biên nhận xác nhận dọn kho thử và
bộ giải nén không có lỗi.** Chưa có kết quả người mới, ma trận UI hoặc xác nhận
ngắt mạng trước lúc chạy. Không đổi `NEEDS_MANUAL_REVIEW` thành nghiệm thu toàn
bộ Local và không tự đóng issue.

**Cập nhật tiếp theo:** đã nhận [Ubuntu 22.04/VPS đạt 4/4 nhóm tự động và cleanup](LOCAL_UBUNTU_ACCEPTANCE_20261220.md).
Hai OS đã có báo cáo người dùng; phần manual và ngắt mạng vẫn chưa được xác nhận.

## Nguồn và đối chiếu

- Người dùng gửi [thư mục Drive](https://drive.google.com/drive/folders/1fkU3_MInbw-T3UsHOTTPH7t5Iubkiybh?usp=sharing).
- Một lượt chạy: `20261220-131052-e85017`. ZIP và thư mục giải nén là cùng một
  báo cáo, không tính thành hai lần nghiệm thu.
- ZIP 18.426 byte, SHA-256
  `744f01eb7084ea13a59286a1c060391b46d0abaf461037bdb6bffad02071ef3d`.
- `report.json` 7.941 byte, SHA-256
  `d1414ca6b6b4b2ed070c4db2f9ca70cc7ac043d840d0423d219bd6b3b7c26a77`.
- Mã bộ chạy `cc6c2215a80c4107f711c925495034a8c4c395cd`, nguồn sạch;
  bản cũ `007e718af87ad080f4b55ed0eebae0455b066797`.
- Cả bốn payload có hash, dung lượng, profile và Build ID trùng với báo cáo CI
  của [artifact Windows đã giao](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50617332155/artifacts/17362039664).
  Build ID ứng viên `0.0.1b1+71ded8aae942`, bản cũ `0.0.1b1+846af59bd41a`.
- Đã kiểm ZIP CRC; `manual.json` khớp phần manual trong report tổng; JSON/HTML
  giải nén trên Drive trùng từng byte với ZIP. Cleanup trong ZIP và tệp ngoài
  ZIP đồng nhất khi đọc JSON.

Chỉ lưu tóm tắt này và hash trong repo. Không đưa ZIP, log thô, tên máy hoặc
đường dẫn tài khoản người thử vào lịch sử Git.

## Kết quả

Windows 11 build 26300, AMD64, Python portable 3.12.10. Lượt chạy không dùng
`--automated-only`; phiếu đã được gửi nhưng các mục thao tác vẫn để chưa thử.
Thời gian 13:10:52–13:22:22 UTC, tổng khoảng **11 phút 29 giây**.

| Nhóm | Kết quả | Thời gian | Startup lần đầu |
|---|---|---:|---:|
| Tabular | PASSED | 107,250 s | 50,954 s |
| Analysis | PASSED | 129,156 s | 50,891 s |
| PyTorch CPU | PASSED | 240,812 s | 117,734 s |
| Nâng cấp bản sao / quay lui | PASSED | 136,969 s | — |

Mỗi profile kiểm cài mới bằng wheel đóng gói/cache riêng/no-index, Iris,
CSV 60 dòng với nhãn cột thứ hai/ô trống/UTF-8 BOM, hai revision cùng split,
prediction, chạy Python export độc lập, restart, backup SHA-256, restore vào
kho mới và retrain. Analysis có UMAP fit; log CPU xác nhận `2.8.0+cpu` và case
đã thực hiện backward/optimizer. Upgrade tabular dùng hai app/venv riêng,
giữ hai revision CSV, bài học, lịch sử và kết quả retrain; nguồn/backup không
đổi sau nâng cấp bản sao và quay lui bằng bản cũ.

Đã rà 15 log, tổng 81.039 byte: không có Traceback, ERROR, FAILED, ImportError,
PermissionError hoặc WinError. UMAP/scikit-learn có cảnh báo đổi tên tham số
và `n_jobs` khi đặt seed; không làm các case thất bại. Chưa thấy lỗi chức năng
cần sửa từ báo cáo này. Startup chậm hơn CI nhưng đều nằm trong deadline;
không suy nguyên nhân từ thời gian đơn lẻ.

## Dọn dẹp

- `cleanup.test_data_deleted=true`, không có lỗi xóa dữ liệu thử.
- `launcher-cleanup.json.sealed_files_deleted=true`, `errors=[]`.
- Giữ `Reports/launcher.cmd` **437 byte** để CMD thoát đúng sau khi xóa bộ cài;
  đây là helper dự kiến, không phải venv/cache còn sót và không nằm trong ZIP
  báo cáo cần gửi.
- ZIP tải về ban đầu không bị xóa; tệp lạ do người dùng thêm không bị xóa.
- MSVC đã có sẵn, không chạy installer hệ thống trong lượt này.

Đây là đối chiếu biên nhận và dữ liệu đã gửi, không phải kiểm kê từ xa toàn bộ
ổ đĩa của người thử.

## Còn thiếu trước khi đóng các issue

`automated_status=PASSED`; trạng thái tổng vẫn `NEEDS_MANUAL_REVIEW`.

| Tiêu chí | Bằng chứng trong lượt này |
|---|---|
| Windows ZIP / ba profile / thao tác tự động | Đạt trong phạm vi bốn nhóm trên |
| Ngắt mạng trước khi chạy | `network_before_start=not_observed`; chưa xác nhận |
| Người mới T1–T7 (#67) | `novice=false`, 0/7 task được ghi nhận; tất cả `not_tested` |
| UI (#66) | 17 mục đều `not_tested`; user agent Edge 159 chỉ thuộc phiếu, không chứng minh ma trận UI đạt |
| Ubuntu của người thử | Không nằm trong lượt Windows; đã nhận báo cáo riêng [Ubuntu/VPS đạt 4/4](LOCAL_UBUNTU_ACCEPTANCE_20261220.md) sau đó |
| Upgrade #140/#141 | Đạt luồng tabular backup/restore bản sao/quay lui; chưa phủ signed plan/apply, fault injection hoặc ba profile nâng cấp |
| Toàn bộ Local / issue cha | Còn phụ thuộc các tiêu chí chưa có bằng chứng và phạm vi khác trong issue |

Nếu bổ sung lời xác nhận về mạng sau khi gửi ZIP, ghi thành quan sát riêng;
không sửa trường `not_observed` trong báo cáo gốc. Phần người mới cần buổi thử
thực và ghi outcome/thời gian/gợi ý; T1 của bộ này mở app đã được tự động chuẩn
bị, chưa thay cho nghiệm thu người mới tự cài từ đầu.

Không dùng kết quả CPU Local để mở rộng nghiệm thu GPU production hoặc
staging #110. [Phạm vi đầy đủ của bộ nghiệm thu](LOCAL_ACCEPTANCE_KITS.md).
