LAILA — Bộ nghiệm thu Local Windows x64 / Ubuntu x86_64

1. Tải ZIP đúng hệ điều hành và giải nén TOÀN BỘ vào thư mục mới có quyền ghi.
   Không đặt dự án, tệp riêng hoặc dữ liệu thật trong thư mục bộ chạy.
   Cần khoảng 5 GiB trống sau giải nén; có thể mất 10–30 phút tùy máy/ổ đĩa.
2. Nếu nghiệm thu offline: ngắt Wi-Fi và rút mạng TRƯỚC khi mở bộ chạy.
3. Windows: nhấp đôi Run-Local-Acceptance.bat. Thông thường không cần Administrator.
   Nếu thiếu Microsoft Visual C++, bộ chạy có sẵn installer chính thức đã pin
   hash, kiểm chữ ký Microsoft trước khi cài; Windows có thể hỏi UAC. Không tự
   khởi động lại. Runtime dùng chung này được giữ lại, không tự gỡ khỏi máy.
   Ubuntu 22.04/24.04: mở Terminal tại thư mục, chạy:
       bash Run-Local-Acceptance.sh
   Không cần Python, Git, Node hay pip cài sẵn. Python, uv và wheel của ba
   profile tabular / analysis / PyTorch CPU đã nằm trong gói; không dùng GPU.
   Ubuntu cần môi trường desktop/trình duyệt có sẵn cho phần thao tác bằng tay.
4. Bộ chạy thử cài offline mới, Iris, CSV 60 dòng có nhãn tiếng Việt/cột đích
   thứ hai/ô trống, hai cấu hình cùng split, prediction, Python export thực,
   restart, backup SHA-256, restore vào kho mới và huấn luyện lại.
   Analysis chạy UMAP thật; CPU chạy backward/optimizer PyTorch thật.
   Bản cũ và bản mới là hai checkout/Build ID khác nhau. Bộ chạy tạo lịch sử
   hai revision CSV bằng bản cũ, nâng cấp BẢN SAO bằng bản mới rồi quay lui
   với bản cũ; kiểm tra bài học, kết quả, dataset và kho gốc không đổi.
5. Sau phần tự động, trình duyệt mở phiếu T1–T7 và một kho Local trống.
   Nhờ người mới thao tác, ghi thời gian/gợi ý/lỗi. Để “Chưa thử” nếu chưa làm.
   Ứng dụng được bộ tự động chuẩn bị sẵn: T1 không chứng minh tự cài từ đầu.
   Nếu trình duyệt không tự mở, sao chép địa chỉ MANUAL TEST trong console.
6. Bấm “Kết thúc” trên phiếu để lưu và dọn dẹp. Ctrl+C bỏ phần bằng tay,
   vẫn xuất kết quả đã có và dọn dữ liệu. Không tắt cưỡng bức hay mất điện.
7. ĐỢI console báo Cleanup complete/done, rồi gửi file ZIP trong Reports.
   ZIP chứa report.json, report.html, log chọn lọc và launcher-cleanup.json.

DỌN DẸP MẶC ĐỊNH
Kho thử, export/backup giả, venv, cache và bộ cài đã giải nén bị xóa sau test,
kể cả khi có test lỗi. Chỉ Reports được giữ (và tệp lạ do người dùng tự thêm
được bảo toàn). ZIP tải về ban đầu nằm ngoài bộ chạy nên không bị xóa.
Windows giữ thêm launcher.cmd vài trăm byte trong Reports để CMD kết thúc
đúng sau khi xóa bộ cài; helper này không nằm trong ZIP báo cáo cần gửi.
Muốn thử lại, giải nén lại ZIP. Không có lệnh xóa dự án hay Python hệ thống.
Nếu bị tắt cưỡng bức/mất điện, dọn dẹp không thể được bảo đảm; kiểm tra receipt.

TỰ ĐỘNG / CI
    Run-Local-Acceptance.bat --automated-only
    bash Run-Local-Acceptance.sh --automated-only
Windows CI đặt LAILA_LOCAL_TEST_NO_PAUSE=1. Chế độ này không mở browser,
không giả kết quả người mới, không xác nhận ngắt mạng vật lý. Exit 0 chỉ
nghĩa là các bước tự động đạt và kho thử được xóa; không tự đóng issue.

PHẠM VI CHƯA ĐƯỢC BỘ NÀY TỰ ĐỘNG NGHIỆM THU
Source/wheel install; toàn bộ modality nâng cao; signed upgrade plan/apply,
fault injection/disk full/interruption; nhiều trình duyệt/thiết bị; novice
tự cài; staging #110; Linux GPU/container/multi-account/vendor khác.
Nâng cấp tự động hiện kiểm tra tabular → tabular bằng backup/restore bản sao,
không thay cho ma trận nâng cấp ba profile hoặc receipt của release ký thật.
Đọc report theo SHA/Build ID/OS/profile đã ghi. Máy CI không phải người mới.
