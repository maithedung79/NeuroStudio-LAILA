# Đối chiếu issue còn mở — 18/12/2026

Đây là bản chụp trước review. Trạng thái mới sau khi #146–#156 được merge và đóng năm issue nằm ở [ISSUE_REVIEW_STATUS_20261218.md](ISSUE_REVIEW_STATUS_20261218.md).

Đã đọc issue/PR và danh sách nhánh remote trước khi làm. Hai issue triển khai chưa có commit/PR là #140 và #141. Không tạo lại 11 PR đã tồn tại, không merge hoặc bật auto-merge.

| Issue | Commit/PR đã có hoặc bổ sung | Phần còn mở |
|---|---|---|
| #132 | PR #146 | Review số đo |
| #133 | PR #147 | Review |
| #134 | PR #151 | Review |
| #135 | PR #149 | Review |
| #136 | PR #148 | Review |
| #137 | PR #150 | Review |
| #138 | PR #156 | Khóa phát hành thật, review |
| #140 | PR #157, nhánh codex/140-side-by-side-upgrade | Nghiệm thu Linux/ba profile/máy ngắt mạng; phục hồi bằng lượt mới, chưa tiếp tục cùng đích |
| #141 | PR của nhánh codex/141-upgrade-guidance | Review và nghiệm thu Linux/người mới; xem UPGRADE_GUIDE_TEST_REPORT.md |
| #142 | PR #152 | Review |
| #143 | PR #153 | Review |
| #144 | PR #154 | Review |
| #145 | PR #155 | Review |
| #129 | Kế hoạch tổng của 13 issue trên | Chờ tích hợp và chứng cứ từng đợt |
| #126 | PR #139 đã gộp, cùng #127/#128/#130/#131 | Mốc bàn giao và nghiệm thu, không phải module thiếu PR |
| #110 | Các phần kỹ thuật trong #117/#128/#121/#139 | Staging Linux thực: UID riêng, cgroup, HTTPS/SMTP và sự cố thật |
| #108 | PR #117/#118/#119 đã gộp | Mốc tổng; giữ các giới hạn phần cứng/vận hành |
| #56 | PR #119/#121/#127/#131 và kiểm thử ngoại tuyến đã có | Máy sạch Windows/Ubuntu, ngắt mạng thật, ba profile |
| #66 | PR #75/#118/#121/#130/#155; thêm bài giao diện #141 | Rà đầy đủ trạng thái, trợ năng và nghiệm thu thủ công |
| #67 | Kịch bản NOVICE_USABILITY_SCRIPT.md và các PR local đã có | Cần người chưa tham gia phát triển; không thay bằng test tự động |
| #68 | PR #75/#91/#119/#121/#131, LOCAL_ACCEPTANCE.md | Tổng nghiệm thu, còn phụ thuộc #56/#67 và máy thật |
| #49 | Các PR Local 1–5 và các issue con | Mốc tổng, không đóng thay các mục nghiệm thu còn thiếu |

Các liên kết review xếp chồng là phụ thuộc mã nguồn, không phải đã merge vào main. Đọc đúng base/head trước khi review. Sau khi được phép tích hợp, cần đồng bộ main và kiểm tra lại; phiên này không thực hiện bước merge.
