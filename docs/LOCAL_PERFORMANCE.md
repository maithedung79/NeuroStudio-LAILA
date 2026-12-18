# Đo hành trình LAILA Local trên bản cài từ wheel

Bộ đo cho #132 dùng kho tạm, chạy trên loopback và không nhận đường dẫn kho người dùng. So sánh hai SHA trên cùng máy, cùng cấu hình, cùng trình duyệt. Tắt các bài test hoặc tiến trình nặng khác trong lúc đo. Không dùng số mili giây bên dưới làm ngưỡng CI.

## Chạy từ thư mục gốc

Ví dụ cho Linux với Chromium đầy đủ đã cài và một checkout sạch. Chuẩn bị các gói trước khi ngắt mạng. Dùng Python 3.12, Playwright 1.62.0 và lock cho bản bảng. Nếu vừa sửa giao diện, build lại asset theo CI trước khi tạo wheel.

```bash
uv sync --locked --extra dev --extra engine
uv run --no-sync pytest -q tests/browser/test_performance_stats.py
out=$(mktemp -d)
uv build --wheel --out-dir "$out/dist"
uv venv "$out/env" --python 3.12
wheel="$out/env/bin/python"
uv pip install --python "$wheel" --require-hashes -r src/neurostudio/core-runtime.lock -r src/neurostudio/engine-base.lock
uv pip install --python "$wheel" --no-deps "$out"/dist/*.whl
uv pip check --python "$wheel"
uv run --no-project --python 3.12 --with playwright==1.62.0 python tests/browser/local_performance.py \
  --python "$wheel" --browser chromium --chromium /usr/bin/chromium \
  --scenario all --repeat 5 --idle-seconds 30 --report "$out/baseline.json"
```

Chọn đường dẫn báo cáo mới cho mỗi lần chạy. Trên Windows dùng Python ở `env/Scripts/python.exe` và đường dẫn trình duyệt tương ứng. Khi bỏ `--chromium`, cài Chromium đầy đủ qua Playwright, vì bài tab ẩn cần trình duyệt đầy đủ. Dùng `--scenario empty` hoặc `--scenario large` để tách ca. Dùng `--repeat 1 --idle-seconds 2` để kiểm tra nhanh. Có thể thêm `--headed` khi có màn hình.

## Đọc số liệu

- Mỗi kịch bản có một lượt đầu `first` để làm ấm và N lượt `samples` với context trình duyệt và launcher mới. `summary_ms` chỉ tính N lượt, ghi trung vị, nhỏ nhất, lớn nhất và p95 theo thứ hạng gần nhất từ 20 mẫu. Lượt đầu không bảo đảm cache hệ điều hành trống.
- `launcher` tính đến khi lấy được phiên local sau kiểm tra trang gốc. `home` bắt đầu lúc điều hướng sau khi kiểm tra số lượng qua API và kết thúc khi nút tạo hoặc mở dự án vượt kiểm tra thao tác của Playwright. Hai mốc đo tách biệt, không cộng thành thời gian mở nguội.
- `empty` bắt đầu với 0 dự án và 0 job. `csv` tính từ thao tác nhập đến lúc thấy nhãn target và thống kê 120 dòng tổng hợp. `metric` tính từ thao tác train đến khi thấy validation accuracy. Bài còn đợi trạng thái hoàn tất.
- `large` tạo 50 dự án Iris, 6 lượt train thật cùng dữ liệu và cách chia tập. Sau khi dừng app mới thêm 494 mục inference tổng hợp để đẩy các lượt train ra khỏi 200 mục gần nhất. Mỗi lần thử dùng một bản sao riêng. `switch` đo mở dự án 49 từ 48 đến khi đúng tiêu đề và mã lượt. `table_N` và `chart_N` cùng bắt đầu ở nút Đối chiếu. Mốc sau cần bảng và đủ N đường. Không cộng hai mốc. Đây là thời gian quan sát qua bộ kiểm thử, có cả độ trễ kiểm tra DOM.
- `traffic` đếm yêu cầu do trang phát ra theo nhóm đường dẫn, byte thân phản hồi đã hoàn tất, số đồng thời cao nhất, số lỗi vận chuyển và số đang chờ khi chụp. HTTP 500 có phản hồi khác với lỗi vận chuyển. Không tính API dùng để dựng kho. Mọi đường dẫn ngoài danh sách được gộp vào `other`.
- `idle` đo riêng khi đang xem lượt đã xong, lúc tab hiện, lúc ẩn và 3 giây sau khi quay lại. Chromium dùng hồ sơ tạm và cổng DevTools ngẫu nhiên trên loopback để tắt giả lập focus của Playwright. Kiểm tra trạng thái ẩn ở cả hai đầu khoảng đo. Trình duyệt khác có thể trả `hidden: null` nếu không ẩn được tab. Không xem giá trị thiếu là 0.
- `faults` giữ bài học 3 giây, ghi nhận danh sách có hiện trước phản hồi hay chưa, giữ một phản hồi chi tiết 1,7 giây và trả 500 cho một lịch sử khi đối chiếu. Phải thấy phản hồi 500 và cảnh báo. Nhóm này tách khỏi mẫu tính tốc độ.

Nếu có lỗi, timeout hoặc hủy, chạy lại bằng lệnh trên sau khi tìm nguyên nhân. Không thay mẫu lỗi bằng số 0. Báo cáo chỉ được mở để ghi sau khi kết thúc các ca. Khi chia sẻ chỉ dùng JSON đã kiểm tra, tránh đính kèm log launcher, dữ liệu và đường dẫn riêng. Để bỏ phép đo, bỏ qua lệnh benchmark. Không có thay đổi cấu hình hay schema ứng dụng.
