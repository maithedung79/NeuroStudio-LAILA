# Chạy Neuro Studio với tài khoản

Phiên bản mã nguồn này mở trang đăng nhập tiếng Việt theo mặc định. Bạn có thể chuyển sang tiếng Anh, chọn giao diện sáng, tối hoặc tương phản cao. Dữ liệu nằm trong thư mục làm việc của máy chủ. Khi chạy trên máy cá nhân, chính máy đó là máy chủ.

Nếu phụ trách máy chủ, xem [vận hành HTTPS và phục hồi](PRODUCTION.md). Nếu thấy thông báo dịch vụ CPU tạm dừng, bạn vẫn có thể xem và lưu dự án. Trang sẽ tự cập nhật khi kết nối trở lại. Kiểm tra trạng thái lượt chạy cũ trước khi gửi lại.

## Bắt đầu trên máy cá nhân

Dùng Python 3.12, uv và Node.js 22 trở lên. Trong thư mục gốc của repository, chạy các lệnh sau để có sẵn scikit-learn và bộ dữ liệu Iris.

```bash
uv sync --extra engine --extra dev --locked
npm ci --prefix apps/web --no-audit --no-fund
npm run build --prefix apps/web
uv run --no-sync neurostudio --data-dir ./.tmp-workspace
```

Mở địa chỉ mà launcher in ra, thường là [http://127.0.0.1:8765](http://127.0.0.1:8765). Nên dùng cùng một tên máy trong suốt phiên. Trình duyệt lưu cookie của `localhost` và `127.0.0.1` riêng biệt.

1. Chọn **Đăng ký**. Nhập tên đăng nhập, email và mật khẩu 8–128 ký tự. Tên hiển thị có thể bỏ trống. Sau khi đăng ký thành công, ứng dụng xác nhận phiên rồi mở trang dự án.
2. Mở **Iris · Logistic regression**. Xem cách chia mẫu ở **Dữ liệu**, chọn mô hình rồi vào **Huấn luyện**. Khi lần chạy hoàn tất, vào **Đánh giá**. Dùng kết quả kiểm định để chọn cấu hình trước khi đánh giá tập kiểm tra.
3. Mở **Xuất dự án** để lấy mã nguồn Python và mô hình từ một lần chạy hoàn tất. Xem **Quản lý tác vụ** nếu công việc đang chờ.
4. Nhấn vào ảnh đại diện để đổi tên hiển thị, đổi mật khẩu hoặc đăng xuất. Đổi mật khẩu yêu cầu mật khẩu hiện tại và kết thúc các phiên cũ trên mọi thiết bị. Đăng xuất chỉ kết thúc phiên hiện tại.

Nếu dùng mã nguồn đã kèm thư mục `src/neurostudio/static/`, có thể dùng `bash start.sh` trên Linux hoặc `"Start Neuro Studio.cmd"` trong Command Prompt của Windows. Các launcher này chuẩn bị môi trường lõi. Nếu mục **Môi trường** báo thiếu công cụ huấn luyện, hãy dừng máy chủ, chạy lại với `--local` và cùng `--data-dir`, vào **Máy & cài đặt** rồi chọn bộ ML nhẹ cho Iris/CSV hoặc PyTorch cho mạng nơ-ron. Đợi cài xong, dừng launcher và mở lại ở chế độ tài khoản. Người dùng máy chủ chung cần liên hệ người vận hành.

Khi phát triển, có thể chạy API cổng 8765 cùng Vite bằng [hai terminal](SETUP.md). Truy cập URL của Vite và để proxy giữ nguyên Host. Hãy dùng một thư mục dữ liệu thử nghiệm riêng. Các bản ZIP beta cũ không chứa giao diện mới.

## Làm việc giữa nhiều tab

- Trình duyệt tự lưu khi bạn ngừng chỉnh sửa khoảng 0,8 giây. Chờ dòng **Đã lưu** trước khi chuyển tài khoản hoặc đóng tab. Dữ liệu chưa lưu trong tab khác có thể bị bỏ khi phiên bị thay thế.
- Tìm dự án theo tên, có thể gõ không dấu. **Nhân bản** tạo một dự án độc lập ở phiên bản đầu tiên. **Thùng rác** cho phép khôi phục dự án đã xóa cùng lịch sử. Các tác vụ của dự án cần kết thúc trước khi xóa.
- Trong **Lịch sử phiên bản**, chọn một bản cũ để xem cấu hình, tải JSON hoặc khôi phục. Khôi phục tạo một phiên bản tiếp theo và giữ toàn bộ lịch sử. Nếu tab khác đã lưu trước, hãy tải lại lịch sử. Với bản nháp bị xung đột, chọn **Lưu thành bản sao** để giữ cả hai phương án.
- Tên hiển thị, đăng nhập và đăng xuất được đồng bộ giữa các tab cùng nguồn. Khi hết phiên, đăng nhập lại để tiếp tục. Công việc đã gửi vẫn chạy khi đóng tab nếu máy chủ vẫn hoạt động.

## Chọn loại tệp cần tải

| Bạn muốn giữ | Nơi tải | Cách dùng lại |
|---|---|---|
| Một cấu hình tại một thời điểm | Dự án → Lịch sử phiên bản → JSON | Dự án của tôi → Nhập JSON |
| Cấu hình mới nhất của từng dự án đang dùng và tiến độ học | Tài khoản của tôi → Tải tệp ZIP | Tài khoản của tôi → Nhập tệp ZIP → Xác nhận nhập |
| Mô hình từ một lượt chạy cụ thể và mã Python | Xuất dự án → Tải Python project | Làm theo README bên trong gói Python |
| Bản sao dữ liệu toàn máy | Người vận hành sao lưu thư mục khi máy chủ đã dừng | Xem hướng dẫn chuyển đổi bên dưới |

ZIP tài khoản gồm `README.txt`, `manifest.json`, `progress.json` và `projects/<id>.json`. Dữ liệu tải lên, mô hình, các lượt chạy, phiên bản cũ, thùng rác và thông tin đăng nhập đều nằm ngoài phạm vi tệp. Khi nhập, mỗi cấu hình trở thành một dự án mới. Tiến độ được bổ sung và các bài đã hoàn thành vẫn được giữ. Với bộ dữ liệu riêng còn thiếu, hãy tải lại tệp nguồn và chọn lại trong **Dữ liệu**.

Mỗi lần nhập ZIP hỗ trợ tối đa 1.000 cấu hình và 64 MiB sau giải nén. Nếu tệp lớn hơn, có thể giải nén trên máy và chọn từng JSON cần nhập. Chỉ dùng các tệp do bạn tạo hoặc có nguồn tin cậy. Cấu hình có thể chứa tên cột hoặc thông tin mô tả riêng tư.

## Nâng cấp từ thư mục cũ

Thư mục dùng chung được chọn theo `--data-dir`, tiếp đến là `NEUROSTUDIO_DATA`. Nếu không đặt, Linux dùng `$XDG_DATA_HOME/NeuroStudio` hoặc `~/.local/share/NeuroStudio`. Windows dùng `%LOCALAPPDATA%\NeuroStudio`. Launcher in đường dẫn khi khởi động.

1. Đợi các tác vụ kết thúc và dừng launcher bằng Ctrl+C. Sao chép **toàn bộ** thư mục dữ liệu tới một vị trí riêng. Giữ cả tệp ẩn, `studio.db`, các tệp SQLite đi kèm, dữ liệu, lượt chạy và bản xuất. Bảo vệ bản sao như dữ liệu gốc vì nó có thể chứa dữ liệu của nhiều tài khoản và khóa ký. Giữ cả mã nguồn cũ để quay lui.
2. Thử bản mới trên một bản sao khác bằng `uv run --no-sync neurostudio --local --data-dir /path/to/workspace-copy`. Kiểm tra số dự án, tên, phiên bản, thùng rác và tiến độ. Khi kiểm tra bản sao chỉ xem thông tin và xuất JSON. Một số đường dẫn dữ liệu cũ là đường dẫn tuyệt đối.
3. Khi mở lần đầu, SQLite nâng `meta.schema` từ `1` lên `2` trong giao dịch. Dự án cũ, thùng rác, bộ dữ liệu, lượt chạy và tiến độ giữ `owner_id = NULL`. Dữ liệu này chỉ hiện trong `--local`. Tài khoản đầu tiên cũng bắt đầu với không gian trống.
4. Dừng bản thử, mở thư mục gốc bằng phiên bản mới. Nếu muốn chuyển một dự án, dùng `--local` để tải JSON trong **Lịch sử phiên bản**, dừng ứng dụng rồi mở lại cùng thư mục ở chế độ tài khoản. Đăng nhập, nhập JSON vào đúng tài khoản và chọn lại dữ liệu riêng. Lịch sử chạy và tiến độ của phiên cục bộ vẫn nằm tại chỗ.
5. Nếu cần quay lui, dừng ứng dụng, giữ riêng thư mục đã nâng cấp rồi phục hồi bản sao trước nâng cấp về đường dẫn ban đầu. Chạy mã nguồn cũ với dữ liệu tương ứng. Tránh dùng bản cũ để ghi vào cơ sở dữ liệu đã nâng cấp.

Chế độ `--local` chỉ dùng trên máy cá nhân với loopback. Các tác vụ cài đặt, chẩn đoán, sao lưu và khôi phục toàn máy có thể chạm tới dữ liệu của mọi tài khoản. Chỉ người vận hành được dùng chế độ này. Không chuyển tiếp cổng của nó qua proxy.

## Quản lý tác vụ

Mở **Quản lý tác vụ** để xem số chỗ còn trống. Mỗi tài khoản có 3 chỗ dùng chung cho nhập dữ liệu, huấn luyện, đánh giá, xuất tệp và các tác vụ nền khác. Khi đầy, chờ một tác vụ kết thúc hoặc hủy tác vụ trong danh sách rồi thử lại. Yêu cầu dừng đang chờ xử lý vẫn chiếm chỗ.

Máy chủ chạy lần lượt từng tác vụ. Các tài khoản có tác vụ sẵn sàng được luân phiên theo lượt, mỗi tài khoản chạy tác vụ cũ nhất trước. Một lượt huấn luyện dài vẫn có thể khiến tài khoản khác phải chờ. Khởi động lại sẽ giữ các tác vụ đã lưu và xếp lại lượt theo thời điểm gửi. Chế độ cá nhân `--local` không giới hạn số chỗ.

## Dùng thử trong nhóm tin cậy

Đây là cấu hình máy chủ thử nghiệm riêng. Đặt dịch vụ sau lớp kiểm soát truy cập của nhóm và proxy HTTPS. Chỉ những người được phép vào URL thử nghiệm mới nên tiếp cận trang đăng ký. Tất cả người dùng chia sẻ CPU, GPU, đĩa và một hàng đợi worker chạy tuần tự. Mỗi tài khoản có tối đa 3 tác vụ chưa kết thúc. Chế độ mặc định chạy worker dưới dạng tiến trình trên máy chủ. Với dữ liệu bảng, có thể chọn [worker Docker CPU](DOCKER_CPU.md) để giới hạn CPU và RAM từng tác vụ. Chưa có hạn mức đĩa cho từng tài khoản. Không đưa dịch vụ ra Internet công cộng.

Ví dụ cho proxy và ứng dụng cùng máy, thay tên miền mẫu bằng tên thực tế.

```bash
uv run --no-sync neurostudio --no-browser --port 8765 --data-dir /srv/neurostudio/data --trusted-origin https://studio.example.org
```

- Chuyển tiếp cả `/` và `/api/` đến `http://127.0.0.1:8765`. Giữ nguyên Host bên ngoài và Origin do trình duyệt gửi. Với Nginx, dùng `proxy_set_header Host $http_host` và tắt bộ đệm cho luồng sự kiện. Cho phép tải tệp với dung lượng phù hợp.
- Nguồn tin cậy phải là một địa chỉ HTTPS chính xác. Ghi cả cổng nếu dùng cổng khác 443. Không thêm đường dẫn, ký tự đại diện, truy vấn hay thông tin đăng nhập. Có thể cấu hình bằng `NEUROSTUDIO_TRUSTED_ORIGIN`. Cookie được đặt cờ `Secure`.
- Chỉ dùng `--host 0.0.0.0` nếu proxy chạy trên máy khác hoặc trong mạng container riêng. Cờ này yêu cầu nguồn tin cậy. Giới hạn truy cập đến cổng ứng dụng ở tầng mạng cho proxy. Chế độ `--local` từ chối cả hai tùy chọn, kể cả nguồn qua biến môi trường.
- Khi không cấu hình `NEUROSTUDIO_AUTH_SECRET`, máy chủ tự tạo khóa 32 byte tại `.auth-key` trong thư mục dữ liệu và dùng lại sau khởi động. Nếu cấp khóa qua môi trường, dùng giá trị ngẫu nhiên mạnh và ổn định cho từng máy chủ. Không đưa khóa vào Git, log hoặc ảnh chụp. Đổi khóa sẽ kết thúc các phiên cũ.
- `NEUROSTUDIO_AUTH_TTL_SECONDS` đặt thời hạn phiên theo giây, mặc định 86.400. Máy chủ kiểm tra thời hạn và danh sách thu hồi khi xử lý yêu cầu. Cookie phiên trình duyệt có thể bị xóa sớm khi đóng trình duyệt.
- Tài khoản không thể chạy mã Python tùy chỉnh cho loss/metric, trỏ đến tệp trọng số tùy ý trên máy chủ hay chạy tác vụ bảo trì toàn máy. Cần môi trường chạy mã riêng nếu mở rộng sang người dùng không tin cậy.

Xem [hợp đồng HTTP](API.md), [kiến trúc](ARCHITECTURE.md) và [kết quả kiểm thử web](WEB_TEST_REPORT.md).

### Khi gặp thông báo quá nhiều yêu cầu

Chờ một phút trước khi đăng nhập, đăng ký hoặc đổi mật khẩu lại. Xem [hạn mức xác thực](API.md#giới-hạn-xác-thực). Với một reverse proxy trên loopback, đặt `proxy_set_header X-Forwarded-For $remote_addr` để ghi đè giá trị từ máy khách. Nếu dùng proxy riêng, chỉ cấu hình `FORWARDED_ALLOW_IPS` cho IP của proxy tin cậy và chặn truy cập trực tiếp đến ứng dụng. Nếu không nhận diện được IP thật thì những người dùng cùng proxy chia sẻ hạn mức. Khi triển khai nhiều tiến trình cần giới hạn chung tại proxy.

### Cấu hình Nginx mẫu

Tệp [nginx-private.conf](nginx-private.conf) dành cho một proxy Nginx trên cùng máy với launcher. Mẫu chỉ lắng nghe ở `127.0.0.1:8443`. Đặt tệp trong phần `http` của Nginx, thay tên máy chủ và hai đường dẫn chứng chỉ. Không đưa khóa riêng vào Git. Kiểm tra cấu hình với `nginx -t`. Máy khách cần phân giải tên miền tới địa chỉ đích và tin cậy chứng chỉ. Nếu dùng cổng HTTPS mặc định 443, bỏ phần cổng ở trusted origin.

```bash
uv run --no-sync neurostudio --no-browser --port 8765 \
  --data-dir "$HOME/neurostudio-docker" \
  --worker-image neurostudio-worker:cpu \
  --trusted-origin https://studio.example.org:8443
```

Giữ launcher ở loopback. Nếu thay listener Nginx cho nhóm dùng thử, giới hạn nguồn truy cập ở VPN hoặc lớp kiểm soát của nhóm. Cấu hình mẫu tắt bộ đệm phản hồi cho SSE và chuyển tiếp Host kèm cổng. Nginx có thể trả 413 hoặc 429 trước khi yêu cầu đến ứng dụng. Giới hạn 32 kết nối đồng thời theo IP trong ví dụ cần điều chỉnh khi nhiều người dùng chung NAT.

### Dung lượng xuất ZIP

Trước khi nhận và khi bắt đầu lượt xuất, máy chủ kiểm tra dung lượng còn trống trong thư mục dữ liệu. Ước tính gồm hai bản của các tệp lớn đã biết và 250 MiB dự phòng. Với Docker, thư mục tạo ZIP tạm được dọn sau khi chuyển ZIP thành công. Nếu gặp `DISK_FULL`, kiểm tra riêng cả ổ lưu dữ liệu và ổ Docker, gồm image và cache build. Đây là kiểm tra tại thời điểm gửi và chạy. Cần theo dõi dung lượng thực, vì tiến trình khác vẫn có thể ghi thêm vào cùng ổ.


## Dung lượng tài khoản

Trong chế độ tài khoản, mặc định mỗi người có 5 GiB và 20.000 tệp. Đặt `NEUROSTUDIO_STORAGE_BYTES` và `NEUROSTUDIO_STORAGE_FILES` bằng số nguyên dương trên **tiến trình web** trước khi chạy. Dữ liệu cục bộ có chủ sở hữu NULL không tính cho bất kỳ tài khoản nào. Giảm hạn mức không tự xóa dữ liệu. Người dùng vẫn có thể tải về và dọn.

- `GET /api/v1/account/storage` tính kích thước logic của cấu hình, các phiên bản, thùng rác, tiến độ học, mô tả bộ dữ liệu, thông số tác vụ và tệp thuộc tài khoản. Tệp trong thư mục dữ liệu, lượt chạy, gói xuất và mẫu dự đoán tính một lần theo đường dẫn do máy chủ quản lý. Không tính dung lượng vật lý cho chỉ mục SQLite, WAL, khóa hệ thống hay các bản sao lưu do quản trị viên giữ.
- Việc tạo, sao chép, lưu, nhập hàng loạt và thêm tác vụ kiểm tra trong giao dịch ghi SQLite. Đã hết chỗ trả HTTP 413 `STORAGE_LIMIT`. Số liệu `reserved_bytes` và `reserved_files` giữ chỗ cho tác vụ chưa kết thúc. Kết quả thực tế có thể lớn hơn ước tính. Web dùng broker giới hạn tệp trả về và kiểm tra lại trước khi công bố. Tác vụ vượt hạn mức báo FAILED. Chế độ chạy trực tiếp nội bộ có thể dùng thêm đĩa trong lúc tính toán.
- Trong **Tài khoản → Dung lượng**, bấm làm mới để xem mức dùng. Dọn thùng rác xóa vĩnh viễn dự án trong đó cùng các phiên bản và lượt chạy liên quan. Xóa lịch sử chạy bỏ cả mô hình, tệp dự đoán, dữ liệu nhập lỗi và gói xuất, giữ các bộ dữ liệu đã đăng ký. Chỉ dọn bộ dữ liệu không còn gắn với dự án, phiên bản, tác vụ hay dữ liệu dẫn xuất. Có thể cần dọn lịch sử trước và kiểm tra lại sau khi dọn dữ liệu dẫn xuất.
- `POST /api/v1/account/cleanup` nhận `target` là `trash`, `runs` hoặc `unused` cùng `confirmation` của nhóm tương ứng trong báo cáo. HTTP 409 nếu danh sách thay đổi hoặc còn tác vụ. Không nhận đường dẫn từ trình duyệt. SQLite ghi việc chờ xóa cùng giao dịch. Tệp chưa xử lý được sẽ được thử lại khi khởi động, kiểm tra trường `pending`. Bản sao quản trị cần chính sách lưu giữ và xóa riêng.
- Hạn mức thời gian CPU chu kỳ: cấu hình bằng `NEUROSTUDIO_CPU_SECONDS_DAILY` (mặc định `3600` giây) và `NEUROSTUDIO_CPU_WINDOW_SECONDS` (mặc định `86400` giây) trên tiến trình web. Khi vượt ngưỡng, gửi tác vụ mới nhận HTTP 429 `CPU_QUOTA_EXCEEDED` kèm `reset_at` và `Retry-After`, đồng thời vẫn giữ nguyên quyền xem, lưu dự án, dọn dữ liệu và tải kết quả cũ.
- `GET /api/v1/account/diagnostics` (`Cache-Control: no-store`) xuất gói JSON chẩn đoán ẩn danh chỉ gồm phiên bản ứng dụng, chế độ worker, mức sử dụng hạn mức và tóm tắt tác vụ gần đây của chính tài khoản đang đăng nhập (ẩn đường dẫn máy chủ, email, tên người dùng, khóa phiên và dữ liệu gốc). Trang **Quyền riêng tư & Chính sách dữ liệu** có thể mở từ màn hình chào mừng trước khi đăng ký, thanh điều hướng hoặc mục **Tài khoản của tôi**.
- Hạn mức tính trên dữ liệu của từng người. Luôn dành dung lượng riêng cho tệp tạm, SQLite, log và sao lưu. Đặt giới hạn dung lượng phân vùng, theo dõi đĩa và giới hạn tổng yêu cầu ở proxy.

## Email và khôi phục

Chế độ chạy trên máy không cần SMTP. Để bật xác minh email cho tài khoản web, cấu hình một địa chỉ HTTPS chính xác qua `--trusted-origin` và các biến môi trường chỉ trên dịch vụ web. Không đặt thông tin SMTP trong kho mã nguồn, image, biến Vite hay môi trường broker.

| Biến môi trường | Cách dùng |
|---|---|
| `NEUROSTUDIO_SMTP_HOST`, `NEUROSTUDIO_SMTP_FROM` | Tên máy chủ SMTP và địa chỉ gửi đã được nhà cung cấp xác nhận |
| `NEUROSTUDIO_SMTP_SECURITY`, `NEUROSTUDIO_SMTP_PORT` | `starttls` trên 587 hoặc `ssl` trên 465. Có thể đổi cổng. Kiểm tra chứng chỉ và tên máy chủ bắt buộc |
| `NEUROSTUDIO_SMTP_USER`, `NEUROSTUDIO_SMTP_PASSWORD_FILE` | Tài khoản SMTP và đường dẫn tệp mật khẩu chỉ tài khoản dịch vụ đọc được. Có thể dùng biến `NEUROSTUDIO_SMTP_PASSWORD` thay cho tệp. Với relay nội bộ được phép, bỏ cả hai |
| `NEUROSTUDIO_SMTP_CA_FILE` | Tùy chọn tệp CA khi dùng máy chủ thư có CA riêng |

Khi bật, `/api/v1/session` có `email_enabled=true`. Đăng ký mới tự gửi thư. Đăng nhập được trước khi xác minh để gửi lại hoặc sửa email, nhưng quyền vào workspace yêu cầu xác minh. Người dùng cũ đăng nhập bằng mật khẩu, chọn gửi liên kết, xác minh rồi mới dùng chức năng quên mật khẩu. Trước khi bật trên kho cũ, thông báo cho người dùng và hỗ trợ người đã mất quyền với email trước đây. Không tự chuyển quyền sở hữu bằng một địa chỉ cũ chưa kiểm tra.

Các endpoint sau dùng POST dưới `/api/v1/auth/`, cookie cùng nguồn và tiêu đề CSRF như đăng nhập.

| Endpoint | Nội dung JSON và hành vi |
|---|---|
| `resend-verification` | Phiên hiện tại, gửi lại liên kết xác minh có hạn 60 phút |
| `verify-email` | `token`, `password` của tài khoản đã đăng ký |
| `forgot-password` | `email`. Trả 202 như nhau cho mọi địa chỉ đúng định dạng |
| `reset-password` | `token`, `password` mới 8–128 ký tự. Liên kết có hạn 15 phút |
| `change-email`, `confirm-email` | Đề nghị bằng `email` mới và `password` hiện tại. Xác nhận bằng `token` trong 15 phút. Email cũ vẫn có hiệu lực đến khi xác nhận thành công |
| `sign-out-all` | `password` hiện tại, kết thúc tất cả phiên |
| `close-account` | `username` chính xác và `password`. Từ chối khi còn tác vụ. Xóa dữ liệu đã xác nhận và tài khoản trong một giao dịch, theo dõi việc xóa tệp với `pending_removals` |

Liên kết được tạo từ nguồn HTTPS đã cấu hình, dùng phần sau dấu #. SQLite chỉ lưu băm của mã. Liên kết dùng được đúng một lần. Một thư gửi lại thành công thay thế thư cũ cùng loại. Xác minh, đổi email, đổi hoặc đặt lại mật khẩu và kết thúc mọi phiên đều vô hiệu các phiên và liên kết cũ. Giới hạn một yêu cầu mỗi phút theo loại thư và tài khoản, cùng giới hạn theo địa chỉ kết nối.
