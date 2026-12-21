# Trạng thái sau review — 18/12/2026

Mốc main được đối chiếu: `c24f814`. PR #146–#156 đã merge trước lượt review này. Lượt này không merge PR nào vào main, không bật auto-merge và không tự Approve PR cùng tác giả.

| Issue | Mã đã có | Kết luận |
|---|---|---|
| #132 | PR #146, đã merge | Đã đóng từ trước |
| #133 | PR #147, đã merge | Giữ mở: cần báo cáo đo A0 trước/sau trên hai kho, đủ hai đợt |
| #134 | PR #151, đã merge | Giữ mở: bổ sung ma trận hai tab, lưu lỗi, mất phản hồi và xác nhận theo đúng revision |
| #135 | PR #149, đã merge | Đóng completed: lịch tuần tự/backoff, <=4 poll/30 giây, không tải lại lượt cuối, đối soát khi quay lại |
| #136 | PR #148, đã merge | Đóng completed: tải từng phần, thử lại, 2/6 lượt, Model Card, màu/ID ổn định khi chi tiết về muộn |
| #137 | PR #150, đã merge | Đóng completed: dedup đồng thời, restart, mất phản hồi, bỏ theo dõi khi lookup chờ, reload và phục hồi dữ liệu |
| #138 | PR #156, đã merge | Đóng completed: xác minh gói trên đĩa. Phát hành khóa thật là quyết định riêng, ngoài phạm vi B1 |
| #140 | PR #157 | Giữ mở/draft: chưa đủ Linux thật, ba profile, ngắt mạng và gián đoạn thực tế; hiện phục hồi bằng lượt mới, không tiếp tục cùng đích |
| #141 | PR #158 | Giữ mở/draft: còn nghiệm thu ngoại tuyến với hai bản và Linux; đã sửa lỗi nhận profile dạng mảng khi review |
| #142 | PR #152, đã merge | Giữ mở: bổ sung bằng chứng CSV hỗn hợp/ba tập chia sẵn và ví dụ JSON/hợp đồng bàn giao đầy đủ |
| #143 | PR #153, đã merge | Giữ mở: còn diễn tập fit kẹt, timeout/hủy/restart và báo cáo nhiều phiên ngoài 200 tác vụ |
| #144 | PR #154, đã merge | Giữ mở: còn kiểm tra schema lạ, lịch sử AutoML ngoài 200 mục và vòng đời gửi/copy/hủy đầy đủ |
| #145 | PR #155, đã merge | Đóng completed: quy tắc gợi ý, focus/bài học/Escape, VI/EN, hẹp, tắt/bật qua reload, không ghi dữ liệu |
| #129 | Kế hoạch tổng 13 issue | Giữ mở, không đóng thay các phần con chưa đủ bằng chứng |
| #126 | PR #139 và các PR Beta 2 | Giữ mở theo mốc bàn giao/nghiệm thu |
| #110 | Mã vận hành và các PR đã có | Giữ mở: staging Linux thật, UID/cgroup/HTTPS/SMTP và diễn tập sự cố |
| #108 | PR #117/#118/#119 | Giữ mở theo kế hoạch tổng và giới hạn phần cứng/vận hành |
| #56 | Các PR bộ cài/offline đã có | Giữ mở: ma trận máy sạch, ngắt mạng thật, ba profile |
| #66 | UI và bài a11y đã có | Giữ mở: nghiệm thu đủ trạng thái và trợ năng thủ công |
| #67 | NOVICE_USABILITY_SCRIPT.md | Giữ mở: cần người chưa tham gia phát triển, không thay bằng tự động hóa |
| #68 | LOCAL_ACCEPTANCE.md | Giữ mở: tổng nghiệm thu còn phụ thuộc #56/#67 và máy thật |
| #49 | Kế hoạch Local 1–5 | Giữ mở theo các mốc nghiệm thu con |

Bằng chứng và kết luận PR ở [PR_REVIEW_20261218.md](PR_REVIEW_20261218.md). Các issue đóng có bình luận ghi PR đã vào main và phép thử thực tế. Trạng thái closed không có nghĩa toàn bộ sản phẩm đã được nghiệm thu trên máy thật.
