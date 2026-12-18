# Xác minh gói nâng cấp ngoại tuyến

Công cụ chạy từ bản LAILA đã tin cậy. Nó đọc ZIP và hai tệp release.json, release.sig đi kèm, dùng Ed25519 qua PyCA cryptography để xác minh chữ ký trên đúng byte của release.json. Nó kiểm tra nền tảng, profile, số phát hành, hash ZIP, mọi tệp trong ZIP và dấu kiểm nội dung tạo Build ID. Quá trình xác minh chỉ đọc tệp.

Khóa công khai phải có sẵn từ một kênh đã tin cậy. Không lấy khóa từ chính USB hoặc ZIP đang kiểm tra. Dự án chưa phát hành khóa thật. Các khóa trong bộ thử được sinh tạm trong bộ nhớ.

Tệp trusted.json có schema_version bằng 1, keys là object từ ID khóa tới khóa công khai Ed25519 32 byte mã hóa base64, revoked là danh sách ID đã thu hồi, minimum_sequence là số phát hành thấp nhất được chấp nhận. Chỉ thiết lập sau khi chủ dự án cung cấp khóa qua kênh tin cậy. Giữ tệp ngoài thư mục gói mới, với quyền ghi phù hợp. Khi xoay khóa, phân phối khóa mới qua kênh cũ đã tin cậy hoặc quy trình xác minh riêng. Khi ngoại tuyến, danh sách thu hồi chỉ cập nhật đến lần phân phối gần nhất.

release.json phiên bản 1 chứa product bằng NeuroStudio-LAILA, version, build_id, content_sha256, git_sha có thể null, release_sequence, platform, architecture, profile, bytes, sha256 và key_id. Chữ ký rời là 64 byte thô. Số phát hành tăng kể cả khi version giống nhau nhưng Build ID khác. Lấy current-sequence từ biên nhận đã xác minh. Bản cũ chưa có số phát hành cần khởi tạo mốc qua chủ dự án.

Trên Linux, thay các đường dẫn chỗ trống trong lệnh một dòng sau.

    neurostudio-maintenance verify-update --bundle "/duong dan can dien/LAILA.zip" --release "/duong dan can dien/release.json" --signature "/duong dan can dien/release.sig" --trust "/khoa da tin cay/trusted.json" --profile tabular --current-sequence 1

PowerShell cũng nhận cùng các tham số. Dùng đường dẫn Windows có dấu ngoặc kép và Python của bản đã tin cậy.

Đầu ra JSON chỉ gồm trạng thái, mã lý do, Build ID, profile, số phát hành, kích thước và hash. Mã thoát 2 nghĩa là bị từ chối. Không tự chuyển sang chỉ kiểm tra hash khi thiếu khóa.

| Mã | Bước tiếp theo |
|---|---|
| UPDATE_VERIFIED | Có thể lập kế hoạch cài cạnh bằng công cụ tin cậy |
| UPDATE_ALREADY_INSTALLED | Đối chiếu bản đang dùng |
| UPDATE_KEY_UNKNOWN, UPDATE_KEY_REVOKED | Liên hệ chủ dự án qua kênh tin cậy |
| UPDATE_SIGNATURE, UPDATE_CHECKSUM, UPDATE_SIZE | Chọn lại ba tệp cùng một bản phát hành |
| UPDATE_OLD_RELEASE | Đối chiếu số phát hành và biên nhận cũ |
| UPDATE_PLATFORM, UPDATE_PROFILE | Chọn gói đúng máy và bộ thư viện |
| UPDATE_ARCHIVE_ENTRY, UPDATE_ARCHIVE_SCOPE | Không dùng gói này |
| UPDATE_BUILD_IDENTITY, UPDATE_INNER_IDENTITY | Nhà phát hành cần dựng lại gói khớp danh tính |
| UPDATE_SCHEMA, UPDATE_INPUT | Kiểm tra đủ tệp và phiên bản định dạng |

ZIP cũ chưa có chữ ký vẫn có hướng dẫn cài thủ công tại LOCAL.md. Cách đó chỉ đối chiếu hash đã nhận riêng và yêu cầu người dùng tự xác minh nguồn. Công cụ nâng cấp tự động luôn yêu cầu chữ ký và khóa có sẵn.

Bộ thử mô phỏng metadata Windows/Linux và ba profile, đổi byte, khóa lạ, khóa thu hồi, gói cũ, tên mục trùng và đường dẫn thoát. Chạy trên Linux thực. Chưa xác nhận CLI trên Windows thực hoặc khóa phân phối cho người dùng. Không dùng kết quả này để đóng #56 hoặc phát hành gói có chữ ký thật.
