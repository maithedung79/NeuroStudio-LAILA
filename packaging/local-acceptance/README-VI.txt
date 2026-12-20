LAILA — Nghiệm thu Local đầy đủ · Windows x64 / Ubuntu x86_64

CHẠY MỘT LỆNH
1. Tải ZIP đúng hệ điều hành, giải nén TOÀN BỘ vào thư mục mới có quyền ghi.
   Cần ít nhất 8 GiB trống sau giải nén. Dự kiến 30–90 phút tùy máy/ổ đĩa,
   cộng thời gian người thử thao tác. Không đặt dữ liệu thật trong thư mục này.
2. Ngắt Wi-Fi, rút cáp mạng TRƯỚC khi mở bộ chạy để nghiệm thu offline thật.
   Không tự tắt mạng trên máy điều khiển từ xa. Nếu chưa ngắt được, chọn SKIP;
   báo cáo sẽ ghi phần offline chưa được nghiệm thu.
3. Windows: nhấp đôi Run-Local-Acceptance.bat hoặc mở CMD tại thư mục và chạy:
       Run-Local-Acceptance.bat --final-local
   Ubuntu 22.04/24.04 desktop: mở Terminal tại thư mục và chạy:
       bash Run-Local-Acceptance.sh --final-local
   --final-local là mặc định. Khi console hỏi OFFLINE / SKIP, nhập đúng thực tế.
   Không cần Python, Git, Node, pip hay tải thư viện riêng: Python, uv, wheel,
   công cụ kiểm thử và Chromium headless đã đóng gói. Không dùng GPU.
   Ubuntu cần thư viện hệ thống của desktop và trình duyệt mở phiếu người mới.
   Không tự chạy sudo/apt hoặc đổi Python/PATH hệ thống. Windows thiếu Visual
   C++ sẽ dùng installer Microsoft đóng gói, kiểm hash/chữ ký và có thể hỏi UAC;
   runtime dùng chung được giữ lại. Không tự khởi động lại máy.

BỘ CHẠY TỰ ĐỘNG KIỂM TRA
- Source launcher cài editable offline; wheel cài riêng; ba ZIP tabular,
  analysis và PyTorch CPU, môi trường/cache riêng. Iris, CSV 60 dòng có nhãn
  tiếng Việt/cột đích thứ hai/ô trống, hai cấu hình cùng split, prediction,
  Python export thực, restart, backup SHA-256, restore kho mới, huấn luyện lại.
- UMAP thật; backward/optimizer PyTorch CPU; 8 tác vụ dựng sẵn, ModelGraph,
  export và bài học/khám phá. Thư viện test bổ sung vào venv CPU tạm chỉ sau
  khi đã kiểm tra profile CPU gốc. Không tải pretrained weights bên ngoài.
- Hai bản ứng dụng/Build ID khác nhau; giữ kho cũ, nâng cấp bản sao và rollback.
  CLI plan hai lần/apply/status/rollback dùng khóa ký TEST tạm, không phải
  chữ ký phát hành production. Kiểm checkpoint/IO lỗi/thiếu dung lượng/locks
  bằng fault injection; không tuyên bố đã thử mất điện vật lý.
  CLI cũ chưa nhận tên launcher Client: dùng gói generic thật để nâng cấp CLI,
  sau đó kiểm plan/apply/status/rollback với chính ZIP Client bằng CLI mới.
- 14 bộ kiểm tra UI Chromium: source/wheel khớp assets, VI/EN, ba theme,
  desktop/viewport 320px, bàn phím/focus, CSV, AutoML, Task Studio, hướng dẫn
  nâng cấp offline. Không coi viewport mô phỏng là điện thoại thật.

PHẦN CẦN NGƯỜI THẬT
4. Sau tự động, phiếu NOVICE TEST mở trong trình duyệt. Nếu không tự mở, dùng
   địa chỉ NOVICE TEST trong console. Nhờ một người chưa phát triển ứng dụng:
   - Bấm giờ T1, mở thư mục ZIP trên phiếu, TỰ giải nén LAILA-Client.zip thành
     thư mục LAILA-Client theo đường dẫn trên phiếu. Nút “Đã giải nén” gọi
     launcher sản phẩm để cài venv và mở lần đầu trong kho riêng.
   - Làm T1–T7 theo phiếu; ghi thời gian, gợi ý, lỗi. Không điền “Tự làm” cho
     thao tác do người phát triển/bộ tự động thực hiện. Chưa thử thì để nguyên.
   - Bấm “Lưu lần thử này · mở kho sạch”, rồi thử lại bước vướng và huấn luyện
     trên kho mới. Phiếu lưu cả lần đầu và lần thử lại; không cần làm lại cả 7
     bước nếu lần đầu đã hoàn thành. Nếu còn lỗi, ghi lại để sửa rồi nghiệm thu.
5. Bấm “Kết thúc” để lưu và dọn. Ctrl+C bỏ phần bằng tay, vẫn lưu kết quả đã
   có và dọn dữ liệu. Không đóng cưỡng bức console. ĐỢI báo Cleanup complete/
   done, rồi gửi ZIP trong Reports. Chỉ trạng thái READY_FOR_REVIEW mới ghi đủ
   các loại bằng chứng Local trên phiếu; vẫn phải đọc lỗi/ghi chú trước duyệt.

DỌN DẸP MẶC ĐỊNH
Xóa kho thử, export/backup giả, venv, cache, trình duyệt test và bộ cài giải nén,
kể cả khi test lỗi. Chỉ giữ Reports; tệp lạ do người dùng thêm được bảo toàn.
ZIP tải về ban đầu nằm ngoài bộ chạy nên không bị xóa. Windows giữ helper
launcher.cmd vài trăm byte trong Reports để CMD thoát đúng; không cần gửi nó.
ZIP báo cáo chứa JSON/HTML, JUnit, log chọn lọc và launcher-cleanup.json.
Muốn thử lại, giải nén lại ZIP. Mất điện/tắt cưỡng bức không bảo đảm cleanup;
đọc cleanup.json để biết phần nào chưa xóa được.

CI / KHÔNG CÓ NGƯỜI THỬ
    Run-Local-Acceptance.bat --automated-only
    bash Run-Local-Acceptance.sh --automated-only
Chạy đủ tự động, không mở phiếu người mới; T1–T7 và ngắt mạng không tự đạt.
Exit 0 chỉ có nghĩa phần tự động và dọn kho thử đạt. Không tự đóng issue.
--basic giữ bốn nhóm tự động cũ để chẩn đoán nhanh, chưa đủ nghiệm thu đầy đủ.

NGOÀI PHẠM VI ĐỢT NÀY THEO YÊU CẦU NGƯỜI DÙNG
VPS/server staging, tên miền/HTTPS, SMTP; GPU production, Linux GPU/container,
nhiều account/vendor khác. Không cần thiết lập các phần này để chạy Local.
Đọc report theo đúng commit/Build ID/OS/profile. CI không phải người mới.
