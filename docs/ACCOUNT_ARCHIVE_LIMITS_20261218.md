# Giới hạn ZIP tài khoản · #176

Mốc: main `c24f814`. Đọc mô tả và comment xác nhận tài khoản nguồn/đích không thay đổi khi nhập gói quá hạn.

Khâu xuất từ chối trên 1.000 dự án trước khi tạo ZIP, giải thích giới hạn và cách xuất JSON từng dự án. ZIP còn lại được chạy qua chính bộ đọc nhập trước khi trả response, nên tổng kích thước giải nén trên 64 MiB không thể trở thành một tệp tải xuống có vẻ nhập lại được. Giữ nguyên giới hạn đọc 1.000 dự án / 1.003 mục / 64 MiB. Không ghi vào kho trong khâu xuất/kiểm tra.

Kiểm tra trên Debian 13 x86_64, Python 3.12.14: `tests/test_account_archive_limits.py` đạt 4/4. Bao gồm 1.000 dự án xuất và đọc lại đầy đủ; 1.001 dự án bị từ chối; đúng 64 MiB đọc lại được; 64 MiB + 1 byte bị từ chối. Kiểm tra dữ liệu snapshot không bị sửa. Không thao tác tài khoản thật.
