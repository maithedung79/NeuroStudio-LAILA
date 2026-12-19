# Hồi quy engine/dữ liệu · 18/12/2026

Mốc ban đầu: main `c24f814`; commit triển khai `ac78245`. Phạm vi là phần chưa có PR của #173, #174, #175, #181–191, #193–195. Đã đọc mô tả và comment bổ sung của từng issue. #176 nằm ở PR #196 riêng; các sửa đã có ở #170/#177–180/#192 không bị triển khai lại.

## Hành vi sau sửa

- CSV chia sẵn dùng kiểu phân loại xác định từ train cho cả ba tệp và lưu schema khi đọc lại. Giữ `001` cùng vector one-hot ở train/validation/test; cột số vẫn là số. CSV văn bản đọc text và label dưới dạng chuỗi trước khi chuẩn hóa nhãn.
- Một định danh đặc trưng dùng chung cho import, preflight, train, CV và AutoML; `0.0` và `-0.0` trong cột số thuộc cùng nhóm, mã phân loại văn bản vẫn khác nhau. Định danh không chứa nhãn.
- Task bundle băm kích thước/pixel RGB sau xử lý hướng ảnh hoặc thông số/PCM WAV đã giải mã để chặn trùng liên tập dù metadata khác. Giữ riêng checksum tệp cho kiểm tra toàn vẹn.
- Profile, exploration, chuyển ảnh sang Task Studio, adapt và study kiểm tra phiên bản nguồn tại lúc thực thi. Giữ kiểm tra thay đổi giữa các trial; không công bố dataset con hoặc best trial khi nguồn đã đổi.
- AG News dùng `text_identity` của bộ nạp, giữ ưu tiên test → validation → train khi khử trùng.
- Silhouette dùng mẫu phân tầng tối đa 1.000 điểm, giữ cụm hiếm khi đủ chỗ; nếu chỉ số không xác định thì bỏ chỉ số và ghi lý do, vẫn lưu cụm và CSV. Áp dụng chung K-Means, Agglomerative và DBSCAN.
- Conv1D/2D/3D kiểm tra cả hai phía circular padding, kể cả `same` bất đối xứng và dilation. Padding bằng chiều đầu vào vẫn hợp lệ.
- Causal generation lấy prompt và phần tiếp nối từ text; `target_text` không làm đổi prompt. Seq2seq giữ cặp nguồn/đích riêng.
- Time series có chỉ số nguồn phải có khoảng nguyên hợp lệ và đúng thứ tự train/validation/test, không giao nhau giữa các tập. Cửa sổ trong cùng tập có thể chồng nhau. Manifest cũ thiếu toàn bộ chỉ số vẫn đọc được nhưng audit ghi `chronology_checked=false`. RMSE một mẫu được hỗ trợ; R² không xác định được bỏ kèm lý do hoặc từ chối rõ nếu được yêu cầu.
- Checkpoint ghi thêm epoch của best. Nếu gián đoạn lúc công bố best, resume khôi phục từ last khi last chính là best; trường hợp khác phải khớp best cha. Không sửa checkpoint cha.
- Export ảnh mang inventory đường dẫn tương đối và checksum, không chứa ảnh gốc hay đường dẫn máy. Train/evaluate ngoài checkout xác minh cả danh sách lẫn nội dung ảnh sau khi chuyển thư mục. Runtime lịch sử cũng nhận guard mới.
- Feature maps dùng gradient tổng hợp xác định, ghi rõ nguồn minh họa trên API và nút VI/EN. Không gọi đầu vào này là ảnh validation. Lượt cũ chứa sample riêng tư cũng chỉ lấy kích thước; ZIP vẫn xuất tensor 0.

## Bằng chứng đã chạy

Debian 13 x86_64, Python 3.12.14, NumPy 2.2.6, pandas 2.2.3, scikit-learn 1.6.1, torch 2.8.0+cpu, torchvision 0.23.0+cpu theo lockfile của repo. Chỉ dùng kho và dữ liệu thử.

- Nhóm hồi quy ban đầu: 74/74 đạt, không skip. Gồm lỗi `os.replace`/ENOSPC ở lần best đầu và epoch 4; resume đối chiếu epoch, từng tensor, safetensors với chạy liên tục, và checkpoint cha không đổi. Bao gồm ba gói export chạy train/evaluate bằng subprocess ngoài checkout sau đổi/thêm/xóa ảnh; feature maps không dùng sample riêng tư; kiểm tra trực tiếp ma trận fit/predict của cả ba fold CV và sáu fold của hai ứng viên AutoML, không dùng hàm hash làm oracle.
- Nhóm bổ sung: 15 đạt, gồm 12 ca `same` theo trục/dilation, hai ca giới hạn 64 MiB của #176 và chạy lại CV/AutoML. Sau khi tách #176, file engine có 84 ca và file account có 4 ca; xem kết quả bộ đầy đủ bên dưới.
- AG News thật: tải 29,9 MB từ các nguồn đã ghim checksum, tạo/nạp thành công 101.842/17.990/7.600 mẫu. Một epoch BiGRU CPU, hidden_size=16, max_length=32, train_limit=128, validation_limit=64 hoàn tất; không dùng kết quả này làm tuyên bố chất lượng trên toàn bộ benchmark.
- `npm test --prefix apps/web`: 92/92 đạt. `npm run build --prefix apps/web`: TypeScript/Vite đạt; asset build đã cập nhật trong commit. `uv lock --check`, Ruff và diff check đạt. Wheel build và cài vào môi trường riêng cùng engine CPU đạt.

Bộ pytest đầy đủ cuối, trên working tree kết hợp phần engine `f96240d` và phần tài khoản `af81203`: **476 đạt, 6 skip, không lỗi**, 544,93 giây. Lệnh: `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run --no-sync pytest -x -q --basetemp=work/pytest-verified`. Gồm 84 ca mới của engine và 4 ca mới của account. Account cũng đã chạy riêng trên worktree dựa main, 4/4 đạt. Hai phần được commit và mở thành hai PR độc lập.

Sáu ca skip: Docker cancel, broker recovery sau abrupt exit, UMAP ba mẫu, exploration qua broker Linux thật, PyTorch hai chủ sở hữu qua container và cancel qua broker riêng. Môi trường local chưa cấu hình Docker/broker thử và chưa cài extra UMAP. Không coi skip là pass. CI Docker, browser local/account và Ubuntu đã đạt trên head PR ban đầu; Windows còn chạy lúc ghi kết quả. Commit chỉ cập nhật báo cáo sẽ khởi động CI mới; xem trạng thái hiện tại ngay trong PR.

Wheel build/cài riêng đã đạt; đọc wheel đối chiếu từng byte toàn bộ static resources với bản build. SHA-256 wheel thử kết hợp hai thay đổi: `b613ead5440cde5127aaaee2695538a6fc6dbc32b3fc97abf39ed4a003b8fabf`. Đây là artifact thử, không phải bản phát hành đã ký.

## Phần còn phụ thuộc môi trường khác

Đợt này không nghiệm thu Windows, GPU/CUDA, đủ ba profile trên máy sạch thật sự ngắt mạng, người mới dùng thử, hay staging có SMTP/HTTPS và cgroup cưỡng chế. Giữ các issue nghiệm thu/kế hoạch tương ứng mở. Xem [kiểm kê 47 issue](ISSUE_AUDIT_20261218.md). CI và review của từng PR cần đối chiếu đúng head, không dùng kết quả của PR khác.

## Kiểm tra resume và trình duyệt

- `f96240d` sửa guard best để vẫn chấp nhận best từ lượt cha khi tăng số epoch. Bộ cũ phát hiện hash toàn cấu hình thay đổi theo epochs; không dùng hash này để từ chối checkpoint đã được kiểm tra tương thích. Chạy lại 5 ca resume/ENOSPC đạt, gồm cosine scheduler, tăng epochs, best thuộc epoch trước và hai vị trí lỗi công bố best.
- Chromium 151.0.7922.34 với Playwright 1.62.0 trên wheel đã cài riêng: `local_a11y_and_help.py` đạt, qua các màn hình, Việt/Anh, ba theme, 1440/320 px, bàn phím và chẩn đoán. Lượt đầu timeout khi chờ bảng readiness; lượt chạy lại giữ nguyên assertion và timeout đã đạt.

## Cập nhật theo main `3d8d591`

Đã ghép main sau khi #196/#170/#178/#179/#177/#180/#192 được merge, giải quyết các xung đột static bằng build TypeScript/Vite từ nguồn đã ghép. Nhánh clean của #185 từ #179 hiện có trong cùng checkout với profile/exploration; mang nguyên bộ `test_integrated_dataset_reads.py` đã có ở #198 vào PR này, không viết lại clean.

Kiểm tra sau ghép: 91 ca engine/account/split integrity đạt, 6/6 ca API/worker của #185 đạt, 94/94 Node đạt; TypeScript/Vite, Ruff và diff check đạt. Các tệp Python engine khớp từng byte với bản tích hợp #198 đã chạy bộ backend đầy đủ. Bộ sáu API kiểm nguồn CSV nguyên vẹn và nguồn đổi 30 → 61 dòng cho clean/profile/exploration, gồm điều kiện không công bố dataset con hoặc kết quả khi sai checksum.

CI chạy lại trên commit đồng bộ mới; trạng thái cuối và link run nằm trong mô tả PR. Các bằng chứng trước vẫn được ghi theo đúng phạm vi/head, không dùng việc merge lịch sử để giả nhận đã chạy test trên một head khác.

## Bổ sung theo comment mới của #187

Đã tái hiện fixture `horizon=3`, cửa sổ 64..67, target 70 nhưng source_end=69: mã trước không báo SERIES_TIME. Bộ đọc nay yêu cầu horizon khai báo là số nguyên dương (không ép boolean, float, chuỗi hoặc null) và source_end đúng bằng source_start + độ dài cửa sổ + horizon - 1 trước khi so ranh giới train/validation/test. Train dùng nguyên horizon đã được kiểm tra. Manifest cũ thiếu toàn bộ chỉ số vẫn dùng được, audit chronology_checked=false; thiếu source mặc định một bước.

Thêm 27 regression trong `test_series_horizon_chronology.py`: ba ca ZIP đối chứng của comment qua API/worker thật; không công bố dataset hoặc result.json khi sai; kiểm tra horizon/interval mâu thuẫn; horizon 1 và 3 với/không có chỉ số đều train và holdout được với audit trung thực; manifest sai dừng trước tạo model. Bộ mới cùng 84 regression engine đã đạt 111/111. Bộ Torch/UMAP trong CI được bổ sung file này để thực sự chạy các ca CPU cần PyTorch. Helper đối soát Task/Exploration dùng bản đã được kiểm tra trên #198, không giữ kiểu chờ thụ động gây timeout.

Bộ backend đầy đủ và CI được chạy lại sau sửa mã này; kết quả toàn bộ trên source cũ không được coi là nghiệm thu bản sửa mới. Xem link run và kết quả cuối trong mô tả PR.
