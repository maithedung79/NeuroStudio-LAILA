# LAILA Neuro Studio · Kế hoạch từ bản cá nhân đến website

**Ưu tiên hoàn thiện hành trình trên máy cá nhân trước khi mở dịch vụ nhiều người dùng.** Dùng chung giao diện React, API và lõi huấn luyện Python. Giữ `--local` trên loopback, dùng được mà không cần tài khoản. Các thay đổi chung vẫn phải qua kiểm thử cách ly tài khoản.

Người mới có thể tự nhập dữ liệu, kiểm tra nhãn, huấn luyện hai mô hình, chọn mô hình phù hợp và dự đoán từ trình duyệt. Khi đổi máy, họ chạy được mã Python đã xuất và khôi phục được dự án. Nếu có lỗi, họ biết dữ liệu nào đã lưu và có thể thử lại an toàn.

## Phase 4 · LAILA Beta 2

[Milestone](https://github.com/maithedung79/NeuroStudio-LAILA/milestone/1) · [Kế hoạch và tiêu chí #126](https://github.com/maithedung79/NeuroStudio-LAILA/issues/126) · [Nghiệm thu cá nhân](LOCAL_ACCEPTANCE.md) · [Nghiệm thu web](WEB_TEST_REPORT.md)

Mốc đối chiếu là `209a354`, sau khi tích hợp #116–#121. Mỗi dòng có nhánh kiểm thử riêng. Xác nhận SHA ở thẻ Checks trước khi dùng kết quả cho bản ứng viên.

| Việc | PR và kiểm tra | Phụ thuộc |
|---|---|---|
| #122 · Bảo vệ thư mục đích, bộ cài đã có và tệp tạm | [#127](https://github.com/maithedung79/NeuroStudio-LAILA/pull/127) · [Kiểm tra](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50018537168) | Trước #125 |
| #123 · Giữ checksum khi xóa ZIP lỗi, chặn dọn đồng thời | [#128](https://github.com/maithedung79/NeuroStudio-LAILA/pull/128) · [Kiểm tra](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50018934155) | Trước diễn tập #110 |
| #124 · Chọn −RMSE trong kiểm tra chéo và kiểm tra đầu vào | [#130](https://github.com/maithedung79/NeuroStudio-LAILA/pull/130) · [Kiểm tra](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50019546460) | Trước rà soát #66 |
| #125 · Đối chiếu SHA-256 khi tải, cài và mở lại ZIP | [#131](https://github.com/maithedung79/NeuroStudio-LAILA/pull/131) · [Kiểm tra](https://github.com/maithedung79/NeuroStudio-LAILA/actions/runs/50019568593) | Sau #122, trước #56 |

**Bản cá nhân chưa đủ bằng chứng phát hành.** Chọn một SHA của main sau khi tích hợp, ghi Build ID và SHA-256 của từng gói theo hệ điều hành. Thử cài trên máy sạch ngắt mạng (#56), kiểm tra bàn phím và thiết bị thật (#66), tổ chức [T1–T7 với người mới](NOVICE_USABILITY_SCRIPT.md) (#67). Tổng hợp riêng từng cấu hình ở #68 trước khi quyết định #49.

**Web chưa đủ bằng chứng vận hành.** Kiểm tra hai UID, HTTPS, SMTP TLS, timer, sao lưu và diễn tập mất broker trên staging được cấp phép theo [sổ tay](PRODUCTION.md). Ghi RTO, RPO, tải thực và kết quả quay lui ở #110 trước khi quyết định #108. Mốc Beta 2 chưa xác định phiên bản phát hành.

[Lộ trình Local sau Beta 2](https://github.com/maithedung79/NeuroStudio-LAILA/issues/129) bắt đầu bằng đo hiệu năng kho mẫu A0. Giữ các phép đo này tách khỏi quyết định phát hành trên.

## Lịch sử kế hoạch sau PR #91 · `14df85c`

**Cập nhật ngày 16/12/2026.** Theo dõi bản cá nhân ở [#49](https://github.com/maithedung79/NeuroStudio-LAILA/issues/49) và [#76](https://github.com/maithedung79/NeuroStudio-LAILA/issues/76), giai đoạn nhiều người dùng ở [#92](https://github.com/maithedung79/NeuroStudio-LAILA/issues/92). Nhánh [#91](https://github.com/maithedung79/NeuroStudio-LAILA/pull/91) đã chứa toàn bộ [#75](https://github.com/maithedung79/NeuroStudio-LAILA/pull/75) đến `88e8501`. Khi tích hợp vào `main`, chỉ lấy mỗi thay đổi một lần. Đối chiếu [bàn giao](HANDOFF.md) và [ma trận nghiệm thu](LOCAL_ACCEPTANCE.md) trước khi chốt bản cài.

### Ba việc bổ sung

Đề xuất bắt đầu hai việc P1 song song khi bản nền đã vào `main`. Việc P2 có thể làm cùng đợt đóng gói, trước khi bổ sung chẩn đoán cho tài khoản. Đây là thứ tự ưu tiên cho các PR tiếp theo.

| Ưu tiên | Việc cần làm | Cách nghiệm thu |
|---|---|---|
| P1 · [#105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105) | Cho phép tìm lại lượt cũ ngoài 200 tác vụ mới nhất. Tách phân trang lịch sử khỏi việc cập nhật trạng thái. | Với 199, 200 và 500 tác vụ mới, vẫn mở đúng kết quả và ZIP ở từng màn hình. Kiểm tra hai tài khoản, lượt trùng thời điểm và tác vụ mới xen giữa hai trang. |
| P1 · [#106](https://github.com/maithedung79/NeuroStudio-LAILA/issues/106) | Đưa các bài trình duyệt Local 4–8 còn thiếu vào CI. Tách môi trường chỉ có dữ liệu bảng và môi trường UMAP cùng PyTorch CPU. | Chạy trên wheel của đúng commit, phân biệt rõ đạt, lỗi và bỏ qua. Giữ bài thử thiếu UMAP. Đưa ca lịch sử của [#105](https://github.com/maithedung79/NeuroStudio-LAILA/issues/105) vào nhóm tương ứng khi có. |
| P2 · [#107](https://github.com/maithedung79/NeuroStudio-LAILA/issues/107) | Phân biệt các bản cài cùng phiên bản, kể cả `0.0.1b1`, khi người dùng gửi báo lỗi. | Đối chiếu mã bản dựng từ mã nguồn, wheel, ZIP và chẩn đoán ngoại tuyến. Thử thay riêng Python, thay riêng giao diện và đọc lại gói cũ. |

### Các đợt triển khai theo [#92](https://github.com/maithedung79/NeuroStudio-LAILA/issues/92)

| Đợt | Việc có thể giao riêng | Kết quả cần kiểm tra |
|---|---|---|
| 1 · Web 1 | [#93](https://github.com/maithedung79/NeuroStudio-LAILA/issues/93) → [#95](https://github.com/maithedung79/NeuroStudio-LAILA/issues/95) cho sổ thí nghiệm, báo cáo A4 và dự đoán lô. Song song, [#94](https://github.com/maithedung79/NeuroStudio-LAILA/issues/94) và [#96](https://github.com/maithedung79/NeuroStudio-LAILA/issues/96) cho thư viện, gắn lại CSV, bản nháp và trang chào. | Hai tài khoản đổi phiên giữa hai tab vẫn tách biệt. Chuyển JSON từ máy cá nhân, gắn lại đúng CSV và đối chiếu kết quả xuất. |
| 1 · Học máy | [#102](https://github.com/maithedung79/NeuroStudio-LAILA/issues/102) độc lập với Web 1. Mở rộng `ModelGraph` cho dữ liệu bảng và chuỗi 1D. | Kiểm tra kích thước tensor, huấn luyện trên CPU và so sánh dự đoán với gói Python đã xuất. |
| 2 · Web 2 | [#97](https://github.com/maithedung79/NeuroStudio-LAILA/issues/97) → [#98](https://github.com/maithedung79/NeuroStudio-LAILA/issues/98) cho hạn mức CPU và phân tích dữ liệu qua broker. | Đo thời gian tính toán theo tài khoản. Kiểm tra thứ tự chờ và cách ly tác vụ trên worker Docker không có mạng. |
| 2 · Giao diện | Khi các thay đổi Web 1 đã gộp, tách `Workspace.tsx` ở [#103](https://github.com/maithedung79/NeuroStudio-LAILA/issues/103), rồi `TaskStudio.tsx` ở [#104](https://github.com/maithedung79/NeuroStudio-LAILA/issues/104). | Kiểm tra kiểu TypeScript, chạy bộ thử Node, hành trình trình duyệt và kiểm tra trợ năng. |
| 3 · Diễn tập và Web 3 | [#99](https://github.com/maithedung79/NeuroStudio-LAILA/issues/99) sau các luồng tài khoản và hạn mức CPU. [#100](https://github.com/maithedung79/NeuroStudio-LAILA/issues/100) sau sổ thí nghiệm và bản nháp. [#101](https://github.com/maithedung79/NeuroStudio-LAILA/issues/101) sau diễn tập. | Thử tải, mất broker, đầy đĩa và quay lui trên kho tạm. Kiểm tra chẩn đoán đã loại dữ liệu riêng, tuổi bản sao lưu, thời gian phục hồi và mức mất dữ liệu cho phép. |

**Nghiệm thu thực địa** tiếp tục song song. Ghi riêng kết quả máy thứ hai ngắt mạng ở [#56](https://github.com/maithedung79/NeuroStudio-LAILA/issues/56), GPU ở [#60](https://github.com/maithedung79/NeuroStudio-LAILA/issues/60), thiết bị di động và Safari thật ở [#66](https://github.com/maithedung79/NeuroStudio-LAILA/issues/66), người dùng mới ở [#67](https://github.com/maithedung79/NeuroStudio-LAILA/issues/67). Tổng hợp bằng chứng Windows và Ubuntu theo [#68](https://github.com/maithedung79/NeuroStudio-LAILA/issues/68). Trước khi tăng số người dùng, đối chiếu [quy trình vận hành](PRODUCTION.md) và quyết định của chủ dự án.

---

## Điểm xuất phát

Phần dưới ghi lại kế hoạch Local và Web ngày 15/12/2026. Các ô đánh dấu lưu yêu cầu ban đầu. Xem [bàn giao](HANDOFF.md) để biết kết quả mới nhất.

| Đã có bằng chứng | Việc còn phải chứng minh |
|---|---|
| [PR #48](https://github.com/maithedung79/NeuroStudio-LAILA/pull/48) kiểm tra bản nháp, xung đột hai tab, bộ cài ZIP cho dữ liệu bảng tải từ giao diện, Iris và khởi động lại trên Ubuntu và Windows. | Cài mới trên máy mất mạng hoàn toàn, nâng cấp từ kho cũ và quay lui với bản sao tương ứng. |
| [Bài CSV](../tests/browser/local_csv.py) nhập và huấn luyện qua API, so sánh trên giao diện, chạy Python đã xuất và phục hồi kho. [Bài engine](../tests/test_engine_pipeline.py) có hồi quy, kiểm tra chéo và phân cụm. | Đi hết hành trình bằng các nút bấm như người dùng, gồm dữ liệu sai, tải lại trang, hủy, thử lại và đổi dự án. |
| [Tài khoản](WEB_ACCOUNTS.md), quyền sở hữu, hạn mức, [broker CPU](DOCKER_CPU.md) và quy trình phục hồi đã có trong kho. | Nghiệm thu trên máy đích, đo tải và kiểm tra vận hành trước khi nhận dữ liệu thật. |

## Nhập đúng dữ liệu

**Local 1 · Ngăn huấn luyện nhầm Iris.** Khi nhập CSV từ trang chủ, ứng dụng tạo dự án mẫu trước khi biết tệp có hợp lệ hay không. [Thử nghiệm trên hai phiên bản](WEB_TEST_REPORT.md#nhập-csv-từ-trang-chủ) cho thấy dự án mẫu vẫn còn sau lỗi. Đây là lỗi chặn nghiệm thu bản local.

1. [ ] Thêm kiểm thử Chromium từ kho trống vào [hành trình local](../tests/browser/local_journey.py). Chọn tệp bằng nút **Nhập CSV**, chỉ dùng API để đối chiếu trạng thái lưu. Chạy thử trên bản cũ để xác nhận bài kiểm thử bắt được lỗi.
2. [ ] Trong [Workspace.tsx](../apps/web/src/Workspace.tsx), rà `importProject`, `upload` và xử lý kết quả tác vụ. Tách bước nhập tệp khỏi tạo dự án. Chỉ lưu dự án mới sau khi nhập thành công với đúng mã dữ liệu. Nếu người dùng đã đổi trang hoặc dự án, cho phép chọn lại tệp đã nhập mà không ghi đè công việc mới.
3. [ ] Phân biệt lỗi ngay lúc gửi, lỗi xử lý sau khi nhận và hủy giữa chừng. Xóa thông báo đang nhập khi kết thúc, giải thích cách sửa bằng Việt/Anh và cho thử lại. Kiểm tra cả đường nhập ZIP ảnh, thư mục và bộ tệp chia sẵn vì dùng chung logic tạo dự án.
4. [ ] Chạy lại trên Windows và Ubuntu, cả chế độ cá nhân lẫn đường nhập CSV có tài khoản. Ghi kết quả theo commit vào [báo cáo](WEB_TEST_REPORT.md).

| Ca nghiệm thu | Kết quả bắt buộc sau khi tải lại trang |
|---|---|
| Tệp rỗng, CSV lỗi dấu nháy, tác vụ bị hủy | Không có dự án mẫu phát sinh. Dự án đang mở giữ nguyên cấu hình, dữ liệu và lịch sử. |
| Sửa tệp rồi thử lại, nhấn gửi hai lần | Chỉ có một dự án mới, đúng dữ liệu. Lượt huấn luyện đầu dùng tệp vừa chọn. |
| Đổi dự án hoặc tải lại khi đang nhập | Không gắn tệp vào dự án khác. Tìm được kết quả thành công trong danh sách dữ liệu hoặc thấy lý do thất bại. |

## Local 2–5 · Hoàn thiện sản phẩm

Thực hiện theo thứ tự dưới đây. Mỗi dòng là một phần có thể trình diễn riêng. Với chức năng đã có, chạy thử trước và chỉ bổ sung phần còn thiếu.

| Mốc | Trải nghiệm cần hoàn thiện | Điều kiện nghiệm thu |
|---|---|---|
| **2A · Trang chủ và dự án** | Mở lần đầu có hướng dẫn, mẫu Iris và Diabetes, nhập tệp, tìm dự án gần đây và tiếp tục đúng bước. Làm rõ trạng thái trống, đang lưu, lỗi, xung đột và thùng rác. | Người mới tạo được dự án. Hai tab sửa cùng lúc vẫn giữ được cả hai phương án. Mở lại sau khi khởi động lại, phục hồi phiên bản, nhân bản và khôi phục từ thùng rác đều đúng dữ liệu. |
| **2B · Dữ liệu và mô hình** | Xem trước cột và kiểu, giá trị thiếu, dòng trùng, nhãn, đặc trưng và tỷ lệ chia. Chọn phân loại hoặc hồi quy, nối khối, sửa tham số và xem lỗi ngay tại khối. | Chạy CSV tiếng Việt với cột đích không ở cuối, cả tệp đơn và bộ chia sẵn. Chặn nhãn sai và trùng dữ liệu giữa các tập. Chỉ học tham số tiền xử lý trên tập huấn luyện. |
| **2C · Huấn luyện và kết quả** | Theo dõi hàng đợi, tiến độ, tài nguyên, hủy và chạy lại. Hiển thị phiên bản dự án, dữ liệu, cách chia, mô hình và chỉ số của từng lượt. | Tải lại khi đang chạy vẫn thấy đúng lượt. Huấn luyện hai cấu hình trên tập train, so sánh trên cùng tập validation. Cảnh báo rõ khi khác dữ liệu hoặc cách chia. Kiểm thử riêng phân loại và hồi quy, chỉ đánh giá tập test sau khi chọn mô hình. |
| **2D · Dự đoán và xuất** | Nhập mẫu mới, giải thích lỗi sai cấu trúc, tải chỉ số và dự án Python kèm hướng dẫn. Phân biệt JSON cấu hình, mô hình đã học, ZIP cài đặt và bản sao lưu. | Cùng một mẫu cho cùng nhãn hoặc giá trị trong sai số đã định giữa giao diện và Python chạy ngoài kho mã. Kiểm tra gói xuất không mang theo CSV riêng. |
| **3 · An toàn dữ liệu và cài đặt** | Chẩn đoán thiếu thư viện, dung lượng và quyền ghi. Sao lưu có kiểm tra toàn vẹn, khôi phục sang thư mục mới, nâng cấp và quay lui. | Thử ngắt ứng dụng, ZIP hỏng, hết chỗ trên ổ thử, đường dẫn có dấu và khoảng trắng. Đối chiếu lịch sử, kết quả và tiến độ học sau phục hồi. Huấn luyện lại được, kho gốc nguyên vẹn. |
| **4A · Khám phá và học tập** | Hoàn thiện phân cụm, giảm chiều, biểu đồ, xuất kết quả, bài học song ngữ, câu hỏi và lối vào bài thực hành. | Dùng dữ liệu nhỏ cho từng phương pháp được công bố. Mở lại đúng tiến độ học. Khi thiếu UMAP, hướng dẫn cài hoặc chọn phương pháp sẵn có. |
| **4B · Mô hình nâng cao** | Kiểm tra trình dựng mạng, PyTorch CPU, ảnh, văn bản, âm thanh và chuỗi thời gian. Nêu rõ dung lượng, trọng số cần tải, phần cứng và khả năng tiếp tục từ checkpoint. | Lập bảng cho từng bài toán trong [danh sách tính năng](../README.md#features). Mỗi bài được công bố có mẫu nhỏ, kết quả thực và kiểm tra xuất nếu hỗ trợ. Ghi riêng cấu hình GPU đã thử. Máy chỉ có CPU vẫn làm được toàn bộ phần bảng. |
| **5 · Bản local dùng hằng ngày** | Rà tất cả màn hình trên máy tính, màn hình hẹp, bàn phím, sáng/tối/tương phản cao, Việt/Anh. Hoàn thiện hướng dẫn cài, trợ giúp tại chỗ và cách báo lỗi đã bỏ dữ liệu nhạy cảm. | Người chưa tham gia phát triển tự hoàn thành bài CSV và khôi phục theo hướng dẫn. Ghi các bước cần trợ giúp, sửa và thử lại. Mọi nút đều có phản hồi. Không còn lỗi gây mất dữ liệu hoặc chạy nhầm mô hình. |

### Cách tổ chức kiểm thử

- Mỗi thay đổi đi từ một tình huống người dùng đến bài thử tái hiện, bản sửa nhỏ và kiểm thử hồi quy. Giữ đường chạy nhanh cho máy chỉ có CPU. Tách các bài cần tải trọng số lớn hoặc GPU để báo rõ cấu hình đã kiểm tra.
- Với tính năng nâng cao, kiểm tra lần lượt phân loại ảnh, phân đoạn, phát hiện vật thể, tái tạo ảnh, phân loại văn bản, sinh văn bản, phân loại âm thanh và dự báo chuỗi thời gian. Mỗi mẫu phải đi từ nhập dữ liệu đến dự đoán hoặc kết quả tương ứng. Kiểm tra cả khi thiếu thư viện và khi không đủ bộ nhớ.
- Khi thử với người mới, ghi thời gian đến lần huấn luyện thành công đầu tiên, bước bỏ dở và số lần cần người hướng dẫn. Ưu tiên sửa những bước khiến họ chọn sai dữ liệu hoặc không thể tiếp tục. Thử lại trên kho sạch.

### Điều kiện chuyển sang web

- [ ] **Bằng chứng cho từng tính năng.** Ghi phiên bản, hệ điều hành, trình duyệt, gói thư viện, dữ liệu giả, kết quả mong đợi và thực tế, liên kết bài thử hoặc lý do chưa chạy. Đánh dấu riêng phần chưa thử và lỗi còn mở. Chưa đạt nếu còn thiếu hành trình cốt lõi hoặc có lỗi làm sai kết quả.
- [ ] **Bản cài tái lập được.** Trên Windows x64 và Ubuntu x86-64, kiểm tra mã nguồn, wheel và ZIP đúng nền tảng. Thử gói CSV trên máy sạch đã ngắt mạng, chạy Iris và CSV, đóng rồi mở lại. Với gói phân tích và PyTorch CPU, kiểm tra riêng những thư viện đã chọn và ghi rõ dữ liệu hay trọng số phải chuẩn bị trước.
- [ ] **Chất lượng giao diện.** Chạy Chromium trên cả hai hệ điều hành, thêm Firefox và WebKit cho các luồng chính. Kiểm tra ở 320 px và trên máy tính, điều hướng bàn phím, tiêu điểm hộp thoại, thông báo lỗi, tải xuống và phục hồi. Đối chiếu trên thiết bị thật trước khi công bố hỗ trợ.
- [ ] **Không làm hỏng phần đã có.** [CI](../.github/workflows/ci.yml) của đúng commit phải đạt. Chạy riêng các bài cần môi trường đặc biệt. Kiểm tra kho cũ, tài khoản A/B và bản cá nhân không nhìn thấy dữ liệu của nhau.

## Web 1–3 · Từ thử nghiệm riêng đến vận hành

| Thứ tự | Phạm vi | Tiêu chí trước khi mở rộng |
|---|---|---|
| **1 · Website có tài khoản trên máy thử** | Trang giới thiệu, demo, hướng dẫn, đăng ký và xác minh, đăng nhập, đặt lại mật khẩu, trang cá nhân, dung lượng, tải và xóa dữ liệu. Dùng lại luồng dự án local, hướng dẫn chuyển JSON và gắn lại tệp riêng. | Hai tài khoản chạy song song, đăng xuất hoặc đổi phiên giữa hai tab. Không đọc chéo dự án, tệp, tác vụ, kết quả hay bản nháp. Không tự gán kho local cho tài khoản mới. Dùng hộp thư thử. |
| **2 · Nhóm dùng thử trên máy chủ riêng** | HTTPS, email, hàng đợi công bằng, hạn mức, trang trạng thái và hướng dẫn khi dịch vụ gián đoạn. Chỉ mở tác vụ bảng được broker CPU hỗ trợ. | Theo [quy trình vận hành](PRODUCTION.md), đo độ trễ và thời gian chờ trên tải dự kiến. Thử mất broker, gần đầy đĩa, khởi động lại và phục hồi. Web vẫn lưu được dự án khi CPU dừng, không chuyển sang chạy trực tiếp hay cấp quyền Docker cho web. |
| **3 · Phát hành có kiểm soát** | Trang trợ giúp, quyền riêng tư, chính sách lưu/xóa dữ liệu, tiếp nhận phản hồi, giám sát, cảnh báo, tài liệu vận hành và quay lui. | Chủ dự án duyệt máy đích, tên miền, dịch vụ thư, quy mô, ngân sách và người trực. Chốt ngưỡng tải, thời gian phục hồi và mức mất dữ liệu cho phép. Diễn tập đạt rồi mới tăng số người dùng. |

Giữ việc cài engine, sao lưu toàn máy và mã Python tùy chỉnh ở phía máy cá nhân hoặc người vận hành. Chỉ mở thêm tác vụ nâng cao trên web sau khi có cách ly, giới hạn tài nguyên và kiểm thử riêng. Kế hoạch này chưa phải quyết định triển khai hay phát hành.

---

## Kế hoạch gốc của nhóm · 26/11/2026

Phần dưới lưu lại lịch phân công và nhận định ở thời điểm lập kế hoạch. Theo dõi tiến độ hiện tại ở [bàn giao](HANDOFF.md) và [báo cáo kiểm thử](WEB_TEST_REPORT.md).

> **Dự án:** Neuro Studio — LAILA AI Project (`maithedung79/NeuroStudio-LAILA`)  
> **Phiên bản hiện tại:** `0.0.1b1` (Beta)  
> **Đơn vị thực hiện:** Ban Chuyên Môn — Câu lạc bộ AI Lê Quý Đôn (LAILA)  
> **Kế hoạch gốc** 26/11/2026
>
> **Cập nhật 14/12/2026** trên nhánh tích hợp [PR #42](https://github.com/maithedung79/NeuroStudio-LAILA/pull/42). Ngoài phạm vi ban đầu, nhóm đã bổ sung dịch vụ CPU riêng, hạn mức dung lượng, vòng đời tài khoản qua SMTP và thử nghiệm vận hành HTTPS. Xem [15 issue](TEAM_ISSUES.md), [kết quả kiểm thử](WEB_TEST_REPORT.md) và [các bước còn phải xác nhận](PRODUCTION.md). Lịch và phạm vi gốc bên dưới được giữ để đối chiếu.

---

## 1. Khảo sát hiện trạng Neuro Studio (`0.0.1b1`)

Neuro Studio hiện là một **ứng dụng Machine Learning trực quan chạy cục bộ cho một người dùng (single-user, local-first)**, kết hợp giao diện React trên trình duyệt với tầng thực thi Python thực (`scikit-learn`, `PyTorch`, `transformers`, `umap-learn`).

### 1.1. Các chức năng đã có
| Phân hệ | Thành phần mã nguồn chính | Khả năng hiện tại |
|---|---|---|
| **Visual Studio (5 Labs)** | `src/neurostudio/core/`, `compiler.py`, `engine/layers.py`, `engine/portable.py` | Kéo-thả `DataGraph`, `ModelGraph`, `ExperimentGraph`; 8 classifier + 8 regressor (`sklearn`), 100+ khối tensor PyTorch; chống rò rỉ dữ liệu (`Split` trước `Imputer`/`Scaler`/`OneHotEncoder`/`PCA`, kiểm tra trùng lặp chéo tập); sinh code và xuất dự án Python độc lập. |
| **Task Studio** | `advanced_schema.py`, `engine/tasks.py`, `task_datasets.py`, `task_export.py` | 8 bài toán có giám sát: Image Classification (15 backbone torchvision), Segmentation (U-Net), Detection (Faster R-CNN), Image Reconstruction (Autoencoder/VAE), Text Classification (BiGRU/Transformer/BERT/LoRA), Text Generation, Audio Classification, Time-Series Forecasting. |
| **Exploration Studio** | `exploration_schema.py`, `engine/exploration.py`, `exploration_export.py` | Phân cụm KMeans/DBSCAN/Agglomerative + giảm chiều PCA/t-SNE/UMAP và xuất pipeline độc lập. |
| **LAILA Academy** | `curriculum.json`, `apps/web/src/LearningStudio.tsx` | 12 bài học song ngữ Việt/Anh gắn nguồn học liệu mở và bài kiểm tra quiz lưu tiến độ. |
| **Vận hành & Bảo toàn** | `launcher.py`, `supervisor.py`, `worker.py`, `setup.py`, `backup.py`, `offline.py` | Tách biệt API server (không import `torch`/`sklearn`) với ML worker subprocess; cài môi trường side-by-side qua `uv` + `--require-hashes`; backup/restore workspace và tạo gói cài offline. |

### 1.2. Các hạn chế hiện tại khi hướng tới môi trường nhiều người dùng (Multi-user)
1. **Chưa có định danh tài khoản & xác thực người dùng:** `src/neurostudio/api.py` hiện chỉ cấp một token phiên ngẫu nhiên toàn cục (`neuro_session` cookie + header `X-NeuroStudio`) dùng chung cho mọi request trên máy cục bộ và khóa cứng `Host` ở loopback (`127.0.0.1`, `localhost`, `::1`).
2. **Chưa có sở hữu & cách ly dữ liệu:** Các bảng `projects`, `archived_projects`, `jobs`, `datasets`, `progress` trong `studio.db` (`src/neurostudio/storage.py`) chưa có trường `owner_id`; mọi client đều thấy và chỉnh sửa được toàn bộ dữ liệu chung.
3. **Worker chạy trực tiếp trên máy chủ (chưa sandbox):** `Supervisor` (`src/neurostudio/supervisor.py`) chạy tuần tự một job tại một thời điểm bằng quyền hệ điều hành hiện tại; các tính năng custom metric/loss (`exec()` trong `src/neurostudio/engine/objectives.py`) và `joblib.load` không an toàn nếu mở cho nhiều người dùng bên ngoài mà chưa cách ly container.
4. **Nợ kỹ thuật giao diện & kiểm thử:** Giao diện React tập trung lớn trong `apps/web/src/main.tsx` (~74 KB) với `type Any = any`; trước Tuần 1 chưa có thư mục `tests/` (đã bổ sung bộ 16 test `pytest` + `ruff` + CI trong Tuần 1).

---

## 2. Mục tiêu giai đoạn hiện tại (Đợt 1: 5 tuần, 27/11 – 31/12/2026)

Chuyển đổi nền tảng lõi của Neuro Studio từ **chế độ không có tài khoản** sang **kiến trúc hỗ trợ tài khoản, xác thực phiên và cách ly dữ liệu theo chủ sở hữu**, đồng thời chuẩn bị đề xuất kỹ thuật (RFC) cho cách ly worker huấn luyện bằng Docker ở giai đoạn sau.

### Phạm vi TRONG đợt 1 (In-scope)
- Thiết lập CI/CD chuẩn hóa (`ruff`, `pytest`, build Frontend, build wheel, branch protection trên `main`) và bộ tài liệu nền tảng (`docs/`).
- Hệ thống tài khoản: CSDL người dùng (mật khẩu băm an toàn), dịch vụ xác thực & quản lý phiên/token, API đăng ký / đăng nhập / đăng xuất / lấy thông tin phiên (`/api/v1/auth/*`).
- Giao diện React đăng ký, đăng nhập, quản lý trạng thái phiên và bảo vệ điều hướng trang.
- Mở rộng CSDL & tầng phân quyền sở hữu tài nguyên (ưu tiên `projects` và mở rộng dần sang `datasets`/`jobs` theo thiết kế), áp dụng cho cả nhóm API đọc (`read_routes`) và API ghi (`write_routes`).
- Nghiên cứu và lập đề xuất kiến trúc cách ly training worker bằng Docker (`docs/DOCKER_WORKER_RFC.md`).
- Bộ kiểm thử tích hợp xác thực & cách ly dữ liệu end-to-end giữa nhiều tài khoản.

### Phạm vi NGOÀI đợt 1 (Out-of-scope — để dành Giai đoạn 2)
- Chưa mở chạy mã Python tùy chỉnh (`metric_code`/`loss_code`) từ người dùng công khai trên Internet; chưa triển khai cụm Docker worker production.
- Chưa thêm OAuth bên thứ ba (Google/GitHub login), quên mật khẩu qua email hay phân quyền vai trò phức tạp (RBAC tổ chức).
- Chưa thay đổi logic lõi huấn luyện ML trong `src/neurostudio/engine/`.

---

## 3. Lộ trình triển khai 5 tuần (27/11 – 31/12/2026)

> **Nguyên tắc phối hợp:** Mọi module trong cùng một tuần được chia tách độc lập qua **hợp đồng giao diện** (xem `docs/API.md` và `docs/ARCHITECTURE.md`) và kiểm thử bằng `mock/fake` để không ai phải chờ người khác hoàn thành mới bắt đầu code.

> **Cập nhật hạn nộp từ T2 (04/12/2026):** Mỗi tuần có đủ 7 ngày từ thứ Sáu đến hết thứ Năm. Hạn cuối là **23:59 giờ Việt Nam** vào 10/12 (T2), 17/12 (T3), 24/12 (T4) và 31/12 (T5). Review/tích hợp bắt đầu từ ngày kế tiếp, không yêu cầu cộng tác viên nộp sớm để dành thời gian review. **T1 giữ nguyên.** Lịch tích hợp cuối đợt chuyển sang sau hạn T5, từ **01/01/2027**; không còn yêu cầu chốt merge trong ngày 31/12. Phân công T2 hiện hành nằm trong issues #3–#8, #16 và docs/CONTRIBUTING.md.

| Tuần | Mốc thời gian | Trọng tâm kỹ thuật | Module / Đầu việc độc lập | Thời điểm tích hợp |
|---|---|---|---|---|
| **T1** | 27/11 – 03/12 | **Nền tảng & CI** *(Hoàn thành sớm)* | CI (`ruff`, `pytest`, Frontend build, Branch Protection); bộ 5 tài liệu `docs/`; danh sách GitHub Issues. | Đã hoàn tất trên `main` trước khi mở T2. |
| **T2** | 04/12 – 10/12 | **Lõi xác thực Backend (Song song)** | 1. API Router đăng ký/đăng nhập (mock repo/service)<br>2. CSDL tài khoản (`users` schema, migration, repository)<br>3. Dịch vụ xác thực (hash password, token/session, middleware)<br>4. Khung contract test & rà soát đồng bộ giao diện | Ghép 3 module Backend thật ở **T3**. |
| **T3** | 11/12 – 17/12 | **Tích hợp Auth Backend + UI Auth + Docker RFC** | 1. Tích hợp router + repo + auth service thành API chạy thật<br>2. Dựng 2 trang React Đăng nhập / Đăng ký (API giả lập)<br>3. Nghiên cứu cách ly worker huấn luyện bằng Docker (`docs/DOCKER_WORKER_RFC.md`) | Kết nối UI với API thật ở **T4**. |
| **T4** | 18/12 – 24/12 | **Nối UI Auth + Schema & Logic Ownership** | 1. Kết nối giao diện React với API Auth thật + quản lý phiên & bảo vệ route<br>2. Bổ sung thông tin sở hữu tài nguyên trong `studio.db` + migration bảo toàn dữ liệu cũ<br>3. Xây dựng cơ chế/dependency kiểm tra quyền sở hữu tài nguyên (test giả lập) | Áp dụng ownership vào toàn bộ API ở **T5**. |
| **T5** | 25/12 – 31/12 | **Phân quyền API Đọc/Ghi + Chuẩn bị kiểm thử E2E** | 1. Phân quyền API ghi (`write_routes`), test độc lập, hạn 23:59 ngày 31/12<br>2. Phân quyền API đọc/liệt kê (`read_routes`), test độc lập, cùng hạn 23:59 ngày 31/12<br>3. Chuẩn bị fixture, contract test và kịch bản E2E bằng fake trong tuần | Trưởng ban đăng ký router chính, review và chạy E2E với module thật **từ 01/01/2027**, sau hạn nộp của cả hai nhánh; chốt merge khi đủ kiểm tra. |

---

## 4. Định hướng Giai đoạn 2 (sau 31/12/2026)

1. **Cách ly thực thi huấn luyện** đã có [broker CPU](DOCKER_CPU.md) và hạn mức theo tài khoản. Tiếp tục xác minh giới hạn cgroup, đĩa và vận hành trên máy chủ đích theo [hướng dẫn](PRODUCTION.md).
2. **Hàng đợi đa người dùng:** Đã có hạn mức 3 tác vụ mỗi tài khoản và luân phiên người dùng. Tiếp tục đo tổng thời gian CPU cho từng tài khoản.
3. **Tái cấu trúc Frontend:** Tách `apps/web/src/main.tsx` thành các module theo trang/feature và thay thế `type Any = any` bằng kiểu TypeScript đầy đủ.
4. **Mở rộng Visual ModelGraph:** Hỗ trợ đầu vào 1D/chuỗi cho các lớp `Conv1D`, `RNN`/`GRU`/`LSTM`, `TransformerEncoderLayer` vốn đã tồn tại trong `engine/layers.py`.

---

## 5. Tài liệu liên quan

- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Kiến trúc hệ thống hiện tại và thiết kế tài khoản, phân quyền, cách ly dữ liệu.
- [docs/API.md](API.md) — Đặc tả API xác thực và hợp đồng giao diện Python giữa các module T2–T5.
- [docs/SETUP.md](SETUP.md) — Hướng dẫn cài đặt môi trường và chạy kiểm thử cục bộ.
- [docs/CONTRIBUTING.md](CONTRIBUTING.md) — Quy trình Git/GitHub, tiêu chuẩn PR và quy tắc review.
