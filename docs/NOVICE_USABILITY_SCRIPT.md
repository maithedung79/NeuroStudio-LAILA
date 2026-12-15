# Kịch bản thử nghiệm người dùng mới (Novice Usability Pilot Script)

> Tài liệu phục vụ **Issue #68** — hướng dẫn điều phối buổi thử nghiệm thực tế dài **15–20 phút** với người dùng mới (học sinh/sinh viên chưa từng dùng Neuro Studio LAILA).
> **Trạng thái hiện tại:** Kịch bản và phiếu đánh giá đã hoàn thiện; **chưa thực hiện buổi thử nghiệm với người dùng thật** trong phiên tự động hóa này (cần người điều phối tổ chức thực tế trước khi sign-off cuối cùng).

---

## 1. Chuẩn bị trước buổi thử nghiệm (5 phút)

- **Máy thử nghiệm:** Windows 10/11 hoặc Linux x64, cài sẵn môi trường cục bộ `neurostudio --local --data-dir <thu_muc_sach>` (thư mục trống, chưa có dự án cũ).
- **Tệp dữ liệu mẫu tổng hợp (synthetic):** chuẩn bị 1 tệp CSV nhỏ (~60 dòng tiếng Việt có dấu, có 1–2 ô thiếu, cột nhãn nằm giữa) đặt trên Desktop, ví dụ `diem_thi_mau.csv`.
- **Thiết lập ghi nhận:** đồng hồ bấm giờ, phiếu ghi chép (không ghi hình/thu thập dữ liệu cá nhân nếu chưa có sự đồng ý).
- **Quy tắc cho người điều phối:**
  - Khuyến khích người tham gia **nói thành tiếng suy nghĩ** (*think-aloud*).
  - **Không chỉ nút hay giải thích trước.** Chỉ gợi ý tối thiểu nếu người dùng bị kẹt quá **90 giây** ở cùng một bước, và ghi nhận rõ đó là **Hỗ trợ mức 1 (gợi ý nhẹ)** hay **Thất bại bước**.

---

## 2. Kịch bản 6 nhiệm vụ chính (15–20 phút)

| # | Nhiệm vụ | Hướng dẫn đọc cho người tham gia | Mục tiêu quan sát | Thời gian chuẩn |
| --- | --- | --- | --- | --- |
| **T1** | Khởi động & hiểu màn hình chính | "Hãy mở ứng dụng và cho biết bạn thấy có thể bắt đầu từ đâu." | Nhận diện được thẻ **Bắt đầu nhanh 3 bước**, dự án mẫu offline (Iris/Diabetes) và khu vực nhập dữ liệu. | ≤ 2 phút |
| **T2** | Chạy dự án mẫu đầu tiên (Iris) | "Hãy tạo dự án mẫu Iris, chạy huấn luyện và cho biết độ chính xác trên tập validation." | Tìm được **Tạo dự án** → **Huấn luyện** → đọc đúng chỉ số validation (không nhầm với test). | ≤ 3 phút |
| **T3** | Nhập CSV tiếng Việt tùy chỉnh | "Hãy quay về màn hình dự án và nhập tệp `diem_thi_mau.csv`, sau đó chọn đúng cột mục tiêu và xem cảnh báo dữ liệu." | Không bị tạo nhầm dự án Iris nếu hủy; chọn đúng cột nhãn ở giữa; hiểu cảnh báo ô thiếu/trùng lặp. | ≤ 4 phút |
| **T4** | Đánh giá test, dự đoán mẫu mới & Export | "Sau khi huấn luyện CSV của bạn, hãy thử dự đoán cho 1 mẫu mới tự nhập rồi xuất gói Python độc lập." | Nhập được biểu mẫu dự đoán đơn lẻ, hiểu kết quả xác suất/nhãn, tải được tệp ZIP export và hiểu ZIP không kèm dữ liệu gốc. | ≤ 4 phút |
| **T5** | Tự xử lý khi gặp lỗi / đổi giao diện | "Hãy thử đổi sang giao diện tối hoặc tiếng Anh, và tìm xem nếu gặp lỗi thì bạn sẽ lấy tệp chẩn đoán an toàn ở đâu." | Tìm được nút đổi ngôn ngữ VI/EN, nút Light/Dark/High-Contrast và mục **Hướng dẫn → Báo lỗi an toàn**. | ≤ 3 phút |
| **T6** | Khám phá hoặc Học cùng LAILA | "Hãy mở **Học cùng LAILA** hoặc **Khám phá dữ liệu**, xem một bài học ngắn hoặc chạy phân cụm trên Iris." | Nhận biết bài học offline vs link ngoài, trả lời câu hỏi quiz (không bị lộ đáp án trước khi chọn). | ≤ 3 phút |

---

## 3. Tiêu chí đạt (Pass Criteria)

Một buổi thử nghiệm nhóm người dùng mới (khuyến nghị **3–5 người tham gia**) đạt chuẩn phát hành Local Beta khi:
1. **Tỷ lệ hoàn thành không cần trợ giúp** ở T1–T4 đạt **≥ 80%** số người tham gia.
2. **Không có lỗi chặn (Blocker / Crash / Mất dữ liệu)** hoặc tạo dự án rác khi hủy nhập tệp.
3. **Không có người tham gia nào** nhầm lẫn nghiêm trọng giữa tập validation và tập test độc lập sau khi đọc nhãn trên giao diện.
4. **Tổng thời gian hoàn thành T1–T4** trung vị **≤ 12 phút**.
5. Mọi điểm gây lúng túng lặp lại ở ≥ 2 người tham gia đều được ghi thành issue cải thiện UX cụ thể.

---

## 4. Mẫu phiếu ghi nhận kết quả (Observation Log Template)

```markdown
### Người tham gia #<ID> — Ngày: YYYY-MM-DD
- Nền tảng/Trình duyệt: (ví dụ: Windows 11 / Edge / 1366×768)
- Kinh nghiệm ML/Python trước đó: (Chưa biết / Cơ bản / Đã từng code)

| Nhiệm vụ | Kết quả (Đạt / Cần gợi ý / Thất bại) | Thời gian | Điểm gây khựng / Trích dẫn phản hồi |
| --- | --- | --- | --- |
| T1 | | | |
| T2 | | | |
| T3 | | | |
| T4 | | | |
| T5 | | | |
| T6 | | | |

- 3 điều dễ dùng nhất:
- 3 điều gây khó hiểu nhất:
- Lỗi kỹ thuật phát sinh (đính kèm `laila-diagnostics.json` nếu có):
```
