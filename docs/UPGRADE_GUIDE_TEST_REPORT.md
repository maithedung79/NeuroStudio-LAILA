# Hướng dẫn nâng cấp #141 — kết quả thực tế

Base: PR #157 tại `372a4f6`. Mã giao diện/Python và static assets được đóng trong wheel sạch, cài không editable với core-runtime.lock + engine-base.lock và `uv pip check`. Build ID đã thử: **0.0.1b1+83784699de69**. SHA chính xác của mã nguồn nằm trên PR chứa báo cáo này; metadata wheel có `git_sha=null` vì wheel được dựng trước commit.

Máy thử Windows x64, Python 3.12.10, Node 24.13.1, Playwright 1.62.0. Tất cả kho là dữ liệu tổng hợp trong thư mục tạm, có dấu và khoảng trắng. Không thay đổi VPS, firewall, tài khoản, khóa hoặc antivirus hệ thống.

| Kiểm tra | Kết quả |
|---|---|
| `npm --prefix apps/web test` | 96 đạt, không bỏ qua. Có ca schema lạ, HTML, trường riêng, quá 64 KiB, thiếu metadata, cùng version nhưng khác Build ID và hash UTF-8 của đường dẫn tiếng Việt. |
| `npm --prefix apps/web run build`, wheel build/install, `uv pip check`, Ruff, `git diff --check` | Đạt. Hướng dẫn song ngữ được sinh sau Vite vào static/upgrade-guide.txt và nằm trong wheel. README.txt của ZIP mới chứa cùng hướng dẫn. |
| `pytest -q -rs` | 379 đạt, 29 bỏ qua, 7 cảnh báo, 338.57 giây. Những ca bỏ qua cần PyTorch, Linux/broker hoặc Docker ngoài môi trường Windows hiện tại. |
| Nhóm maintenance/install/verify/identity/delivery | 51 đạt, 3 bỏ qua. |
| Chromium 151.0.7922.34 | PASS: wheel thật; VI/EN, 1440/320 px, 3 theme, biên nhận khớp/khác/sai/schema lạ/quá lớn; đọc tệp cũ hoàn tất muộn không thay tệp mới; rời trang quay lại không lưu biên nhận. |
| Firefox 153.0 và WebKit 26.5 trên Windows | Cùng kịch bản PASS. Không coi WebKit trên Windows là Safari hoặc thiết bị vật lý. |
| Clipboard/tải hướng dẫn | Khi clipboard bị chặn, focus và chọn văn bản để sao chép thủ công. Văn bản tải về có placeholder cố định, không có đường dẫn kho/máy hiện tại. Hướng dẫn tĩnh đọc được độc lập sau khi tắt app. |
| Trạng thái kho mới | Bài wheel thật tìm thấy queue=null; đã sửa để hiện Chưa xác định và không làm trắng trang. Profile/Build ID thiếu cũng không được coi là khớp. |
| API/mạng | Chọn/đọc biên nhận, sao chép và tải hướng dẫn không phát sinh thao tác ghi API. Browser context chặn mọi yêu cầu ngoài loopback. Chromium/WebKit không có yêu cầu ngoài; Firefox có 1 yêu cầu từ antivirus Kaspersky chèn vào, đã chặn và ghi riêng. Không sửa antivirus để làm bài thử xanh. |
| `local_a11y_and_help.py --browser chromium` | PASS toàn bộ màn hình local, VI/EN, 3 theme, 1440/320 px, bàn phím, chẩn đoán và phần hướng dẫn mới. Đây là tự động hóa, không phải thử người mới. |
| ZIP từ wheel đã sửa | 125054611 byte, SHA-256 `08311f425b4831c517989fec52fc7abe6242879d09912a25273d63a129b205c5`, Build ID `0.0.1b1+83784699de69`. `tests/ops/side_by_side_upgrade.py` PASS: hai revision/hai lượt CSV, hash/evaluation, inference, train thêm, giữ kho cũ, quay lại và mở lại bản mới. Lượt này dùng hai môi trường độc lập của cùng build; phép thử hai Build ID khác nhau được ghi riêng trong báo cáo #140. |

Lệnh tái hiện (dùng Python của wheel sạch, không editable):

```text
python tests/browser/local_upgrade_guide.py --python <WHEEL_PYTHON> --browser chromium
python tests/browser/local_upgrade_guide.py --python <WHEEL_PYTHON> --browser firefox
python tests/browser/local_upgrade_guide.py --python <WHEEL_PYTHON> --browser webkit
python tests/browser/local_a11y_and_help.py --python <WHEEL_PYTHON> --browser chromium
python tests/ops/side_by_side_upgrade.py --bundle <SIGNED_TEST_FIXTURE_ZIP>
```

Runner đầu tiên cần môi trường có Playwright 1.62.0 và browser đã chuẩn bị. Runner ops sinh khóa thử trong RAM, không tạo khóa phát hành thật. Gói được chuẩn bị khi máy có mạng; cài dependencies dùng offline/no-index, không chứng minh máy đích ngắt mạng vật lý. Chưa có Linux thật, gói analysis/cpu, điện thoại thật hay người mới (#56/#67/#68); các mốc đó giữ mở. Hướng dẫn lệnh Linux đã đối chiếu cú pháp, chưa chạy trên shell Linux ở lượt này.

Ảnh chỉ chụp vùng hướng dẫn, không chứa đường dẫn kho riêng: [1440 EN](../assets/screenshots/upgrades/upgrade-1440-en.png), [320 VI](../assets/screenshots/upgrades/upgrade-320-vi.png), [khác Build ID](../assets/screenshots/upgrades/upgrade-receipt-different.png), [các trường đối chiếu](../assets/screenshots/upgrades/upgrade-receipt-match.png). Trường khớp không xác nhận tệp biên nhận có nguồn tin cậy hoặc còn mới; kiểm tra chữ ký thuộc công cụ B1/B2.

Quay lui giao diện bằng bản cài trước với kho cũ; không đưa kho sao chép đã nâng schema vào ứng dụng cũ. Khi công cụ gặp gián đoạn, giữ nguyên tệp, đọc status và dùng đích mới; không có API chạy lệnh từ trình duyệt.
