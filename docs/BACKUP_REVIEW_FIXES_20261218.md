# Sửa phát hiện review backup #163/#164

Nhánh từ main `c24f814`, chỉ dùng kho tạm. Không vận hành VPS hoặc dọn backup thật.

- #163: dùng chung validator tên mục và source_root cho tạo snapshot, kiểm tra ZIP và khôi phục. Snapshot từ tên không thể khôi phục bị từ chối trước publish; kiểm tra ZIP cũ loại khỏi số bản hợp lệ dù checksum đúng. Test tạo ZIP lỗi tên/thiếu source_root với SHA đúng, chạy dry-run, chạy thật và chạy lại: giữ ZIP cũ cùng checksum, khôi phục lại được.
- #164: lập tập checksum của mọi ZIP được giữ trước khi xóa. Checksum dùng chung được bảo vệ; checksum chỉ thuộc ZIP bị dọn được xóa một lần sau khi các ZIP liên quan đã xóa xong. Giữ kiểm tra identity trước khi xóa.

Windows: nhóm ops/restore/storage/local install cũ đạt 40 bài, 5 skip; hai hồi quy archive lỗi đạt khi chạy lại sau sửa cách gọi fixture. Ruff và diff check đạt. Hai ca tên Linux/backslash và hai ZIP chỉ khác hoa thường cần CI Linux; Windows không mô phỏng hệ thống tệp phân biệt hoa thường. Chưa coi test Windows là nghiệm thu hai ca Linux này.
