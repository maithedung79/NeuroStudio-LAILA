LAILA - KIỂM THỬ NVIDIA TRÊN WINDOWS 10/11 x64

1. Giải nén TOÀN BỘ ZIP vào thư mục trên ổ đĩa máy tính.
   Không chạy file BAT trực tiếp bên trong ZIP. Không cần cài Git, Node hay Python.
2. Bấm đúp Run-NVIDIA-Test.bat. Giữ cửa sổ mở cho đến khi có kết quả.
   Lần đầu cần Internet để tải thư viện PyTorch/CUDA (vài GB, có thể lâu).
   Nên cắm sạc laptop, đóng game/phần mềm đang dùng GPU và không tắt máy khi chạy.
3. Thư mục báo cáo sẽ tự mở. Gửi lại file ZIP trong thư mục Reports cạnh file BAT,
   kể cả khi báo FAILED hoặc NOT_TESTED. Trong đó có report.html, report.json và log.
   Chương trình KHÔNG tự gửi báo cáo đi. Log có thể chứa đường dẫn tài khoản Windows.

CHUẨN BỊ
- Máy Windows x64 có NVIDIA và driver hoạt động; ít nhất 18 GiB trống trên ổ làm việc.
- Không cần CUDA Toolkit, Docker, WSL hay Visual Studio. Python và uv đã có trong ZIP.
- Thư viện tải từ PyPI/PyTorch chính thức, phiên bản và SHA256 đã khóa.
- Mặc định môi trường riêng ở %LOCALAPPDATA%\LAILA\NvidiaTest, không đổi PATH/Python hệ thống.
- Nếu thiếu Microsoft Visual C++ runtime, chương trình dùng bộ cài Microsoft đi kèm
  sau khi kiểm chữ ký; Windows có thể hỏi UAC. Không tự thay driver hay khởi động lại máy.
- Thiếu driver hoặc quá cũ: cập nhật từ https://www.nvidia.com/Download/index.aspx,
  khởi động lại nếu bộ cài yêu cầu, rồi chạy lại BAT. Không tắt antivirus/SmartScreen.

TÙY CHỌN (mở CMD tại thư mục này)
  Run-NVIDIA-Test.bat --work-dir D:\LailaGpu
  Run-NVIDIA-Test.bat --device-index 1
  Run-NVIDIA-Test.bat --profile cuda-legacy

Đường dẫn có dấu và khoảng trắng được hỗ trợ. Nên dùng đường dẫn làm việc ngắn;
nếu báo đường dẫn quá dài hoặc thiếu dung lượng, chọn --work-dir trên ổ đủ trống.
Với nhiều GPU, chỉ GPU theo --device-index được kiểm thử (mặc định 0, thứ tự PCI bus).
Chạy lại cho từng GPU; báo cáo không chứng nhận các card còn lại.

KẾT QUẢ
PASSED: Các bài native bắt buộc đạt trên card được chọn; AMP chỉ áp dụng từ SM 7.0.
FAILED: Có bài GPU lỗi; gửi ZIP để xem chi tiết, không cần tự sửa mã.
NOT_TESTED: Chưa chạy được GPU (driver, tải thư viện, dung lượng, quyền...). Gửi ZIP/log.
--setup-check-only chỉ dành cho CI kiểm bộ cài, KHÔNG nghiệm thu GPU.

Các bài: CUDA FP32 forward/backward đối chiếu CPU, MLP/chuỗi 1D, AMP nếu phù hợp,
inference/holdout, export chạy độc lập, hủy worker, timeout, allocator OOM có giới hạn,
và CUDA sau các bài lỗi. Mỗi bài có timeout và chạy trong tiến trình riêng.
Bài bộ nhớ chỉ cấp phát tối đa 384 MiB, giới hạn allocator 256 MiB; không ép xung,
không reset GPU, không kiểm chứng phân vùng VRAM cứng hay cô lập Docker/nhiều tài khoản.
Không chứng nhận Task Studio ảnh/audio/NLP, các vendor khác hoặc mọi model/driver.

LỖI THƯỜNG GẶP
- Download/network: kiểm Internet/proxy, rồi chạy lại; cache tải thành công được giữ.
- NOT_TESTED/driver: cập nhật driver NVIDIA; không tự cài CUDA Toolkit để chữa.
- GPU bận/không đủ VRAM: đóng ứng dụng GPU rồi chạy lại.
- Nếu lần đầu nạp Torch lâu, mặc định chờ tối đa 600 giây và ghi bước/stack trace.
  Có thể chạy Run-NVIDIA-Test.bat --import-timeout-seconds 1200 để chờ lâu hơn.
  Gửi lại ZIP mới nếu vẫn timeout; chưa có bài GPU nào đạt chỉ từ import thành công.
- Bản cập nhật tự nhận môi trường CUDA đã cài từ gói cũ, giữ nguyên thư mục và kiểm
  lại locks/pip check; tránh tải/copy lại các GB Torch khi phiên bản vẫn khớp.
  Chỉ chạy một bộ test trong cùng --work-dir tại một thời điểm.
- VC runtime yêu cầu restart: tự khởi động lại Windows rồi chạy lại BAT.
- Không có Reports: xem lỗi trên cửa sổ và Reports\launcher-error.txt; giải nén lại
  vào thư mục ghi được. Nếu Windows/chính sách công ty chặn script, gửi lỗi cho người hỗ trợ.

GỠ BỎ
Đóng cửa sổ test, xóa thư mục giải nén và %LOCALAPPDATA%\LAILA\NvidiaTest
(hoặc thư mục --work-dir bạn đã chọn). Visual C++ runtime nếu đã cài là thành phần
dùng chung của Windows, không tự gỡ. Các phần mềm/Python khác không bị thay đổi.
