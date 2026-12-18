# Kiểm tra bản tích hợp các PR đang mở

Bản thử bắt đầu từ main `c24f814`, giữ nguyên main. Ghép các head của #157, #158, #170, #177, #178, #179, #180, #192, #196 và #197. #157 đã nằm trong lịch sử #158. Các nhánh gốc được giữ nguyên; merge commit trong nhánh này ghi nguồn của từng phần.

Mục tiêu: kiểm tra toàn bộ thay đổi cùng nhau, đặc biệt điều kiện nghiệm thu #185 theo comment mới nhất: #179 kiểm tra CSV trước clean, #197 kiểm tra trước profile/exploration. Test mới `test_integrated_dataset_reads.py` dùng API và worker thật, tham số hóa cả ba job với nguồn giữ nguyên và nguồn đổi từ 30 thành 61 dòng; yêu cầu không công bố kết quả/dataset con khi checksum sai.

#192 có lỗi kiểm thử được tái hiện trên wheel head `514e110`: test chờ hai thẻ code nhưng luồng không reload còn hiển thị cả đường dẫn preview. Commit `9902af2` kiểm tra đủ ba giá trị ở luồng thường và giữ hai lệnh ở luồng lost-ack/reload. Không bỏ kiểm tra đường dẫn, số job, phiên bản, bài học hoặc huấn luyện lại.

Các xung đột chỉ nằm ở tài nguyên static sinh tự động của các nhánh độc lập; đã dựng lại toàn bộ bằng mã nguồn sau khi ghép. Không chọn một bundle cũ để thay cho bản tích hợp.

Đã đạt tại thời điểm mở draft: 98/98 Node, TypeScript/Vite, Ruff. Bộ backend đầy đủ (gồm PyTorch CPU và UMAP), wheel, các bộ trình duyệt và Docker/broker đang được chạy lại. Trạng thái cuối và giới hạn môi trường sẽ được cập nhật trước khi bàn giao. Không coi job bị bỏ qua hoặc kết quả trên nhánh khác là pass của bản này.

Các comment mới nhất của #196/#197 xác nhận chức năng trên head riêng; #185 cần bản tích hợp này. Sáu thread của #157/#158 đã có sửa và bằng chứng, vẫn giữ mở để reviewer xác nhận. Các mốc cần người dùng mới, máy đích thật sự ngắt mạng hoặc staging sản xuất vẫn phải nghiệm thu riêng.
